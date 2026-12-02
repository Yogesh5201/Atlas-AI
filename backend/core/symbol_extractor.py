"""
Tree-sitter front-end: turn a parsed source file into the framework-free IR
consumed by ``graph_resolver`` and by the node/chunk creation in ``graph_mapper``.

The IR shape is documented in ``graph_resolver``. The offline verification
harness produces the *same* IR using Python's ``ast`` module, so the resolver
logic exercised in tests is identical to what runs in production.

Python is handled completely; JavaScript/TypeScript/Java are handled on a
best-effort basis with the same IR (enough for classes, functions, imports and
plainly-resolvable calls). When a construct cannot be understood we simply omit
it rather than guess.
"""

from typing import Optional


def module_parts_for(rel_path: str):
    """Return (module_parts, package_parts, is_init) for a repo-relative path."""
    norm = rel_path.replace("\\", "/")
    parts = norm.split("/")
    filename = parts[-1]
    dir_parts = [p for p in parts[:-1] if p]
    stem = filename.rsplit(".", 1)[0]
    is_init = stem == "__init__"
    if is_init:
        return dir_parts, dir_parts, True
    return dir_parts + [stem], dir_parts, False


def extract_file_symbols(repo_id: str, rel_path: str, language: str, tree, content_bytes: bytes) -> dict:
    fid = f"{repo_id}_{rel_path}"
    module_parts, package_parts, is_init = module_parts_for(rel_path)

    classes = []                 # resolver view: [{name, bases, methods}]
    class_by_name = {}           # name -> class dict (to append methods)
    functions = []               # module-level function names
    symbols_detail = []          # for node + chunk creation: [{kind,name,parent,text,line_start,line_end}]
    imports = []                 # [RawImport]
    import_raw = []              # raw import text (for Import nodes / RAG)
    calls = []                   # [RawCall]

    def text(n) -> str:
        return content_bytes[n.start_byte:n.end_byte].decode("utf-8", errors="replace")

    def method_id(parent_class: Optional[str], name: str) -> str:
        return f"{fid}_{parent_class or 'global'}_{name}"

    # ---- local variable -> constructed class, scanned per-function subtree ----
    def collect_var_classes(func_node) -> dict:
        result = {}
        stack = list(func_node.children)
        while stack:
            n = stack.pop()
            if n.type == "assignment":                       # Python: x = ClassName(...)
                left = n.child_by_field_name("left")
                right = n.child_by_field_name("right")
                if (left is not None and right is not None
                        and left.type == "identifier" and right.type == "call"):
                    callee = right.child_by_field_name("function")
                    if callee is not None and callee.type == "identifier":
                        result[text(left)] = text(callee)
            elif n.type == "variable_declarator":            # JS/TS: const x = new C() / C()
                name = n.child_by_field_name("name")
                value = n.child_by_field_name("value")
                if name is not None and value is not None and value.type in ("call_expression", "new_expression"):
                    ctor = value.child_by_field_name("constructor") or value.child_by_field_name("function")
                    if ctor is not None and ctor.type == "identifier":
                        result[text(name)] = text(ctor)
            stack.extend(n.children)
        return result

    # ---------------------------- imports ----------------------------------- #
    def parse_import(node) -> dict:
        raw = text(node)
        if node.type == "import_statement":
            names = []
            for ch in node.children:
                if ch.type == "dotted_name":
                    nm = text(ch)
                    names.append((nm, nm))
                elif ch.type == "aliased_import":
                    nm_node = ch.child_by_field_name("name")
                    al_node = ch.child_by_field_name("alias")
                    nm = text(nm_node) if nm_node else ""
                    al = text(al_node) if al_node else nm
                    names.append((nm, al))
                elif ch.type == "identifier":
                    nm = text(ch)
                    names.append((nm, nm))
            return {"level": 0, "module": None, "names": names, "is_module_import": True, "raw": raw}

        # import_from_statement
        level, module = 0, None
        module_node = node.child_by_field_name("module_name")
        if module_node is not None:
            if module_node.type == "relative_import":
                prefix = next((c for c in module_node.children if c.type == "import_prefix"), None)
                level = text(prefix).count(".") if prefix is not None else 1
                dn = next((c for c in module_node.children if c.type == "dotted_name"), None)
                module = text(dn) if dn is not None else None
            elif module_node.type == "dotted_name":
                module = text(module_node)
        names = []
        for ch in node.children_by_field_name("name"):
            if ch.type == "aliased_import":
                nm_node = ch.child_by_field_name("name")
                al_node = ch.child_by_field_name("alias")
                nm = text(nm_node) if nm_node else ""
                al = text(al_node) if al_node else nm
                names.append((nm, al))
            elif ch.type in ("dotted_name", "identifier"):
                nm = text(ch)
                names.append((nm, nm))
        return {"level": level, "module": module, "names": names, "is_module_import": False, "raw": raw}

    # ----------------------------- calls ------------------------------------ #
    def parse_call(node, caller_id, enclosing_class, var_class):
        func = node.child_by_field_name("function")
        if func is None and node.type == "new_expression":
            func = node.child_by_field_name("constructor")
        if func is None:
            return
        receiver, callee = None, None
        if func.type == "identifier":
            callee = text(func)
        elif func.type in ("attribute", "member_expression"):
            obj = func.child_by_field_name("object")
            attr = func.child_by_field_name("attribute") or func.child_by_field_name("property")
            if attr is not None:
                callee = text(attr)
            if obj is not None and obj.type in ("identifier",):
                receiver = text(obj)
        if callee:
            calls.append({
                "caller_id": caller_id,
                "enclosing_class": enclosing_class,
                "file_id": fid,
                "receiver": receiver,
                "callee": callee,
                "var_class": var_class,
            })

    # ---------------------------- main walk --------------------------------- #
    def walk(node, parent_class, caller_id, enclosing_class, var_class):
        t = node.type

        if t in ("class_definition", "class_declaration"):
            name_node = node.child_by_field_name("name") or \
                next((c for c in node.children if c.type == "identifier"), None)
            if name_node is not None:
                cname = text(name_node)
                bases = []
                sc = node.child_by_field_name("superclasses")          # Python argument_list
                if sc is not None:
                    for ch in sc.children:
                        if ch.type in ("identifier", "attribute"):
                            bases.append(text(ch))
                heritage = node.child_by_field_name("superclass")       # JS/TS extends
                if heritage is not None:
                    bases.append(text(heritage))
                cdict = {"name": cname, "bases": bases, "methods": []}
                classes.append(cdict)
                class_by_name[cname] = cdict
                symbols_detail.append({
                    "kind": "class", "name": cname, "parent": None,
                    "text": text(node), "line_start": node.start_point[0], "line_end": node.end_point[0],
                })
                body = node.child_by_field_name("body") or node
                for c in body.children:
                    walk(c, cname, caller_id, enclosing_class, var_class)
                return

        if t in ("function_definition", "method_definition", "function_declaration"):
            name_node = node.child_by_field_name("name") or \
                next((c for c in node.children if c.type in ("identifier", "property_identifier")), None)
            if name_node is not None:
                fname = text(name_node)
                mid = method_id(parent_class, fname)
                if parent_class and parent_class in class_by_name:
                    class_by_name[parent_class]["methods"].append(fname)
                elif parent_class is None:
                    functions.append(fname)
                symbols_detail.append({
                    "kind": "method", "name": fname, "parent": parent_class,
                    "text": text(node), "line_start": node.start_point[0], "line_end": node.end_point[0],
                })
                fvc = collect_var_classes(node)
                body = node.child_by_field_name("body") or node
                for c in body.children:
                    walk(c, parent_class, mid, parent_class, fvc)
                return

        if t in ("import_statement", "import_from_statement"):
            try:
                imports.append(parse_import(node))
                import_raw.append(text(node))
            except Exception:
                pass

        if t in ("call", "call_expression", "new_expression"):
            parse_call(node, caller_id, enclosing_class, var_class)

        for c in node.children:
            walk(c, parent_class, caller_id, enclosing_class, var_class)

    walk(tree.root_node, None, None, None, {})

    return {
        "file_id": fid,
        "rel_path": rel_path,
        "language": language,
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
