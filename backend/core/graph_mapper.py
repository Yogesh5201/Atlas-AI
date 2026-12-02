import os
from backend.core.database import neo4j_service
from backend.core.parser import parser_service
from backend.core.metrics import MetricsExtractor
from backend.core.job_store import job_store
from backend.core.semantic_indexer import semantic_indexer
from backend.core.vector_db import vector_db
from backend.core.symbol_extractor import extract_file_symbols
from backend.core.py_ast_extractor import extract_python_symbols
from backend.core import graph_resolver
from backend.core.local_graph import local_graph_store


class GraphMapper:
    """Builds the code graph in Neo4j (when available) and LocalGraphStore from a cloned repository.

    Structural nodes/edges (Repository/Directory/File/Class/Method + CONTAINS)
    are created directly from a single tree-sitter pass per file. The *semantic*
    relationships between symbols -- DEPENDS_ON (file->file), INHERITS
    (class->class) and CALLS (method->method) -- are computed once, after all
    files are indexed, by the framework-free resolvers in ``graph_resolver``.

    No relationship is fabricated: DEPENDS_ON is only created when an import
    resolves to a real file in the repo, INHERITS only when a base class is
    defined in the repo, and CALLS only when a call-site resolves by lexical
    scope (self/same-file/imported-symbol/imported-module/constructed-var).
    Unresolvable references are intentionally dropped rather than guessed, and
    calls are never matched to same-named methods in unrelated files.
    """

    def __init__(self, repo_id: str, repo_path: str, job_id: str = None):
        self.repo_id = repo_id
        self.repo_path = repo_path
        self.job_id = job_id
        # Accumulated per-file IR consumed by the resolvers after indexing.
        self.file_symbols = []
        self.local_nodes = {}
        self.local_edges = []
        self.use_neo4j = neo4j_service.is_available()

    def _neo4j_query(self, query: str, parameters: dict = None):
        if not self.use_neo4j:
            return
        try:
            neo4j_service.run_query(query, parameters)
        except Exception as e:
            print(f"Neo4j write disabled for remaining run due to error: {e}")
            self.use_neo4j = False

    def map_repository(self):
        self.local_nodes[self.repo_id] = {"id": self.repo_id, "type": "Repository", "path": self.repo_path}
        self._neo4j_query("MERGE (r:Repository {id: $repo_id, path: $repo_path})",
                          {"repo_id": self.repo_id, "repo_path": self.repo_path})

        supported_exts = {
            ".py": "python",
            ".js": "javascript",
            ".jsx": "javascript",
            ".ts": "typescript",
            ".tsx": "tsx",
            ".java": "java",
        }

        total_files = 0
        valid_files = []
        for root, dirs, files in os.walk(self.repo_path):
            if ".git" in root or "node_modules" in root or "venv" in root or "__pycache__" in root or "dist" in root or "build" in root:
                continue

            # Map directory structure
            rel_dir = os.path.relpath(root, self.repo_path)
            if rel_dir == ".":
                rel_dir = ""
            if rel_dir:
                rel_dir = rel_dir.replace("\\", "/")
                dir_id = f"{self.repo_id}_{rel_dir}"
                parent_dir = os.path.dirname(rel_dir)
                parent_id = f"{self.repo_id}_{parent_dir}" if parent_dir else self.repo_id

                self.local_nodes[dir_id] = {"id": dir_id, "type": "Directory", "path": rel_dir}
                self.local_edges.append({"source": parent_id, "target": dir_id, "type": "CONTAINS"})

                self._neo4j_query("""
                MERGE (d:Directory {id: $dir_id, path: $rel_dir})
                """, {"dir_id": dir_id, "rel_dir": rel_dir})

                # Link to parent (Repository or Directory)
                if parent_dir:
                    self._neo4j_query("""
                    MATCH (p:Directory {id: $parent_id}), (d:Directory {id: $dir_id})
                    MERGE (p)-[:CONTAINS]->(d)
                    """, {"parent_id": parent_id, "dir_id": dir_id})
                else:
                    self._neo4j_query("""
                    MATCH (r:Repository {id: $parent_id}), (d:Directory {id: $dir_id})
                    MERGE (r)-[:CONTAINS]->(d)
                    """, {"parent_id": parent_id, "dir_id": dir_id})

            for file in files:
                ext = os.path.splitext(file)[1]
                if ext in supported_exts:
                    valid_files.append((os.path.join(root, file), supported_exts[ext]))
                    total_files += 1

        if self.job_id:
            job_store.update_job(self.job_id, total_files=total_files, files_processed=0)

        processed = 0
        for file_path, language in valid_files:
            rel_path = os.path.relpath(file_path, self.repo_path).replace("\\", "/")
            self._process_file(file_path, rel_path, language)
            processed += 1
            if self.job_id:
                prog = 10 + int(65 * (processed / max(1, total_files)))
                stage_status = "metrics" if prog > 45 else "parsing"
                job_store.update_job(self.job_id, status=stage_status, files_processed=processed, progress=prog)

        if self.job_id:
            job_store.update_job(self.job_id, status="graph", stage="Building Architecture Graph", progress=85)

        # ---- Resolve semantic relationships from the accumulated IR ---- #
        self._write_resolved_relationships()
        local_graph_store.save_graph(self.repo_id, self.local_nodes, self.local_edges)

    def _write_resolved_relationships(self):
        """Compute DEPENDS_ON / INHERITS / CALLS with the pure resolvers and
        MERGE them onto the already-created nodes (matching by repo-scoped id)."""
        depends = graph_resolver.resolve_depends_on(self.file_symbols, self.repo_id)
        inherits = graph_resolver.resolve_inherits(self.file_symbols, self.repo_id)
        calls = graph_resolver.resolve_calls(self.file_symbols, self.repo_id)

        for s, d in depends:
            self.local_edges.append({"source": s, "target": d, "type": "DEPENDS_ON"})
        for s, d in inherits:
            self.local_edges.append({"source": s, "target": d, "type": "INHERITS"})
        for s, d in calls:
            self.local_edges.append({"source": s, "target": d, "type": "CALLS"})

        if depends:
            self._neo4j_query("""
            UNWIND $edges AS e
            MATCH (a:File {id: e.src}), (b:File {id: e.dst})
            MERGE (a)-[:DEPENDS_ON]->(b)
            """, {"edges": [{"src": s, "dst": d} for s, d in depends]})

        if inherits:
            self._neo4j_query("""
            UNWIND $edges AS e
            MATCH (a:Class {id: e.src}), (b:Class {id: e.dst})
            MERGE (a)-[:INHERITS]->(b)
            """, {"edges": [{"src": s, "dst": d} for s, d in inherits]})

        if calls:
            self._neo4j_query("""
            UNWIND $edges AS e
            MATCH (a:Method {id: e.src}), (b:Method {id: e.dst})
            MERGE (a)-[:CALLS]->(b)
            """, {"edges": [{"src": s, "dst": d} for s, d in calls]})

    def _process_file(self, file_path: str, rel_path: str, language: str):
        file_id = f"{self.repo_id}_{rel_path}"
        try:
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                content_str = f.read()
                content_bytes = content_str.encode("utf-8")
            tree = parser_service.parse_file(file_path, language)
        except Exception as e:
            print(f"Error parsing {file_path}: {e}")
            return

        parent_dir = os.path.dirname(rel_path)
        parent_id = f"{self.repo_id}_{parent_dir}" if parent_dir else self.repo_id

        if parent_dir:
            query_file = """
            MERGE (d:Directory {id: $parent_id})
            MERGE (f:File {id: $file_id, path: $rel_path, language: $language})
            MERGE (d)-[:CONTAINS]->(f)
            """
        else:
            query_file = """
            MERGE (r:Repository {id: $parent_id})
            MERGE (f:File {id: $file_id, path: $rel_path, language: $language})
            MERGE (r)-[:CONTAINS]->(f)
            """

        self._neo4j_query(query_file, {
            "parent_id": parent_id,
            "file_id": file_id,
            "rel_path": rel_path,
            "language": language
        })

        loc = MetricsExtractor.calculate_loc(content_str)
        vg = MetricsExtractor.calculate_cyclomatic_complexity(tree.root_node, language)
        evg = MetricsExtractor.calculate_essential_complexity(tree.root_node, cyclomatic=vg)
        ivg = MetricsExtractor.calculate_design_complexity(tree.root_node, cyclomatic=vg)
        n = MetricsExtractor.calculate_halstead_length(tree.root_node)

        self.local_nodes[file_id] = {
            "id": file_id,
            "type": "File",
            "path": rel_path,
            "language": language,
            "loc": loc,
            "cyclomatic_complexity": vg,
            "essential_complexity": evg,
            "design_complexity": ivg,
            "halstead_length": n,
        }
        self.local_edges.append({"source": parent_id, "target": file_id, "type": "CONTAINS"})

        self._neo4j_query("""
        MATCH (f:File {id: $file_id})
        SET f.loc = $loc, f.cyclomatic_complexity = $vg, f.essential_complexity = $evg, f.design_complexity = $ivg, f.halstead_length = $n
        """, {"file_id": file_id, "loc": loc, "vg": vg, "evg": evg, "ivg": ivg, "n": n})

        # ---- Symbol extraction -> framework-free IR ---- #
        symbols = None
        if language == "python":
            try:
                symbols = extract_python_symbols(self.repo_id, rel_path, content_str)
            except Exception as e:
                print(f"ast extraction failed for {rel_path}; falling back to tree-sitter: {e}")
        if symbols is None:
            symbols = extract_file_symbols(self.repo_id, rel_path, language, tree, content_bytes)

        # Keep only the fields the resolvers need (plus identity) for later.
        self.file_symbols.append({
            "file_id": symbols["file_id"],
            "rel_path": symbols["rel_path"],
            "language": symbols["language"],
            "module_parts": symbols["module_parts"],
            "package_parts": symbols["package_parts"],
            "is_init": symbols["is_init"],
            "classes": symbols["classes"],
            "functions": symbols["functions"],
            "imports": symbols["imports"],
            "calls": symbols["calls"],
        })

        # ---- Create Class / Method nodes + CONTAINS from the IR ---- #
        chunks_for_qdrant = []
        for sym in symbols["symbols_detail"]:
            if sym["kind"] == "class":
                cls_id = f"{file_id}_{sym['name']}"
                self.local_nodes[cls_id] = {"id": cls_id, "type": "Class", "name": sym["name"]}
                self.local_edges.append({"source": file_id, "target": cls_id, "type": "CONTAINS"})
                self._neo4j_query("""
                MATCH (f:File {id: $file_id})
                MERGE (c:Class {id: $cls_id, name: $name})
                MERGE (f)-[:CONTAINS]->(c)
                """, {"file_id": file_id, "cls_id": cls_id, "name": sym["name"]})
                chunks_for_qdrant.append({
                    "text": sym["text"],
                    "metadata": {"language": language, "symbol": sym["name"], "type": "class",
                                 "line_start": sym["line_start"], "line_end": sym["line_end"]}
                })
            elif sym["kind"] == "method":
                m_id = f"{file_id}_{sym['parent'] or 'global'}_{sym['name']}"
                self.local_nodes[m_id] = {"id": m_id, "type": "Method", "name": sym["name"]}
                if sym["parent"]:
                    p_id = f"{file_id}_{sym['parent']}"
                    self.local_edges.append({"source": p_id, "target": m_id, "type": "CONTAINS"})
                    self._neo4j_query("""
                    MATCH (c:Class {id: $parent_id})
                    MERGE (m:Method {id: $m_id, name: $name})
                    MERGE (c)-[:CONTAINS]->(m)
                    """, {"parent_id": p_id, "m_id": m_id, "name": sym["name"]})
                else:
                    self.local_edges.append({"source": file_id, "target": m_id, "type": "CONTAINS"})
                    self._neo4j_query("""
                    MATCH (f:File {id: $file_id})
                    MERGE (m:Method {id: $m_id, name: $name})
                    MERGE (f)-[:CONTAINS]->(m)
                    """, {"file_id": file_id, "m_id": m_id, "name": sym["name"]})
                chunks_for_qdrant.append({
                    "text": sym["text"],
                    "metadata": {"language": language, "symbol": sym["name"], "type": "method",
                                 "line_start": sym["line_start"], "line_end": sym["line_end"]}
                })

        # ---- Import nodes (kept for RAG structural context / dependencies) ---- #
        for imp in dict.fromkeys(symbols["import_raw"]):  # dedupe, preserve order
            self.local_edges.append({"source": file_id, "target": None, "target_name": imp, "type": "IMPORTS"})
            self._neo4j_query("""
            MATCH (f:File {id: $file_id})
            MERGE (i:Import {name: $imp})
            MERGE (f)-[:IMPORTS]->(i)
            """, {"file_id": file_id, "imp": imp})

        # ---- Store chunks in Qdrant (fallback to whole file if nothing parsed) ---- #
        if not chunks_for_qdrant:
            chunks_for_qdrant = [{
                "text": content_str[:4000],
                "metadata": {"language": language, "symbol": "global", "type": "file", "line_start": 0, "line_end": loc}
            }]

        for chunk in chunks_for_qdrant:
            try:
                emb = semantic_indexer.generate_embedding(chunk["text"])
                vector_db.store_chunk(self.repo_id, rel_path, chunk["text"], chunk["metadata"], emb)
            except Exception as e:
                print(f"Failed to index chunk in Qdrant: {e}")
