import json
import os
from collections import defaultdict, deque
from typing import Dict, List, Set

LOCAL_GRAPH_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../data/local_graphs"))


def count_circular_dependency_nodes(depends_edges: List[tuple]) -> int:
    """Count distinct nodes participating in at least one cycle (SCC size > 1 or self-loop)."""
    adj: Dict[str, List[str]] = defaultdict(list)
    nodes: Set[str] = set()
    self_loops: Set[str] = set()
    for src, dst in depends_edges:
        if src == dst:
            self_loops.add(src)
        adj[src].append(dst)
        nodes.add(src)
        nodes.add(dst)

    index_counter = [0]
    indices: Dict[str, int] = {}
    lowlink: Dict[str, int] = {}
    stack: List[str] = []
    on_stack: Set[str] = set()
    cyclic_nodes: Set[str] = set(self_loops)

    def strongconnect(v: str):
        indices[v] = index_counter[0]
        lowlink[v] = index_counter[0]
        index_counter[0] += 1
        stack.append(v)
        on_stack.add(v)

        for w in adj.get(v, []):
            if w not in indices:
                strongconnect(w)
                lowlink[v] = min(lowlink[v], lowlink[w])
            elif w in on_stack:
                lowlink[v] = min(lowlink[v], indices[w])

        if lowlink[v] == indices[v]:
            scc = []
            while True:
                w = stack.pop()
                on_stack.remove(w)
                scc.append(w)
                if w == v:
                    break
            if len(scc) > 1:
                cyclic_nodes.update(scc)

    for n in list(nodes):
        if n not in indices:
            strongconnect(n)

    return len(cyclic_nodes)


