"""
Unit tests for the pure relationship resolver (backend/core/graph_resolver.py).

These use hand-built IR fixtures (no tree-sitter, no Neo4j, no cloned repo) so
they run anywhere ``pytest`` runs. They pin the resolver's contract, especially
the NO-FABRICATION guarantees:

  * imports to modules outside the repo produce no DEPENDS_ON,
  * external / ambiguous base classes produce no INHERITS,
  * calls are resolved only by lexical scope and never by name-matching across
    unrelated files.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "core"))

import graph_resolver as gr  # noqa: E402
from symbol_extractor import module_parts_for  # noqa: E402

REPO = "demo"


def make_file(rel_path, classes=None, functions=None, imports=None, calls=None):
    mp, pp, is_init = module_parts_for(rel_path)
    return {
        "file_id": gr.file_id(REPO, rel_path),
        "rel_path": rel_path,
        "language": "python",
        "module_parts": mp,
        "package_parts": pp,
        "is_init": is_init,
        "classes": classes or [],
        "functions": functions or [],
        "imports": imports or [],
        "calls": calls or [],
    }


def imp(level=0, module=None, names=None, is_module_import=False):
    return {"level": level, "module": module, "names": names or [], "is_module_import": is_module_import}


def call(caller_id, callee, receiver=None, enclosing_class=None, file_id=None, var_class=None):
    return {
        "caller_id": caller_id, "enclosing_class": enclosing_class, "file_id": file_id,
        "receiver": receiver, "callee": callee, "var_class": var_class or {},
    }


# --------------------------------------------------------------------------- #
# DEPENDS_ON
# --------------------------------------------------------------------------- #

def test_depends_on_relative_import_resolves():
    a = make_file("pkg/a.py", imports=[imp(level=1, module="b", names=[("thing", "thing")])])
    b = make_file("pkg/b.py", functions=["thing"])
    edges = gr.resolve_depends_on([a, b], REPO)
    assert (a["file_id"], b["file_id"]) in edges
    assert len(edges) == 1


def test_depends_on_from_dot_import_submodule():
    # `from . import b` inside pkg -> depends on pkg/b.py
    a = make_file("pkg/a.py", imports=[imp(level=1, module=None, names=[("b", "b")])])
    b = make_file("pkg/b.py")
    edges = gr.resolve_depends_on([a, b], REPO)
    assert (a["file_id"], b["file_id"]) in edges


def test_depends_on_external_import_ignored():
    a = make_file("pkg/a.py", imports=[imp(level=0, module="django.conf", names=[("settings", "settings")])])
    edges = gr.resolve_depends_on([a], REPO)
    assert edges == set()


def test_depends_on_parent_relative_import():
    # pkg/sub/a.py doing `from .. import c` -> pkg/c.py
    a = make_file("pkg/sub/a.py", imports=[imp(level=2, module=None, names=[("c", "c")])])
    c = make_file("pkg/c.py")
    edges = gr.resolve_depends_on([a, c], REPO)
    assert (a["file_id"], c["file_id"]) in edges


# --------------------------------------------------------------------------- #
# INHERITS
# --------------------------------------------------------------------------- #

def test_inherits_same_file():
    f = make_file("pkg/a.py", classes=[
        {"name": "Base", "bases": [], "methods": []},
        {"name": "Child", "bases": ["Base"], "methods": []},
    ])
    edges = gr.resolve_inherits([f], REPO)
    assert (gr.class_id(f["file_id"], "Child"), gr.class_id(f["file_id"], "Base")) in edges
    assert len(edges) == 1


def test_inherits_imported_base():
    base_file = make_file("pkg/base.py", classes=[{"name": "Base", "bases": [], "methods": []}])
    child_file = make_file(
        "pkg/child.py",
        classes=[{"name": "Child", "bases": ["Base"], "methods": []}],
        imports=[imp(level=1, module="base", names=[("Base", "Base")])],
    )
    edges = gr.resolve_inherits([base_file, child_file], REPO)
    assert (gr.class_id(child_file["file_id"], "Child"), gr.class_id(base_file["file_id"], "Base")) in edges


def test_inherits_external_base_ignored():
    f = make_file("pkg/a.py", classes=[{"name": "MyError", "bases": ["Exception"], "methods": []}])
    assert gr.resolve_inherits([f], REPO) == set()


def test_inherits_ambiguous_name_ignored():
    # Two different 'Base' classes; a third inherits "Base" WITHOUT importing one.
    f1 = make_file("pkg/one.py", classes=[{"name": "Base", "bases": [], "methods": []}])
    f2 = make_file("pkg/two.py", classes=[{"name": "Base", "bases": [], "methods": []}])
    f3 = make_file("pkg/three.py", classes=[{"name": "Child", "bases": ["Base"], "methods": []}])
    edges = gr.resolve_inherits([f1, f2, f3], REPO)
    # Ambiguous -> must NOT guess which Base.
    assert all(not s.endswith("three.py_Child") for s, _ in edges)


def test_inherits_dotted_base_uses_last_component():
    # class X(models.Model) with Model NOT in repo -> no edge (external).
    f = make_file("pkg/a.py", classes=[{"name": "X", "bases": ["models.Model"], "methods": []}])
    assert gr.resolve_inherits([f], REPO) == set()


# --------------------------------------------------------------------------- #
# CALLS
# --------------------------------------------------------------------------- #

def test_calls_self_method():
    fid = gr.file_id(REPO, "pkg/a.py")
    caller = gr.method_id(fid, "C", "run")
    f = make_file("pkg/a.py", classes=[{"name": "C", "bases": [], "methods": ["run", "helper"]}],
                  calls=[call(caller, "helper", receiver="self", enclosing_class="C", file_id=fid)])
    edges = gr.resolve_calls([f], REPO)
    assert (caller, gr.method_id(fid, "C", "helper")) in edges


def test_calls_bare_same_file_function():
    fid = gr.file_id(REPO, "pkg/a.py")
    caller = gr.method_id(fid, None, "outer")
    f = make_file("pkg/a.py", functions=["outer", "inner"],
                  calls=[call(caller, "inner", receiver=None, file_id=fid)])
    edges = gr.resolve_calls([f], REPO)
    assert (caller, gr.method_id(fid, None, "inner")) in edges


def test_calls_alias_module_function():
    a = make_file("pkg/a.py")
    a_fid = a["file_id"]
    caller = gr.method_id(a_fid, None, "driver")
    a["functions"] = ["driver"]
    a["imports"] = [imp(level=1, module=None, names=[("b", "svc")])]  # from . import b as svc
    a["calls"] = [call(caller, "work", receiver="svc", file_id=a_fid)]
    b = make_file("pkg/b.py", functions=["work"])
    edges = gr.resolve_calls([a, b], REPO)
    assert (caller, gr.method_id(b["file_id"], None, "work")) in edges


def test_calls_var_constructed_class_method():
    # x = Worker(); x.run()  where Worker is imported from another file
    a = make_file("pkg/a.py")
    a_fid = a["file_id"]
    caller = gr.method_id(a_fid, None, "driver")
    a["functions"] = ["driver"]
    a["imports"] = [imp(level=1, module="w", names=[("Worker", "Worker")])]  # from .w import Worker
    a["calls"] = [call(caller, "run", receiver="x", file_id=a_fid, var_class={"x": "Worker"})]
    w = make_file("pkg/w.py", classes=[{"name": "Worker", "bases": [], "methods": ["run"]}])
    edges = gr.resolve_calls([a, w], REPO)
    assert (caller, gr.method_id(w["file_id"], "Worker", "run")) in edges


def test_calls_name_collision_not_linked():
    # Both files define foo(); a bare call to foo in A must resolve to A.foo only.
    a = make_file("pkg/a.py", functions=["foo", "caller_fn"])
    b = make_file("pkg/b.py", functions=["foo"])
    a_fid = a["file_id"]
    caller = gr.method_id(a_fid, None, "caller_fn")
    a["calls"] = [call(caller, "foo", receiver=None, file_id=a_fid)]
    edges = gr.resolve_calls([a, b], REPO)
    assert (caller, gr.method_id(a_fid, None, "foo")) in edges
    # Must NOT also link to b.foo.
    assert (caller, gr.method_id(b["file_id"], None, "foo")) not in edges


def test_calls_unresolved_receiver_not_linked():
    # obj.method() where obj is neither self, an import alias, nor a constructed var.
    fid = gr.file_id(REPO, "pkg/a.py")
    caller = gr.method_id(fid, None, "f")
    other = make_file("pkg/b.py", classes=[{"name": "K", "bases": [], "methods": ["method"]}])
    a = make_file("pkg/a.py", functions=["f"],
                  calls=[call(caller, "method", receiver="obj", file_id=fid)])
    edges = gr.resolve_calls([a, other], REPO)
    # No safe resolution -> no edge at all.
    assert all(s != caller for s, _ in edges)


def test_calls_constructor_not_treated_as_method_call():
    # y = Worker()  -- the constructor call itself must not create a CALLS edge
    # to some same-named method; only real method invocations do.
    a = make_file("pkg/a.py")
    a_fid = a["file_id"]
    caller = gr.method_id(a_fid, None, "driver")
    a["functions"] = ["driver"]
    a["imports"] = [imp(level=1, module="w", names=[("Worker", "Worker")])]
    # bare call "Worker" (the construction) — Worker is a class, not a function.
    a["calls"] = [call(caller, "Worker", receiver=None, file_id=a_fid)]
    w = make_file("pkg/w.py", classes=[{"name": "Worker", "bases": [], "methods": ["run"]}])
    edges = gr.resolve_calls([a, w], REPO)
    assert edges == set()
