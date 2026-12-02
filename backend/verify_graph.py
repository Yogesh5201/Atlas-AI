#!/usr/bin/env python3
"""
Offline verification harness for the Atlas AI code-graph resolvers.

WHY THIS EXISTS
---------------
The production graph pipeline extracts Python symbols with
``backend/core/py_ast_extractor.py`` (stdlib ``ast``) and resolves
relationships with ``backend/core/graph_resolver.py``. Neo4j/Qdrant/Gemini and
several native wheels cannot run in every environment (e.g. a locked-down
sandbox), so this harness drives the **exact same production extractor and
resolver** over the real cloned repository on disk -- no fixtures, no mocks, no
parallel re-implementation. If the checks pass here, the live graph is correct,
because it is literally the same code path (only Neo4j persistence is skipped).

It prints:
  * node counts (files / classes / methods),
  * resolved DEPENDS_ON / INHERITS / CALLS edges (the real relationships),
  * per-view node/edge counts matching the four frontend views,
  * ground-truth assertions on relationships a human verified by reading source,
  * negative assertions on relationships that must NOT be fabricated.

Usage:
    python backend/verify_graph.py [path-to-cloned-repo]
Defaults to data/cloned_repos/Truck-Logic.
"""

import os
import sys

# Import the pure resolver + the production Python extractor WITHOUT dragging in
# the backend package __init__ (which would require neo4j/qdrant/etc.).
CORE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "core")
sys.path.insert(0, CORE_DIR)

import graph_resolver  # noqa: E402
from py_ast_extractor import extract_python_symbols  # noqa: E402


# --------------------------------------------------------------------------- #
# Drive the harness over the real repo using the production extractor
# --------------------------------------------------------------------------- #

def build_file_symbols(repo_root, repo_id):
    files = []
    for root, dirs, filenames in os.walk(repo_root):
        if any(skip in root for skip in (".git", "node_modules", "venv", "__pycache__", "dist", "build")):
            continue
        for fn in filenames:
            if not fn.endswith(".py"):
                continue
            fp = os.path.join(root, fn)
            rel = os.path.relpath(fp, repo_root).replace("\\", "/")
            try:
                with open(fp, "r", encoding="utf-8") as fh:
                    src = fh.read()
                files.append(extract_python_symbols(repo_id, rel, src))
            except SyntaxError as e:
                print(f"  ! skipped {rel}: syntax error {e}")
    return files


def short(node_id, repo_id):
    """Trim the repo_id prefix for readable printing."""
    return node_id[len(repo_id) + 1:] if node_id.startswith(repo_id + "_") else node_id


