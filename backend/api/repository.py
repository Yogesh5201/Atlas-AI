from fastapi import APIRouter, BackgroundTasks, HTTPException
from backend.models.repository import RepositoryCreate
from backend.core.git_service import GitService
from backend.core.graph_mapper import GraphMapper
from backend.core.job_store import job_store
from backend.core.local_graph import local_graph_store, count_circular_dependency_nodes
import uuid

router = APIRouter(prefix="/api/repositories", tags=["repositories"])
analysis_router = APIRouter(prefix="/api/analysis", tags=["analysis"])


def analyze_repository_task(job_id: str, repo_id: str, url: str):
    try:
        job_store.update_job(job_id, status="cloning", stage="Cloning Repository", progress=10)
        _, repo_path = GitService.clone_repository(url, repo_id=repo_id)

        job_store.update_job(job_id, status="parsing", stage="Parsing Source Files", progress=20)
        try:
            mapper = GraphMapper(repo_id, repo_path, job_id=job_id)
            mapper.map_repository()
        except Exception as e:
            print(f"Graph generation failed: {e}")
            raise e

        job_store.update_job(
            job_id,
            status="completed",
            stage="Analysis Complete",
            progress=100,
            completed_at=__import__("datetime").datetime.utcnow().isoformat(),
        )
    except Exception as e:
        job_store.update_job(
            job_id,
            status="failed",
            stage="Error",
            error=str(e),
            completed_at=__import__("datetime").datetime.utcnow().isoformat(),
        )


@router.post("/analyze")
async def analyze_repository(repo: RepositoryCreate, background_tasks: BackgroundTasks):
    job_id = str(uuid.uuid4())
    clean_url = str(repo.url).strip().rstrip("/\\")
    if "/" in clean_url or "\\" in clean_url:
        repo_id = clean_url.replace("\\", "/").split("/")[-1].replace(".git", "") or str(uuid.uuid4())
    else:
        repo_id = clean_url or str(uuid.uuid4())

    job_store.create_job(job_id, repo_id)
    job_store.update_job(job_id, status="pending", stage="Pending", progress=0)

    background_tasks.add_task(analyze_repository_task, job_id, repo_id, clean_url)

    return {"job_id": job_id, "repository_id": repo_id}


@analysis_router.get("/{job_id}/status")
async def get_analysis_status(job_id: str):
    job = job_store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/{repo_id}/overview")
async def get_repository_overview(repo_id: str):
    from backend.core.database import neo4j_service

    files_count, classes_count, methods_count, deps_count, circular_deps = 0, 0, 0, 0, 0
    used_neo4j = False

    if neo4j_service.is_available():
        try:
            files_q = "MATCH (f:File) WHERE f.id STARTS WITH $repo_id RETURN count(f) as c"
            classes_q = "MATCH (c:Class) WHERE c.id STARTS WITH $repo_id RETURN count(c) as c"
            methods_q = "MATCH (m:Method) WHERE m.id STARTS WITH $repo_id RETURN count(m) as c"
            deps_q = "MATCH (a)-[r:CALLS|IMPORTS|DEPENDS_ON]->(b) WHERE a.id STARTS WITH $repo_id RETURN count(r) as c"
            edges_q = "MATCH (a:File)-[:DEPENDS_ON]->(b:File) WHERE a.id STARTS WITH $repo_id AND b.id STARTS WITH $repo_id RETURN a.id as src, b.id as dst"

            f_res = neo4j_service.run_query(files_q, {"repo_id": repo_id})
            c_res = neo4j_service.run_query(classes_q, {"repo_id": repo_id})
            m_res = neo4j_service.run_query(methods_q, {"repo_id": repo_id})
            d_res = neo4j_service.run_query(deps_q, {"repo_id": repo_id})
            e_res = neo4j_service.run_query(edges_q, {"repo_id": repo_id})

            files_count = f_res[0]["c"] if f_res else 0
            classes_count = c_res[0]["c"] if c_res else 0
            methods_count = m_res[0]["c"] if m_res else 0
            deps_count = d_res[0]["c"] if d_res else 0
            circular_deps = count_circular_dependency_nodes([(e["src"], e["dst"]) for e in e_res])
            if files_count > 0:
                used_neo4j = True
        except Exception as e:
            print(f"Failed to fetch overview metrics from Neo4j: {e}")

    if not used_neo4j and local_graph_store.exists(repo_id):
        ov = local_graph_store.get_overview(repo_id)
        files_count = ov["files"]
        classes_count = ov["classes"]
        methods_count = ov["methods"]
        deps_count = ov["dependencies"]
        circular_deps = ov["circular_dependencies"]

    # Calculate simple structural health score when files are present
    health_score = None
    if files_count > 0:
        cycle_penalty = min(40, circular_deps * 8)
        health_score = max(0, 100 - cycle_penalty)

    return {
        "repository_id": repo_id,
        "files": files_count,
        "classes": classes_count,
        "methods": methods_count,
        "dependencies": deps_count,
        "circular_dependencies": circular_deps,
        "health_score": health_score,
    }

