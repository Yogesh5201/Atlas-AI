"""
Pure, framework-free relationship resolution for the code graph.

These functions take plain-Python descriptions of the symbols extracted from a
repository (files, classes, methods, imports, raw call-sites) and produce the
*resolved* relationships (DEPENDS_ON, INHERITS, CALLS) with fully-qualified,
repo-scoped node ids that exactly match the node ids created in Neo4j.

Design goals
------------
* **No fabrication.** Every relationship emitted here corresponds to a concrete
  static fact (an import that maps to a real repo file, a base class defined in
  the repo, a call whose receiver we can resolve by scope). When a call, base
  class, or import cannot be resolved *safely and unambiguously*, it is left
  unresolved rather than guessed. In particular we never link two methods just
  because they share a name.
* **Framework independence.** No tree-sitter, no Neo4j, no Django imports here on
  purpose. This module is unit-testable in isolation and is exercised both by the
  live GraphMapper (tree-sitter front-end) and by the offline verification
  harness (Python-`ast` front-end). Both front-ends populate the same
  intermediate representation (IR) and feed it to these resolvers, so the harness
  proves the exact logic that runs in production.

Intermediate representation
----------------------------
The front-end produces a list of ``FileSymbols`` dicts, one per source file::

    {
      "file_id":       str,   # "{repo_id}_{rel_path}"  (matches Neo4j File.id)
      "rel_path":      str,   # e.g. "backend/trip_planner/services/simulator.py"
      "language":      str,
      "module_parts":  [str], # ["backend","trip_planner","services","simulator"]
      "package_parts": [str], # dir parts, e.g. ["backend","trip_planner","services"]
      "is_init":       bool,  # True for __init__.py
      "classes":  [ {"name": str, "bases": [str], "methods": [str]} ],
      "functions": [str],     # module-level function names
      "imports":  [ RawImport ],
      "calls":    [ RawCall ],
    }

``RawImport``::

    {
      "level":  int,          # number of leading dots (0 = absolute import)
      "module": str | None,   # dotted module after the dots, e.g. "services.simulator"
      "names":  [ (name, alias) ],  # imported names; alias == name when no "as"
      "is_module_import": bool,     # True for "import a.b[ as c]" style
      "raw":    str,          # original source text (for the RAG Import node)
    }

``RawCall``::

    {
      "caller_id":       str | None,  # enclosing method/function node id (None = module scope)
      "enclosing_class": str | None,
      "file_id":         str,
      "receiver":        str | None,  # "self", a module alias, a local var, or None (bare call)
      "callee":          str,         # the attribute/function name being called
      "var_class":       {var: ClassName},  # local var -> constructed class, for this call's scope
    }

All three resolver functions return ``set`` of ``(source_id, target_id)`` tuples.
"""

from typing import Dict, List, Set, Tuple, Optional


# --------------------------------------------------------------------------- #
# ID helpers  (MUST stay in lock-step with GraphMapper's node-creation scheme)
# --------------------------------------------------------------------------- #

def file_id(repo_id: str, rel_path: str) -> str:
    return f"{repo_id}_{rel_path}"


def class_id(file_id_: str, class_name: str) -> str:
    return f"{file_id_}_{class_name}"


def method_id(file_id_: str, parent_class: Optional[str], method_name: str) -> str:
    return f"{file_id_}_{parent_class or 'global'}_{method_name}"


# --------------------------------------------------------------------------- #
# Module-path index
# --------------------------------------------------------------------------- #

def build_module_index(files: List[dict]) -> Dict[Tuple[str, ...], str]:
    """Map a module path (tuple of parts) -> file_id.

    A package's ``__init__.py`` is registered under its *package* path (the
    directory), so ``from . import x`` and ``from pkg import y`` resolve. Regular
    modules are registered under their full module path.
    """
    index: Dict[Tuple[str, ...], str] = {}
    for f in files:
        parts = tuple(f["module_parts"])
        if f.get("is_init"):
            # __init__.py  ->  register under the package (directory) path
            index[tuple(f["package_parts"])] = f["file_id"]
        else:
            index[parts] = f["file_id"]
    return index


def _resolve_base_package(package_parts: List[str], level: int) -> Optional[List[str]]:
    """Return the base package parts for a relative import of ``level`` dots.

    level 1 (``from .``)  -> current package         (== package_parts)
    level 2 (``from ..``) -> parent package          (package_parts[:-1])
    Returns None if the relative import climbs above the repo root.
    """
    if level <= 0:
        return None
    drop = level - 1
    if drop > len(package_parts):
        return None
    return package_parts[: len(package_parts) - drop]