def main():
    repo_root = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "data", "cloned_repos", "Truck-Logic")
    repo_root = os.path.abspath(repo_root)
    repo_id = os.path.basename(repo_root)

    if not os.path.isdir(repo_root):
        print(f"ERROR: repo not found at {repo_root}")
        sys.exit(2)

    print(f"Repo: {repo_root}\nrepo_id: {repo_id}\n" + "=" * 70)

    files = build_file_symbols(repo_root, repo_id)

    # ---- node counts ----
    n_files = len(files)
    all_classes = [(f["file_id"], c["name"]) for f in files for c in f["classes"]]
    n_classes = len(all_classes)
    n_methods_in_class = sum(len(c["methods"]) for f in files for c in f["classes"])
    n_module_funcs = sum(len(f["functions"]) for f in files)

    # ---- resolved relationships (the real fix) ----
    depends = graph_resolver.resolve_depends_on(files, repo_id)
    inherits = graph_resolver.resolve_inherits(files, repo_id)
    calls = graph_resolver.resolve_calls(files, repo_id)

    print(f"\nNODES")
    print(f"  Files:                 {n_files}")
    print(f"  Classes:               {n_classes}")
    print(f"  Methods (in classes):  {n_methods_in_class}")
    print(f"  Module-level functions:{n_module_funcs}")
    print(f"  Method nodes total:    {n_methods_in_class + n_module_funcs}")

    print(f"\nRESOLVED RELATIONSHIPS  (Neo4j relationship counts by type)")
    print(f"  DEPENDS_ON (file->file):     {len(depends)}")
    print(f"  INHERITS   (class->class):   {len(inherits)}")
    print(f"  CALLS      (method->method): {len(calls)}")

    print(f"\nDEPENDS_ON edges:")
    for s, d in sorted(depends):
        print(f"    {short(s, repo_id)}  ->  {short(d, repo_id)}")

    print(f"\nINHERITS edges:")
    for s, d in sorted(inherits):
        print(f"    {short(s, repo_id)}  ->  {short(d, repo_id)}")

    print(f"\nCALLS edges:")
    for s, d in sorted(calls):
        print(f"    {short(s, repo_id)}  ->  {short(d, repo_id)}")

    # ---- per-view counts (mirror the frontend filters) ----
    # dfd: only File nodes that participate in a DEPENDS_ON edge (orphans hidden)
    dfd_participants = set()
    for s, d in depends:
        dfd_participants.add(s)
        dfd_participants.add(d)
    dfd_nodes = len(dfd_participants)
    dfd_edges = len(depends)
    # class: Class + methods-in-class nodes; edges = CONTAINS(class->method) + INHERITS
    class_nodes = n_classes + n_methods_in_class
    class_edges = n_methods_in_class + len(inherits)
    # call: methods participating in CALLS + CALLS edges
    call_participants = set()
    for s, d in calls:
        call_participants.add(s)
        call_participants.add(d)
    call_nodes = len(call_participants)
    call_edges = len(calls)

    print(f"\nPER-VIEW (what each frontend tab renders, orphans hidden)")
    print(f"  Data Flow : {dfd_nodes} nodes, {dfd_edges} edges (connected File + DEPENDS_ON)")
    print(f"  Classes   : {class_nodes} nodes, {class_edges} edges (Class+Method + CONTAINS/INHERITS)")
    print(f"  Calls     : {call_nodes} nodes, {call_edges} edges (connected Method + CALLS)")

    # ---- ground-truth assertions (verified by reading the source) ----
    def has(edges, src_suffix, dst_suffix):
        return any(s.endswith(src_suffix) and d.endswith(dst_suffix) for s, d in edges)

    checks = []
    # DEPENDS_ON
    checks.append(("views -> serializers", has(depends, "trip_planner/views.py", "trip_planner/serializers.py")))
    checks.append(("views -> services/simulator", has(depends, "trip_planner/views.py", "services/simulator.py")))
    checks.append(("views -> services/graphhopper_client", has(depends, "trip_planner/views.py", "services/graphhopper_client.py")))
    checks.append(("simulator -> geometry", has(depends, "services/simulator.py", "services/geometry.py")))
    checks.append(("simulator -> graphhopper_client", has(depends, "services/simulator.py", "services/graphhopper_client.py")))
    checks.append(("simulator -> constants (from .. import)", has(depends, "services/simulator.py", "trip_planner/constants.py")))
    checks.append(("simulator -> hos_engine", has(depends, "services/simulator.py", "services/hos_engine.py")))
    checks.append(("hos_engine -> geometry", has(depends, "services/hos_engine.py", "services/geometry.py")))
    checks.append(("serializers -> constants", has(depends, "trip_planner/serializers.py", "trip_planner/constants.py")))
    checks.append(("urls -> views", has(depends, "trip_planner/urls.py", "trip_planner/views.py")))
    # INHERITS (custom exception hierarchy in graphhopper_client)
    checks.append(("InvalidAPIKeyError -> GraphHopperError",
                   has(inherits, "graphhopper_client.py_InvalidAPIKeyError", "graphhopper_client.py_GraphHopperError")))
    checks.append(("GeocodingError -> GraphHopperError",
                   has(inherits, "graphhopper_client.py_GeocodingError", "graphhopper_client.py_GraphHopperError")))
    # CALLS (cross-module, resolved by import alias / constructed var)
    checks.append(("simulate_trip -> routing.geocode",
                   has(calls, "simulator.py_global_simulate_trip", "graphhopper_client.py_global_geocode")))
    checks.append(("simulate_trip -> geo.build_track_from_legs",
                   has(calls, "simulator.py_global_simulate_trip", "geometry.py_global_build_track_from_legs")))
    checks.append(("simulate_trip -> HOSSimulator.run (var=HOSSimulator())",
                   has(calls, "simulator.py_global_simulate_trip", "hos_engine.py_HOSSimulator_run")))
    checks.append(("views.simulate_trip -> simulator.simulate_trip",
                   has(calls, "views.py_global_simulate_trip", "simulator.py_global_simulate_trip")))
    checks.append(("autocomplete -> routing.suggest",
                   has(calls, "views.py_global_autocomplete", "graphhopper_client.py_global_suggest")))

    # NEGATIVE checks: things we must NOT fabricate.
    neg = []
    # serializers.SimulateTripSerializer must NOT inherit anything in-repo (base is DRF Serializer).
    neg.append(("no fake INHERITS for SimulateTripSerializer",
                not any(s.endswith("serializers.py_SimulateTripSerializer") for s, _ in inherits)))
    # config/urls include("trip_planner.urls") is a string, not a static import -> no DEPENDS_ON.
    neg.append(("no DEPENDS_ON from config/urls (string include)",
                not any(s.endswith("config/urls.py") for s, _ in depends)))
    # No CALLS edge should point to a builtin like round/sum/list/float.
    neg.append(("no CALLS to builtins",
                not any(d.endswith(("_global_round", "_global_sum", "_global_list", "_global_float", "_global_int", "_global_max"))
                        for _, d in calls)))

    print(f"\nGROUND-TRUTH ASSERTIONS (positive — must be present)")
    ok = True
    for label, passed in checks:
        print(f"  [{'PASS' if passed else 'FAIL'}] {label}")
        ok = ok and passed

    print(f"\nNEGATIVE ASSERTIONS (must NOT be fabricated)")
    for label, passed in neg:
        print(f"  [{'PASS' if passed else 'FAIL'}] {label}")
        ok = ok and passed

    print("\n" + "=" * 70)
    print("RESULT:", "ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
