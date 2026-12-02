"""
Standard-library ``ast`` front-end for Python files.

WHY THIS EXISTS
---------------
``symbol_extractor.extract_file_symbols`` uses tree-sitter for every language.
Tree-sitter's Python grammar is powerful but its field names shift between
grammar versions, and a single mismatch silently drops imports/calls -- which
manifests downstream as *real* relationships going missing from the graph
(files or methods rendered as disconnected islands even though the source
clearly links them).

Python has a canonical, version-stable parser in the standard library: ``ast``.
For ``.py`` files we use it directly. The intermediate representation produced
here is **byte-for-byte the same shape** as ``extract_file_symbols`` returns, so
it is a drop-in: ``graph_mapper`` and ``graph_resolver`` consume it unchanged.

This is exactly the extractor that the offline verification harness
(``backend/verify_graph.py``) exercises against the real repository, where it
resolves the full, fully-connected relationship set (DEPENDS_ON / INHERITS /
CALLS). Routing production Python through the *same* code guarantees the live
graph matches the verified graph.

NO FABRICATION
--------------
This module only *extracts* what is syntactically present (classes, bases,
functions, imports with their relative-import level, and call sites with their
receiver + enclosing scope). It never invents a relationship. All resolution --
and all the "leave it unresolved if we can't prove it" logic -- stays in
``graph_resolver``.
"""

import ast

try:  # live backend import path
    from backend.core.symbol_extractor import module_parts_for