def _import_targets(f: dict, module_index: Dict[Tuple[str, ...], str]):
    """Resolve one file's imports.

    Yields, per RawImport, a 3-tuple of:
      * depends: set[file_id]                         -- files this import depends on
      * module_aliases: dict[local_name -> file_id]   -- names bound to a *module* file
      * symbol_imports: dict[local_name -> (file_id, symbol)]  -- names bound to a symbol

    Only targets that map to a real repo file are produced; external packages
    (django, numpy, ...) resolve to nothing and are silently skipped.
    """
    pkg = f["package_parts"]
    for imp in f.get("imports", []):
        depends: Set[str] = set()
        module_aliases: Dict[str, str] = {}
        symbol_imports: Dict[str, Tuple[str, str]] = {}

        level = imp.get("level", 0)
        module = imp.get("module")  # dotted string or None
        names = imp.get("names", [])
        module_parts = module.split(".") if module else []

        if level == 0 and imp.get("is_module_import"):
            # "import a.b.c" / "import a.b as c"
            for name, alias in names:
                mod_parts = name.split(".")
                fid = module_index.get(tuple(mod_parts))
                if fid:
                    depends.add(fid)
                    # alias (or top-level package name) binds to the module
                    module_aliases[alias or mod_parts[0]] = fid
            yield depends, module_aliases, symbol_imports
            continue

        if level == 0 and not imp.get("is_module_import"):
            # "from a.b import c, d"  (absolute)
            base_fid = module_index.get(tuple(module_parts)) if module_parts else None
            for name, alias in names:
                sub_fid = module_index.get(tuple(module_parts + [name]))
                if sub_fid:                      # c is a submodule a.b.c
                    depends.add(sub_fid)
                    module_aliases[alias] = sub_fid
                elif base_fid:                   # c is a symbol inside a.b
                    depends.add(base_fid)
                    symbol_imports[alias] = (base_fid, name)
            yield depends, module_aliases, symbol_imports
            continue

        # ---- relative import (level >= 1) ----
        base = _resolve_base_package(pkg, level)
        if base is None:
            yield depends, module_aliases, symbol_imports
            continue

        if module_parts:
            # "from .services import simulator"  /  "from .hos_engine import X"
            base_mod = base + module_parts
            base_fid = module_index.get(tuple(base_mod))  # the package/module itself
            for name, alias in names:
                sub_fid = module_index.get(tuple(base_mod + [name]))
                if sub_fid:                      # name is a submodule
                    depends.add(sub_fid)
                    module_aliases[alias] = sub_fid
                elif base_fid:                   # name is a symbol of base_mod
                    depends.add(base_fid)
                    symbol_imports[alias] = (base_fid, name)
        else:
            # "from . import geometry as geo"  -> each name is a submodule
            for name, alias in names:
                sub_fid = module_index.get(tuple(base + [name]))
                if sub_fid:
                    depends.add(sub_fid)
                    module_aliases[alias] = sub_fid

        yield depends, module_aliases, symbol_imports


# --------------------------------------------------------------------------- #
# DEPENDS_ON  (File -> File, via imports that resolve to real repo files)
# --------------------------------------------------------------------------- #

def resolve_depends_on(files: List[dict], repo_id: str) -> Set[Tuple[str, str]]:
    module_index = build_module_index(files)
    edges: Set[Tuple[str, str]] = set()
    for f in files:
        src = f["file_id"]
        for depends, _aliases, _symbols in _import_targets(f, module_index):
            for dst in depends:
                if dst != src:
                    edges.add((src, dst))
    return edges


# --------------------------------------------------------------------------- #
# INHERITS  (Class -> Class)
# --------------------------------------------------------------------------- #

def resolve_inherits(files: List[dict], repo_id: str) -> Set[Tuple[str, str]]:
    """Resolve base classes to Class nodes defined *in the repo*.

    Resolution order for each base name:
      1. a class with that name defined in the SAME file;
      2. a class imported by name into this file (``from .mod import Base``),
         located in the module that import maps to;
      3. a repo-wide unique class with that name.
    Anything else (external bases like ``Exception``, ``models.Model``, or an
    ambiguous name defined in several files) is left unresolved.
    """
    module_index = build_module_index(files)

    # repo-wide: class name -> list of (file_id, class_id)
    by_name: Dict[str, List[Tuple[str, str]]] = {}
    # per file: class name -> class_id
    per_file: Dict[str, Dict[str, str]] = {}
    for f in files:
        fid = f["file_id"]
        per_file.setdefault(fid, {})
        for cls in f["classes"]:
            cid = class_id(fid, cls["name"])
            by_name.setdefault(cls["name"], []).append((fid, cid))
            per_file[fid][cls["name"]] = cid

    edges: Set[Tuple[str, str]] = set()
    for f in files:
        fid = f["file_id"]

        # Build this file's "symbol name -> defining file_id" map from imports.
        imported_symbol_file: Dict[str, str] = {}
        for _dep, aliases, symbols in _import_targets(f, module_index):
            for local_name, (target_fid, _sym) in symbols.items():
                imported_symbol_file[local_name] = target_fid
            # `from .mod import Class` where mod is a module: handled as symbol above.
            for local_name, target_fid in aliases.items():
                imported_symbol_file.setdefault(local_name, target_fid)

        for cls in f["classes"]:
            child = class_id(fid, cls["name"])
            for base in cls["bases"]:
                # last component of a dotted base (e.g. "models.Model" -> "Model")
                base_simple = base.split(".")[-1]

                # 1. same file
                if base_simple in per_file.get(fid, {}):
                    edges.add((child, per_file[fid][base_simple]))
                    continue
                # 2. imported by name into this file
                target_fid = imported_symbol_file.get(base_simple)
                if target_fid and base_simple in per_file.get(target_fid, {}):
                    edges.add((child, per_file[target_fid][base_simple]))
                    continue
                # 3. repo-wide unique
                candidates = by_name.get(base_simple, [])
                if len(candidates) == 1:
                    edges.add((child, candidates[0][1]))
                # else: ambiguous or external -> leave unresolved
    return edges


