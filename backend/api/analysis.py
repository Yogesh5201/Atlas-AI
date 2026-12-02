from fastapi import APIRouter, HTTPException
from backend.core.database import neo4j_service
from backend.core.local_graph import local_graph_store
from backend.core.historical import HistoricalAnalyzer
from backend.core.security import SecurityAnalyzer
import os
import numpy as np

router = APIRouter(prefix="/api/repositories", tags=["analysis"])


@router.get("/{repo_id}/architecture")
async def get_architecture(repo_id: str):
    """Return nodes and edges for architecture visualization."""
    if neo4j_service.is_available():
        try:
            nodes_query = "MATCH (n) WHERE n.id STARTS WITH $repo_id RETURN n.id AS id, labels(n)[0] AS type, n"
            edges_query = """
            MATCH (n)-[r]->(m)
            WHERE n.id STARTS WITH $repo_id AND m.id STARTS WITH $repo_id
            RETURN n.id AS source, m.id AS target, type(r) AS type
            """
            nodes = neo4j_service.run_query(nodes_query, {"repo_id": repo_id})
            edges = neo4j_service.run_query(edges_query, {"repo_id": repo_id})

            if nodes:
                formatted_nodes = []
                for record in nodes:
                    props = dict(record.get("n", {}))
                    node_id = record.get("id")
                    node_type = record.get("type", "Unknown")

                    props["id"] = node_id
                    props["type"] = node_type

                    if "name" in props:
                        props["label"] = props["name"]
                    elif "path" in props:
                        props["label"] = props["path"].split("/")[-1] or props["path"]
                    else:
                        props["label"] = node_id.split("_")[-1]

                    formatted_nodes.append(props)

                return {"nodes": formatted_nodes, "edges": edges}
        except Exception as e:
            print(f"Neo4j architecture query failed, using local fallback: {e}")

    if local_graph_store.exists(repo_id):
        return local_graph_store.get_architecture(repo_id)

    return {"nodes": [], "edges": []}


@router.get("/{repo_id}/risk")
async def get_risk(repo_id: str):
    """Calculate risk scores and per-file SHAP explanations using XGBoost model."""
    from backend.core.defect_predictor import defect_predictor

    results = []
    if neo4j_service.is_available():
        query = """
        MATCH (f:File) WHERE f.id STARTS WITH $repo_id
        RETURN f.path as file, f.loc as lines_of_code, f.cyclomatic_complexity as cyclomatic_complexity, 
               f.essential_complexity as essential_complexity, f.design_complexity as design_complexity, 
               f.halstead_length as halstead_length
        """
        try:
            results = neo4j_service.run_query(query, {"repo_id": repo_id})
        except Exception as e:
            print(f"Error querying Neo4j for risk: {e}")
            results = []

    if not results and local_graph_store.exists(repo_id):
        results = local_graph_store.get_file_metrics(repo_id)

    risks = []
    for r in results:
        loc_val = r.get("lines_of_code")
        vg_val = r.get("cyclomatic_complexity")
        evg_val = r.get("essential_complexity")
        ivg_val = r.get("design_complexity")
        n_val = r.get("halstead_length")

        node_metrics = {
            "lines_of_code": loc_val if loc_val is not None else 50,
            "cyclomatic_complexity": vg_val if vg_val is not None else 1,
            "essential_complexity": evg_val if evg_val is not None else 1,
            "design_complexity": ivg_val if ivg_val is not None else 1,
            "halstead_length": n_val if n_val is not None else 100,
        }

        prediction = defect_predictor.predict_risk(node_metrics)
        if "error" in prediction:
            prediction = {
                "risk_score": 0,
                "risk_level": "LOW",
                "top_factors": [],
                "shap_breakdown": [],
                "model_used": "None",
            }

        risks.append({
            "file": r.get("file", "Unknown"),
            "risk_score": prediction.get("risk_score", 0),
            "risk_level": prediction.get("risk_level", "LOW"),
            "complexity": node_metrics["cyclomatic_complexity"],
            "metrics": node_metrics,
            "top_factors": prediction.get("top_factors", []),
            "shap_breakdown": prediction.get("shap_breakdown", []),
            "model_used": prediction.get("model_used", "XGBoost"),
        })

    # Sort by risk score descending
    risks.sort(key=lambda x: x["risk_score"], reverse=True)

    return {
        "repository_id": repo_id,
        "high_risk_files": risks[:15],
        "total_files_scored": len(risks),
        "overall_risk_score": int(np.mean([x["risk_score"] for x in risks])) if risks else 0,
        "model_used": risks[0].get("model_used", "XGBoost") if risks else "N/A",
    }