except Exception:  # harness / unit-test path (core dir on sys.path)
    from symbol_extractor import module_parts_for


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _base_name(node):
    """Dotted name for a base class / decorator target, else None."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parts = []
        cur = node
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            cur = cur.value
        if isinstance(cur, ast.Name):
            parts.append(cur.id)
        return ".".join(reversed(parts))
    return None


def _parse_import(node):
    """ImportFrom / Import -> the RawImport shape graph_resolver expects.

    Returns (import_dict, raw_text). ``level`` is the number of leading dots
    (0 for absolute imports); ``module`` is the dotted module string or None
    for ``from . import x``.
    """
    if isinstance(node, ast.Import):
        names = [(a.name, a.asname or a.name) for a in node.names]
        raw = "import " + ", ".join(
            a.name + (f" as {a.asname}" if a.asname else "") for a in node.names
        )
        return {"level": 0, "module": None, "names": names, "is_module_import": True}, raw

    # ast.ImportFrom
    names = [(a.name, a.asname or a.name) for a in node.names]
    dots = "." * (node.level or 0)
    raw = f"from {dots}{node.module or ''} import " + ", ".join(
        a.name + (f" as {a.asname}" if a.asname else "") for a in node.names
    )
    return {
        "level": node.level or 0,
        "module": node.module,
        "names": names,
        "is_module_import": False,
    }, raw


def _collect_var_classes(func_node):
    """Map local variable -> constructed class name within one function subtree.

    Handles ``x = ClassName(...)`` and ``x: T = ClassName(...)`` where the
    constructor is a bare Name. Used by graph_resolver to resolve ``x.method()``
    to ``ClassName.method`` -- and only then. Deliberately single-assignment and
    intraprocedural (see graph_resolver's documented limitations).
    """
    result = {}
    for n in ast.walk(func_node):
        if (isinstance(n, ast.Assign) and len(n.targets) == 1
                and isinstance(n.targets[0], ast.Name)
                and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name)):
            result[n.targets[0].id] = n.value.func.id
        elif (isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)
                and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name)):
            result[n.target.id] = n.value.func.id
    return result


# --------------------------------------------------------------------------- #
# main entry point  (drop-in for extract_file_symbols, python only)
# --------------------------------------------------------------------------- #
def extract_python_symbols(repo_id: str, rel_path: str, source: str) -> dict:
    """Parse ``source`` with ``ast`` and return the language-neutral IR.

    Shape is identical to ``symbol_extractor.extract_file_symbols`` so it is a
    drop-in replacement for the Python path. Line numbers use the same 0-based
    row convention as the tree-sitter front-end (tree-sitter ``start_point[0]``),
    so chunk metadata is consistent regardless of which parser ran.
    """
    fid = f"{repo_id}_{rel_path}"
    module_parts, package_parts, is_init = module_parts_for(rel_path)

    classes = []                 # [{name, bases, methods}]
    class_by_name = {}           # name -> class dict (to append methods)
    functions = []               # module-level function names
    symbols_detail = []          # [{kind,name,parent,text,line_start,line_end}]
    imports = []                 # [RawImport]
    import_raw = []              # raw import text (for Import nodes / RAG)
    calls = []                   # [RawCall]

    def method_id(parent_class, name):
        return f"{fid}_{parent_class or 'global'}_{name}"

    def seg(node):
        try:
            return ast.get_source_segment(source, node) or ""
        except Exception:
            return ""

    def line_start(node):
        # tree-sitter rows are 0-based; ast linenos are 1-based -> normalise.
        return (getattr(node, "lineno", 1) or 1) - 1

    def line_end(node):
        return (getattr(node, "end_lineno", None) or getattr(node, "lineno", 1) or 1) - 1

    def parse_call(callnode, caller_id, enclosing_class, var_class):
        f = callnode.func
        receiver, callee = None, None
        if isinstance(f, ast.Name):
            callee = f.id
        elif isinstance(f, ast.Attribute):
            callee = f.attr
            if isinstance(f.value, ast.Name):   # only a plain receiver (obj.m()), never expr.m()
                receiver = f.value.id
        if callee:
            calls.append({
                "caller_id": caller_id,
                "enclosing_class": enclosing_class,
                "file_id": fid,
                "receiver": receiver,
                "callee": callee,
                "var_class": var_class,
            })

    def visit(node, parent_class, caller_id, enclosing_class, var_class):
        if isinstance(node, ast.ClassDef):
            bases = [b for b in (_base_name(x) for x in node.bases) if b]
            cdict = {"name": node.name, "bases": bases, "methods": []}
            classes.append(cdict)
            class_by_name[node.name] = cdict
            symbols_detail.append({
                "kind": "class", "name": node.name, "parent": None,
                "text": seg(node), "line_start": line_start(node), "line_end": line_end(node),
            })
            for child in node.body:
                visit(child, node.name, caller_id, enclosing_class, var_class)
            return

        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            mid = method_id(parent_class, node.name)
            if parent_class and parent_class in class_by_name:
                class_by_name[parent_class]["methods"].append(node.name)
            elif parent_class is None:
                functions.append(node.name)
            symbols_detail.append({
                "kind": "method", "name": node.name, "parent": parent_class,
                "text": seg(node), "line_start": line_start(node), "line_end": line_end(node),
            })
            fvc = _collect_var_classes(node)
            # Body executes in the scope of the *class* (parent_class), with this
            # function as the caller -- mirrors the tree-sitter walk exactly.
            for child in node.body:
                visit(child, parent_class, mid, parent_class, fvc)
            return

        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imp, raw = _parse_import(node)
            imports.append(imp)
            import_raw.append(raw)
            return

        if isinstance(node, ast.Call):
            parse_call(node, caller_id, enclosing_class, var_class)

        for child in ast.iter_child_nodes(node):
            visit(child, parent_class, caller_id, enclosing_class, var_class)

    tree = ast.parse(source)
    for node in tree.body:
        visit(node, None, None, None, {})

    return {
        "file_id": fid,
        "rel_path": rel_path,
        "language": "python",
        "module_parts": module_parts,
        "package_parts": package_parts,
        "is_init": is_init,
        "classes": classes,
        "functions": functions,
        "symbols_detail": symbols_detail,
        "imports": imports,
        "import_raw": import_raw,
        "calls": calls,
    }
