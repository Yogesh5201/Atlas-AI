"""
Unit tests for the stdlib-`ast` Python front-end (backend/core/py_ast_extractor.py).

These feed real Python *source strings* to the extractor and assert on the IR it
produces AND on the relationships the resolver derives from that IR. They pin the
contract that makes the extractor a safe drop-in for the tree-sitter path, and
re-assert the NO-FABRICATION guarantees at the extractor boundary:

  * name collisions across files never link,
  * external / unresolvable references never produce an edge,
  * the IR shape matches what graph_mapper + graph_resolver consume.

Run under pytest, or via the stdlib collector used in this repo (no third-party
deps required).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "core"))

import graph_resolver as gr  # noqa: E402
from py_ast_extractor import extract_python_symbols  # noqa: E402

REPO = "demo"


def ex(rel_path, source):
    return extract_python_symbols(REPO, rel_path, source)


# --------------------------------------------------------------------------- #
# IR shape / extraction
# --------------------------------------------------------------------------- #

def test_ir_has_expected_keys():
    f = ex("pkg/a.py", "x = 1\n")
    for k in ("file_id", "rel_path", "language", "module_parts", "package_parts",
              "is_init", "classes", "functions", "symbols_detail", "imports",
              "import_raw", "calls"):
        assert k in f, f"missing key {k}"
    assert f["language"] == "python"
    assert f["file_id"] == gr.file_id(REPO, "pkg/a.py")


def test_extracts_classes_bases_and_methods():
    src = (
        "class Base:\n"
        "    def a(self):\n"
        "        pass\n"
        "class Child(Base):\n"
        "    def b(self):\n"
        "        pass\n"
    )
    f = ex("pkg/a.py", src)
    names = {c["name"]: c for c in f["classes"]}
    assert set(names) == {"Base", "Child"}
    assert names["Child"]["bases"] == ["Base"]
    assert names["Base"]["methods"] == ["a"]
    assert names["Child"]["methods"] == ["b"]


def test_class_methods_not_counted_as_module_functions():
    # The distinction the resolver relies on: a class method belongs to its
    # class (parent set), never to the module-level `functions` list. (Nested
    # functions inside a module-level def are treated as module functions --
    # the same behaviour as the tree-sitter front-end this replaces.)
    src = (
        "def top():\n"
        "    pass\n"
        "class C:\n"
        "    def m(self):\n"
        "        pass\n"
    )
    f = ex("pkg/a.py", src)
    assert "top" in f["functions"]        # module-level def is a module function
    assert "m" not in f["functions"]      # class method is NOT a module function
    assert {c["name"]: c for c in f["classes"]}["C"]["methods"] == ["m"]


def test_symbols_detail_carries_text_and_zero_based_lines():
    src = "class Foo:\n    def bar(self):\n        pass\n"
    f = ex("pkg/a.py", src)
    by = {(s["kind"], s["name"]): s for s in f["symbols_detail"]}
    cls = by[("class", "Foo")]
    assert cls["line_start"] == 0                 # 0-based like tree-sitter start_point[0]
    assert cls["text"].startswith("class Foo")
    meth = by[("method", "bar")]
    assert meth["parent"] == "Foo"
    assert meth["line_start"] == 1
    assert "def bar" in meth["text"]


def test_import_parsing_levels_and_aliases():
    src = (
        "import os\n"
        "import numpy as np\n"
        "from . import geometry as geo\n"
        "from .. import constants as C\n"
        "from .hos_engine import DutyEvent, HOSSimulator\n"
        "from django.conf import settings\n"
    )
    f = ex("pkg/sub/a.py", src)
    imps = f["imports"]
    # import os
    assert any(i["level"] == 0 and i["module"] is None and ("os", "os") in i["names"] and i["is_module_import"] for i in imps)
    # import numpy as np
    assert any(("numpy", "np") in i["names"] for i in imps)
    # from . import geometry as geo  -> level 1, module None, name aliased
    assert any(i["level"] == 1 and i["module"] is None and ("geometry", "geo") in i["names"] for i in imps)
    # from .. import constants as C  -> level 2
    assert any(i["level"] == 2 and i["module"] is None and ("constants", "C") in i["names"] for i in imps)
    # from .hos_engine import DutyEvent, HOSSimulator -> level 1, module hos_engine
    assert any(i["level"] == 1 and i["module"] == "hos_engine"
               and ("DutyEvent", "DutyEvent") in i["names"] and ("HOSSimulator", "HOSSimulator") in i["names"]
               for i in imps)
    # from django.conf import settings -> absolute, level 0
    assert any(i["level"] == 0 and i["module"] == "django.conf" and ("settings", "settings") in i["names"] for i in imps)
    assert len(f["import_raw"]) == 6


def test_call_receiver_and_callee_capture():
    src = (
        "def f():\n"
        "    routing.geocode(x)\n"      # attribute call: receiver=routing, callee=geocode
        "    helper()\n"                # bare call: callee=helper
        "    obj.attr.method()\n"       # nested attribute: receiver must stay None (not a plain Name)
    )
    f = ex("pkg/a.py", src)
    got = {(c["receiver"], c["callee"]) for c in f["calls"]}
    assert ("routing", "geocode") in got
    assert (None, "helper") in got
    assert (None, "method") in got     # callee captured, receiver intentionally not resolved


# --------------------------------------------------------------------------- #
# End-to-end through the resolver (extractor + resolver together)
# --------------------------------------------------------------------------- #

def test_e2e_depends_on_relative_import():
    a = ex("pkg/a.py", "from . import b\n")
    b = ex("pkg/b.py", "def thing():\n    pass\n")
    edges = gr.resolve_depends_on([a, b], REPO)
    assert (a["file_id"], b["file_id"]) in edges


def test_e2e_inherits_same_file_but_not_external():
    src = (
        "class Base:\n    pass\n"
        "class Child(Base):\n    pass\n"
        "class Err(Exception):\n    pass\n"   # external base -> must NOT link
    )
    f = ex("pkg/a.py", src)
    edges = gr.resolve_inherits([f], REPO)
    assert (gr.class_id(f["file_id"], "Child"), gr.class_id(f["file_id"], "Base")) in edges
    assert not any(s.endswith("_Err") for s, _ in edges)


def test_e2e_alias_call_resolves_across_files():
    # Mirrors simulator.py: `from . import graphhopper_client as routing; routing.geocode(...)`
    a = ex("pkg/a.py",
           "from . import client as routing\n"
           "def driver():\n"
           "    routing.geocode('x')\n")
    b = ex("pkg/client.py", "def geocode(q):\n    return q\n")
    edges = gr.resolve_calls([a, b], REPO)
    caller = gr.method_id(a["file_id"], None, "driver")
    assert (caller, gr.method_id(b["file_id"], None, "geocode")) in edges


def test_e2e_constructed_var_method_call_resolves():
    # Mirrors simulator.py: `sim = HOSSimulator(...); sim.run()`
    a = ex("pkg/a.py",
           "from .engine import HOSSimulator\n"
           "def driver():\n"
           "    sim = HOSSimulator(track=1)\n"
           "    sim.run()\n")
    w = ex("pkg/engine.py",
           "class HOSSimulator:\n"
           "    def run(self):\n"
           "        pass\n")
    edges = gr.resolve_calls([a, w], REPO)
    caller = gr.method_id(a["file_id"], None, "driver")
    assert (caller, gr.method_id(w["file_id"], "HOSSimulator", "run")) in edges


def test_e2e_name_collision_not_linked():
    # Both files define foo(); a bare call in A must resolve ONLY to A.foo.
    a = ex("pkg/a.py",
           "def foo():\n    pass\n"
           "def caller_fn():\n    foo()\n")
    b = ex("pkg/b.py", "def foo():\n    pass\n")
    edges = gr.resolve_calls([a, b], REPO)
    caller = gr.method_id(a["file_id"], None, "caller_fn")
    assert (caller, gr.method_id(a["file_id"], None, "foo")) in edges
    assert (caller, gr.method_id(b["file_id"], None, "foo")) not in edges


def test_e2e_unresolved_receiver_not_linked():
    # obj.method() where obj is neither self, an import alias, nor a constructed var.
    a = ex("pkg/a.py",
           "def f():\n    obj.method()\n")
    other = ex("pkg/b.py",
               "class K:\n    def method(self):\n        pass\n")
    edges = gr.resolve_calls([a, other], REPO)
    caller = gr.method_id(a["file_id"], None, "f")
    assert all(s != caller for s, _ in edges)