@router.get("/{repo_id}/impact")
async def get_impact(repo_id: str, node_id: str):
    """Calculate blast radius based on transitive dependencies."""
    if neo4j_service.is_available():
        try:
            query = """
            MATCH (start {id: $node_id})
            OPTIONAL MATCH (start)<-[:DEPENDS_ON*1..3]-(dep_file:File)
            OPTIONAL MATCH (start)<-[:CALLS*1..3]-(dep_method:Method)
            WITH collect(distinct dep_file.path) + collect(distinct dep_method.name) AS raw_affected
            WITH [x IN raw_affected WHERE x IS NOT NULL] AS affected_files
            RETURN size(affected_files) AS affected_count, affected_files
            """
            impact = neo4j_service.run_query(query, {"node_id": node_id})
            if impact and impact[0].get("affected_count", 0) > 0:
                return impact[0]
        except Exception as e:
            print(f"Neo4j impact query failed, falling back to local graph: {e}")

    if local_graph_store.exists(repo_id):
        return local_graph_store.get_impact(repo_id, node_id)

    return {"affected_count": 0, "affected_files": []}


@router.get("/{repo_id}/evolution")
async def get_evolution(repo_id: str):
    """Analyze architecture/complexity evolution over time."""
    repo_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../data/cloned_repos", repo_id))
    evolution_data = HistoricalAnalyzer.analyze_evolution(repo_path)
    return evolution_data


@router.get("/{repo_id}/dependencies")
async def get_dependencies(repo_id: str):
    """Return dependency hotspots and coupling."""
    if neo4j_service.is_available():
        query = """
        MATCH (f1:File)-[:DEPENDS_ON|IMPORTS]->(d)
        WHERE f1.id STARTS WITH $repo_id
        RETURN f1.path as source, coalesce(d.path, d.name) as target, count(*) as weight
        """
        try:
            deps = neo4j_service.run_query(query, {"repo_id": repo_id})
            if deps:
                return deps
        except Exception:
            pass

    if local_graph_store.exists(repo_id):
        return local_graph_store.get_dependencies(repo_id)

    return []


@router.get("/{repo_id}/metrics")
async def get_metrics(repo_id: str):
    """Return project level metrics."""
    if neo4j_service.is_available():
        query = """
        MATCH (f:File) WHERE f.id STARTS WITH $repo_id
        RETURN sum(f.loc) as total_loc, avg(f.cyclomatic_complexity) as avg_complexity
        """
        try:
            res = neo4j_service.run_query(query, {"repo_id": repo_id})
            if res and res[0].get("total_loc") is not None:
                return {
                    "total_loc": res[0].get("total_loc", 0),
                    "avg_complexity": res[0].get("avg_complexity", 0),
                }
        except Exception:
            pass

    if local_graph_store.exists(repo_id):
        return local_graph_store.get_metrics(repo_id)

    return {"total_loc": 0, "avg_complexity": 0}


@router.post("/{repo_id}/search")
async def search_repository(repo_id: str, payload: dict):
    from backend.core.vector_db import vector_db
    from backend.core.semantic_indexer import semantic_indexer

    query = payload.get("query", "")
    embedding = semantic_indexer.generate_embedding(query)
    results = vector_db.search(repo_id, embedding)

    return {"results": [{"score": res.score, "payload": res.payload} for res in results]}


def _build_local_rag_fallback(question: str, retrieved: list, structural_context: list, reason: str = None) -> str:
    """Synthesize a clean, grounded answer directly from retrieved code chunks and architecture context."""
    files = list(dict.fromkeys([r["file_path"] for r in retrieved if r.get("file_path")]))
    symbols = [f"{r['file_path']} ({r['type']}:{r['symbol']})" for r in retrieved if r.get("symbol")]
    lines = []
    if reason:
        lines.append(f"[Local RAG Grounded Summary — {reason}]")
    lines.append(f"Based on semantic search across the analyzed repository for \"{question}\", the most relevant code locations are:")
    for s in symbols:
        lines.append(f"• {s}")
    if structural_context:
        lines.append("\nArchitectural dependencies:")
        for sc in structural_context:
            lines.append(f"• {sc}")
    if retrieved and retrieved[0].get("snippet"):
        lines.append(f"\nTop matching snippet ({retrieved[0].get('file_path')}):\n{retrieved[0]['snippet'][:400]}")
    if not files:
        return "I couldn't find sufficient evidence in the analyzed repository."
    return "\n".join(lines)


