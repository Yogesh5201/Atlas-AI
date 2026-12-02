import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# Load .env file if present in project root
_env_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.env"))
if os.path.exists(_env_path):
    with open(_env_path, "r", encoding="utf-8") as _ef:
        for _line in _ef:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.split("=", 1)
                os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

app = FastAPI(
    title="Atlas AI API",
    description="Backend API for Atlas AI codebase analysis platform.",
    version="1.0.0"
)

# CORS setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Update for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from backend.api import repository, analysis, ml

class HealthResponse(BaseModel):
    status: str
    version: str

app.include_router(repository.router)
app.include_router(repository.analysis_router)
app.include_router(analysis.router)
app.include_router(ml.router)

@app.get("/api/health")
async def health_check():
    from backend.core.database import neo4j_service
    from backend.core.vector_db import vector_db
    from backend.core.defect_predictor import defect_predictor

    health = {
        "backend": "ok",
        "neo4j": "local_fallback",
        "qdrant": "error",
        "ml_model": "ok" if defect_predictor.model is not None else "error",
    }

    # Check Neo4j
    try:
        if neo4j_service.is_available():
            health["neo4j"] = "ok"
    except Exception:
        pass

    # Check Qdrant
    try:
        if vector_db.client:
            vector_db.client.get_collections()
            health["qdrant"] = "ok"
    except Exception:
        pass

    return health

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