class LocalGraphStore:
    """Lightweight disk-persisted graph store used alongside/fallback to Neo4j."""

    def __init__(self):
        os.makedirs(LOCAL_GRAPH_DIR, exist_ok=True)

    @staticmethod
    def _path(repo_id: str) -> str:
        safe_id = "".join(c if c.isalnum() or c in ("-", "_", ".") else "_" for c in repo_id)
        return os.path.join(LOCAL_GRAPH_DIR, f"{safe_id}.json")

    def exists(self, repo_id: str) -> bool:
        return os.path.exists(self._path(repo_id))

    def save_graph(self, repo_id: str, nodes: Dict[str, dict], edges: List[dict]):
        os.makedirs(LOCAL_GRAPH_DIR, exist_ok=True)
        # Deduplicate edges
        seen = set()
        dedup_edges = []
        for e in edges:
            key = (e.get("source"), e.get("target"), e.get("type"), e.get("target_name"))
            if key not in seen:
                seen.add(key)
                dedup_edges.append(e)

        with open(self._path(repo_id), "w", encoding="utf-8") as f:
            json.dump({"repo_id": repo_id, "nodes": nodes, "edges": dedup_edges}, f)

    def load_graph(self, repo_id: str) -> dict:
        p = self._path(repo_id)
        if not os.path.exists(p):
            return {"nodes": {}, "edges": []}
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)

    def get_architecture(self, repo_id: str) -> dict:
        data = self.load_graph(repo_id)
        nodes_map = data.get("nodes", {})
        formatted_nodes = []
        for node_id, props in nodes_map.items():
            node_obj = dict(props)
            node_obj["id"] = node_id
            if "name" in node_obj:
                node_obj["label"] = node_obj["name"]
            elif "path" in node_obj:
                node_obj["label"] = node_obj["path"].split("/")[-1] or node_obj["path"]
            else:
                node_obj["label"] = node_id.split("_")[-1]
            formatted_nodes.append(node_obj)

        edges = [
            {"source": e["source"], "target": e["target"], "type": e["type"]}
            for e in data.get("edges", [])
            if e.get("source") in nodes_map and e.get("target") in nodes_map
        ]
        return {"nodes": formatted_nodes, "edges": edges}

    def get_overview(self, repo_id: str) -> dict:
        data = self.load_graph(repo_id)
        nodes_map = data.get("nodes", {})
        edges = data.get("edges", [])

        files_count = sum(1 for n in nodes_map.values() if n.get("type") == "File")
        classes_count = sum(1 for n in nodes_map.values() if n.get("type") == "Class")
        methods_count = sum(1 for n in nodes_map.values() if n.get("type") == "Method")
        deps_count = sum(1 for e in edges if e.get("type") in ("CALLS", "IMPORTS", "DEPENDS_ON"))

        depends_edges = [(e["source"], e["target"]) for e in edges if e.get("type") == "DEPENDS_ON"]
        circular = count_circular_dependency_nodes(depends_edges)

        return {
            "files": files_count,
            "classes": classes_count,
            "methods": methods_count,
            "dependencies": deps_count,
            "circular_dependencies": circular,
        }

    def get_file_metrics(self, repo_id: str) -> List[dict]:
        data = self.load_graph(repo_id)
        results = []
        for n in data.get("nodes", {}).values():
            if n.get("type") == "File":
                results.append({
                    "file": n.get("path", "Unknown"),
                    "lines_of_code": n.get("loc"),
                    "cyclomatic_complexity": n.get("cyclomatic_complexity"),
                    "essential_complexity": n.get("essential_complexity"),
                    "design_complexity": n.get("design_complexity"),
                    "halstead_length": n.get("halstead_length"),
                })
        return results

    def get_impact(self, repo_id: str, node_id: str) -> dict:
        data = self.load_graph(repo_id)
        nodes_map = data.get("nodes", {})
        if node_id not in nodes_map:
            return {"affected_count": 0, "affected_files": []}

        node_type = nodes_map[node_id].get("type")
        rel_type = "CALLS" if node_type == "Method" else "DEPENDS_ON"

        reverse_adj: Dict[str, List[str]] = defaultdict(list)
        for e in data.get("edges", []):
            if e.get("type") == rel_type and e.get("target") and e.get("source"):
                reverse_adj[e["target"]].append(e["source"])

        visited = {node_id}
        affected: Set[str] = set()
        queue = deque([(node_id, 0)])
        while queue:
            curr, depth = queue.popleft()
            if depth >= 3:
                continue
            for dep in reverse_adj.get(curr, []):
                if dep not in visited:
                    visited.add(dep)
                    affected.add(nodes_map.get(dep, {}).get("path") or nodes_map.get(dep, {}).get("name") or dep)
                    queue.append((dep, depth + 1))

        return {"affected_count": len(affected), "affected_files": sorted(affected)}

    def get_dependencies(self, repo_id: str) -> List[dict]:
        data = self.load_graph(repo_id)
        nodes_map = data.get("nodes", {})
        counts: Dict[tuple, int] = defaultdict(int)
        for e in data.get("edges", []):
            if e.get("type") in ("DEPENDS_ON", "IMPORTS"):
                src_node = nodes_map.get(e.get("source"), {})
                if src_node.get("type") != "File":
                    continue
                src_path = src_node.get("path", e.get("source"))
                tgt = e.get("target_name") or nodes_map.get(e.get("target"), {}).get("path") or e.get("target")
                if tgt:
                    counts[(src_path, tgt)] += 1

        return [{"source": s, "target": t, "weight": w} for (s, t), w in counts.items()]

    def get_metrics(self, repo_id: str) -> dict:
        data = self.load_graph(repo_id)
        locs = []
        vgs = []
        for n in data.get("nodes", {}).values():
            if n.get("type") == "File":
                if n.get("loc") is not None:
                    locs.append(n["loc"])
                if n.get("cyclomatic_complexity") is not None:
                    vgs.append(n["cyclomatic_complexity"])
        return {
            "total_loc": int(sum(locs)),
            "avg_complexity": float(sum(vgs) / len(vgs)) if vgs else 0.0,
        }

    def get_file_structural_context(self, repo_id: str, file_path: str) -> dict:
        data = self.load_graph(repo_id)
        nodes_map = data.get("nodes", {})
        file_id = f"{repo_id}_{file_path}"
        imports = []
        depends_on = []
        for e in data.get("edges", []):
            if e.get("source") == file_id:
                if e.get("type") == "IMPORTS" and e.get("target_name"):
                    imports.append(e["target_name"])
                elif e.get("type") == "DEPENDS_ON":
                    tgt_path = nodes_map.get(e.get("target"), {}).get("path")
                    if tgt_path:
                        depends_on.append(tgt_path)
        return {"imports": list(dict.fromkeys(imports))[:25], "depends_on": list(dict.fromkeys(depends_on))}


local_graph_store = LocalGraphStore()