# --------------------------------------------------------------------------- #
# CALLS  (Method/Function -> Method/Function)
# --------------------------------------------------------------------------- #

def resolve_calls(files: List[dict], repo_id: str) -> Set[Tuple[str, str]]:
    """Resolve call-sites to concrete callee nodes using lexical scope.

    Supported (safe) resolutions:
      * ``self.m()``        -> method ``m`` of the enclosing class.
      * ``m()`` (bare)      -> method of enclosing class, else a module-level
                               function in the same file, else a function
                               imported by name from a repo module.
      * ``alias.m()``       -> module-level function ``m`` in the file that the
                               import alias maps to.
      * ``var.m()`` where ``var = SomeClass(...)`` in the same scope -> method
                               ``m`` of ``SomeClass`` (class located in this file
                               or an imported module).

    Every other call-site is left unresolved. Crucially, a bare or attribute
    call is never matched to an arbitrary same-named method elsewhere in the
    repo -- resolution is always anchored to a specific file/class determined by
    scope or imports.
    """
    module_index = build_module_index(files)

    # Per-file lookups.
    file_funcs: Dict[str, Set[str]] = {}                    # file_id -> module-level func names
    file_classes: Dict[str, Dict[str, Set[str]]] = {}       # file_id -> {class_name -> method names}
    for f in files:
        fid = f["file_id"]
        file_funcs[fid] = set(f["functions"])
        file_classes[fid] = {c["name"]: set(c["methods"]) for c in f["classes"]}

    edges: Set[Tuple[str, str]] = set()

    for f in files:
        fid = f["file_id"]

        # Resolve this file's import maps once.
        module_aliases: Dict[str, str] = {}                 # alias -> module file_id
        symbol_imports: Dict[str, Tuple[str, str]] = {}     # local -> (file_id, symbol)
        for _dep, aliases, symbols in _import_targets(f, module_index):
            module_aliases.update(aliases)
            symbol_imports.update(symbols)

        for call in f["calls"]:
            caller_id = call.get("caller_id")
            if not caller_id:
                continue  # module-level statement: no caller node to attach to
            receiver = call.get("receiver")
            callee = call.get("callee")
            enclosing_class = call.get("enclosing_class")
            var_class = call.get("var_class", {})

            target_id: Optional[str] = None

            if receiver == "self":
                # method of the enclosing class
                if enclosing_class and callee in file_classes.get(fid, {}).get(enclosing_class, set()):
                    target_id = method_id(fid, enclosing_class, callee)

            elif receiver is None:
                # bare call: enclosing class method -> same-file function -> imported function
                if enclosing_class and callee in file_classes.get(fid, {}).get(enclosing_class, set()):
                    target_id = method_id(fid, enclosing_class, callee)
                elif callee in file_funcs.get(fid, set()):
                    target_id = method_id(fid, None, callee)
                elif callee in symbol_imports:
                    tgt_fid, sym = symbol_imports[callee]
                    if sym in file_funcs.get(tgt_fid, set()):
                        target_id = method_id(tgt_fid, None, sym)

            else:
                # receiver is a name: either a module alias, or a local variable
                # bound to a constructed class instance.
                if receiver in var_class:
                    cls_name = var_class[receiver]
                    # class defined in this file?
                    if callee in file_classes.get(fid, {}).get(cls_name, set()):
                        target_id = method_id(fid, cls_name, callee)
                    else:
                        # class imported by name into this file?
                        tgt = symbol_imports.get(cls_name) or (
                            (module_aliases.get(cls_name), None) if cls_name in module_aliases else None
                        )
                        if tgt:
                            tgt_fid = tgt[0]
                            if callee in file_classes.get(tgt_fid, {}).get(cls_name, set()):
                                target_id = method_id(tgt_fid, cls_name, callee)
                elif receiver in module_aliases:
                    tgt_fid = module_aliases[receiver]
                    if callee in file_funcs.get(tgt_fid, set()):
                        target_id = method_id(tgt_fid, None, callee)

            if target_id and target_id != caller_id:
                edges.add((caller_id, target_id))

    return edges