@router.post("/{repo_id}/ask")
async def ask_assistant(repo_id: str, payload: dict):
    from backend.core.vector_db import vector_db
    from backend.core.semantic_indexer import semantic_indexer
    import httpx

    question = payload.get("question", "")
    embedding = semantic_indexer.generate_embedding(question)
    results = vector_db.search(repo_id, embedding, limit=3)

    if not results:
        return {"answer": "I couldn't find sufficient evidence in the analyzed repository.", "evidence": [], "retrieved": []}

    context_files = list(set([res.payload.get("file_path") for res in results]))

    retrieved = []
    for res in results:
        p = res.payload or {}
        retrieved.append({
            "file_path": p.get("file_path"),
            "symbol": p.get("symbol", "global"),
            "type": p.get("type", "code"),
            "line_start": p.get("line_start"),
            "line_end": p.get("line_end"),
            "score": round(float(res.score), 4) if res.score is not None else None,
            "snippet": (p.get("text", "") or "")[:600],
        })

    context_text = "\n\n".join(
        [f"--- {res.payload.get('file_path')} ({res.payload.get('symbol', 'global')}) ---\n{res.payload.get('text', '')}" for res in results]
    )

    structural_context = []
    use_neo4j = neo4j_service.is_available()
    for file_path in context_files:
        file_id = f"{repo_id}_{file_path}"
        got_neo = False
        if use_neo4j:
            try:
                deps_query = """
                MATCH (f:File {id: $file_id})
                OPTIONAL MATCH (f)-[:IMPORTS]->(i:Import)
                OPTIONAL MATCH (f)-[:DEPENDS_ON]->(d:File)
                RETURN collect(distinct i.name)[..25] as imports, collect(distinct d.path) as depends_on
                """
                neo_res = neo4j_service.run_query(deps_query, {"file_id": file_id})
                if neo_res:
                    r = neo_res[0]
                    structural_context.append(
                        f"File {file_path}: imports {r.get('imports', [])}; depends on repo files {r.get('depends_on', [])}."
                    )
                    got_neo = True
            except Exception:
                pass
        if not got_neo and local_graph_store.exists(repo_id):
            ctx = local_graph_store.get_file_structural_context(repo_id, file_path)
            structural_context.append(
                f"File {file_path}: imports {ctx.get('imports', [])}; depends on repo files {ctx.get('depends_on', [])}."
            )

    struct_text = "\n".join(structural_context)

    llm_provider = os.environ.get(
        "LLM_PROVIDER",
        "gemini" if os.environ.get("GEMINI_API_KEY") else "openai" if os.environ.get("OPENAI_API_KEY") else "",
    )
    gemini_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("LLM_API_KEY")
    openai_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("LLM_API_KEY")

    grounding_rules = (
        "You are a senior software architect answering questions about ONE specific repository. "
        "Answer ONLY using the provided repository context (retrieved source code + architecture facts). "
        "If the context does not contain enough information to answer, reply exactly: "
        "\"The analyzed repository does not contain information about this.\" "
        "Never rely on general knowledge about technologies, frameworks, or libraries that do not appear "
        "in the context. If asked whether the repo uses a technology that is absent from the context, say it "
        "is not present in the analyzed repository. Do not invent files, classes, functions, or dependencies."
    )

    if llm_provider.lower() == "gemini" and gemini_key and not gemini_key.startswith("your_"):
        try:
            with httpx.Client() as client:
                prompt = f"System: {grounding_rules}\n\nArchitecture Context:\n{struct_text}\n\nSource Context:\n{context_text}\n\nUser Question: {question}"
                api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{os.environ.get('LLM_MODEL', 'gemini-2.5-flash')}:generateContent?key={gemini_key}"
                resp = client.post(
                    api_url,
                    headers={"Content-Type": "application/json"},
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                    timeout=15.0,
                )
                resp.raise_for_status()
                answer = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            answer = _build_local_rag_fallback(question, retrieved, structural_context, reason=f"Gemini API unavailable ({type(e).__name__})")

    elif llm_provider.lower() == "openai" and openai_key and not openai_key.startswith("your_"):
        try:
            with httpx.Client() as client:
                api_url = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1/chat/completions")
                model_name = os.environ.get("LLM_MODEL", "gpt-3.5-turbo")
                resp = client.post(
                    api_url,
                    headers={"Authorization": f"Bearer {openai_key}"},
                    json={
                        "model": model_name,
                        "messages": [
                            {"role": "system", "content": grounding_rules},
                            {"role": "user", "content": f"Architecture Context:\n{struct_text}\n\nSource Context:\n{context_text}\n\nQuestion: {question}"},
                        ],
                    },
                    timeout=15.0,
                )
                resp.raise_for_status()
                answer = resp.json()["choices"][0]["message"]["content"]
        except Exception as e:
            answer = _build_local_rag_fallback(question, retrieved, structural_context, reason=f"OpenAI API unavailable ({type(e).__name__})")

    else:
        answer = _build_local_rag_fallback(question, retrieved, structural_context, reason="No external LLM API key configured")

    return {"answer": answer, "evidence": context_files, "retrieved": retrieved}


@router.get("/{repo_id}/security")
async def get_security(repo_id: str):
    repo_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../data/cloned_repos", repo_id))
    findings = SecurityAnalyzer.run_static_analysis(repo_path)
    return findings
