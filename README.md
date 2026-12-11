# Atlas AI

**An AI-powered software architecture intelligence, defect risk prediction, and codebase RAG platform.**

Atlas AI gives engineering teams an architectural "MRI scan" of any repository—combining AST-level dependency mapping, XGBoost defect prediction with per-file SHAP explainability, semantic CodeBERT search, static security scanning, and git churn forensics in a unified dashboard.

---

## Key Capabilities

### 1. Structural Architecture & Multi-View Graph
- **Multi-language AST & symbol extraction:** Parses `.py`, `.js`, `.jsx`, `.ts`, `.tsx`, and `.java` files using Python's `ast` and Tree-sitter (`backend/core/py_ast_extractor.py`, `backend/core/symbol_extractor.py`, `backend/core/parser.py`).
- **Resolved semantic relationships:** Builds repo-scoped `CONTAINS`, `DEPENDS_ON` (file → file), `INHERITS` (class → class), and `CALLS` (method → method) edges via `backend/core/graph_resolver.py`.
- **Interactive graph visualizer:** React Flow + Dagre UI (`frontend/src/ArchitectureGraph.tsx`) with 4 views (**Architecture**, **Data Flow**, **Classes**, **Calls**), node search, neighbour dimming, and blast-radius/cycle detection (Tarjan SCC circular dependency count).
- **Zero-dependency local fallback:** Persists graphs in Neo4j when available and automatically falls back to `backend/core/local_graph.py` (`data/local_graphs/`) when running locally without Docker.

### 2. ML Defect Risk Prediction & Per-File SHAP Explainability
- **AST-derived complexity metrics:** Extracts McCabe and Halstead metrics (`loc`, `v(g)`, `ev(g)`, `iv(g)`, `n`) per source file (`backend/core/metrics.py`).
- **PROMISE JM1 pipeline:** Trained on `13,204` modules (`15.93%` defective) using an 80/20 stratified split, `StandardScaler` fit on train only, and training-only `SMOTE` (1:1 balance: `8,881 : 8,881`) (`backend/core/ml_pipeline.py`).
- **Per-file SHAP attribution:** Computes per-file feature attributions with `shap.TreeExplainer` (`backend/core/defect_predictor.py`) and visualizes positive/negative risk drivers in `frontend/src/RiskTable.tsx`.

### 3. Semantic Code Search & Grounded RAG Assistant
- **CodeBERT embeddings:** Encodes classes, methods, and files with `microsoft/codebert-base` (768-dim vectors) into Qdrant, with automatic local disk fallback (`backend/core/semantic_indexer.py`, `backend/core/vector_db.py`).
- **Hybrid graph + vector RAG:** Combines semantic chunk retrieval with structural `IMPORTS` / `DEPENDS_ON` context (`backend/api/analysis.py`) and supports Gemini, OpenAI, or an offline grounded summary fallback.

### 4. Security Scanning & Git Evolution Forensics
- **Deterministic static analysis:** Scans for AWS keys, private keys, GitHub tokens, Google/Gemini API keys, hardcoded credentials, `subprocess(..., shell=True)`, and `eval(` with line numbers (`backend/core/security.py`).
- **Commit churn timeline:** Traverses git commit history with `PyDriller` to track changed files, added/deleted lines, and churn trends (`backend/core/historical.py`, `frontend/src/EvolutionTimeline.tsx`).

---

## System Architecture

```mermaid
flowchart LR
    Repo["GitHub URL / Local Repo"] --> Clone["GitService (git_service.py)"]
    Clone --> Parse["AST & Tree-sitter Parser"]
    Parse --> Metrics["McCabe & Halstead Metrics"]
    Parse --> Graph["GraphResolver + GraphMapper"]
    Parse --> Embed["CodeBERT + Qdrant"]

    Graph --> Store["Neo4j / LocalGraphStore"]
    Metrics --> ML["StandardScaler + XGBoost + SHAP"]
    Store --> API["FastAPI REST API"]
    ML --> API
    Embed --> API
    API --> UI["React + Vite + React Flow Dashboard"]
```

---

## ML Benchmark Results (NASA PROMISE JM1)

Evaluated on an untouched stratified holdout test set (`2,641` modules: `2,220` clean, `421` defective) in `models/defect_predictor/evaluation.json`:

| Model | Accuracy | Precision | Recall | F1-Score | ROC-AUC | PR-AUC | Specificity |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Dummy (Stratified)** | 0.5081 | 0.1639 | 0.5083 | 0.2478 | 0.5082 | 0.1617 | 0.5081 |
| **Logistic Regression** | 0.7599 | 0.3328 | **0.5036** | **0.4008** | 0.7299 | **0.3479** | 0.8086 |
| **Random Forest** | 0.7467 | 0.3149 | 0.5012 | 0.3868 | **0.7333** | 0.3438 | 0.7932 |
| **XGBoost (Production)** | **0.7857** | **0.3356** | 0.3515 | 0.3434 | 0.7172 | 0.3335 | **0.8680** |

> **Why XGBoost for production?** It achieves the highest Accuracy (`78.57%`), Precision (`33.56%`), and Specificity (`86.80%`), minimizing false-positive risk alerts (`293` FPs vs. `425` for Logistic Regression and `459` for Random Forest) while supporting fast native `SHAP TreeExplainer` attributions.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS, React Flow, Dagre, D3 |
| **Backend** | Python 3.12, FastAPI, Uvicorn, Pydantic, GitPython, PyDriller |
| **AST & Parsing** | `ast` (Python stdlib), `tree-sitter` (Python, JS, TS, TSX, Java) |
| **Machine Learning** | XGBoost, scikit-learn, imbalanced-learn (SMOTE), SHAP, Pandas, Joblib |
| **AI / Embeddings** | `sentence-transformers` (`microsoft/codebert-base`), PyTorch, Gemini / OpenAI API |
| **Storage** | Neo4j (or `LocalGraphStore`), Qdrant (server or local disk), SQLite (`jobs.sqlite`) |

---

## Quickstart

### Option 1: Local Development (No Docker Required)

1. **Backend setup:**
   ```bash
   python -m venv backend/venv
   # Windows:
   backend\venv\Scripts\activate
   # Linux/macOS:
   # source backend/venv/bin/activate

   pip install -r backend/requirements.txt
   ```

2. **Optional environment configuration:**
   Copy `.env.example` to `.env` and add your `GEMINI_API_KEY` or `OPENAI_API_KEY` if you want LLM-generated RAG answers (otherwise the assistant uses its built-in grounded extractive RAG summary).

3. **Start the backend API:**
   ```bash
   uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
   ```

4. **Start the frontend UI:**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
   *(On Windows, you can also run `run_local.bat` directly.)*

5. Open **http://localhost:5173/** (UI) and **http://localhost:8000/docs** (FastAPI Swagger docs).

### Option 2: Docker Compose (With Neo4j & Qdrant)

```bash
cp .env.example .env
# Add GEMINI_API_KEY in .env if desired
docker-compose up -d --build
```
- Frontend: `http://localhost`
- Backend API: `http://localhost:8000`
- Neo4j Browser: `http://localhost:7474`
- Qdrant API: `http://localhost:6333`

---

## API Reference

| Method & Endpoint | Description |
| :--- | :--- |
| `GET /api/health` | Backend, Neo4j / local fallback, Qdrant, and ML model status |
| `POST /api/repositories/analyze` | Clone & analyze a GitHub URL or local repository path (`{"url": "..."}`) |
| `GET /api/analysis/{job_id}/status` | Poll background job progress (`pending` → `cloning` → `parsing` → `metrics` → `graph` → `completed`) |
| `GET /api/repositories/{repo_id}/overview` | File, class, method, dependency, circular dependency counts & health score |
| `GET /api/repositories/{repo_id}/architecture` | Nodes & edges (`CONTAINS`, `DEPENDS_ON`, `INHERITS`, `CALLS`) |
| `GET /api/repositories/{repo_id}/risk` | Ranked file defect risk scores, metrics, and per-file SHAP explanations |
| `GET /api/repositories/{repo_id}/impact?node_id=...` | Transitive blast-radius calculation (`1..3` hops) |
| `GET /api/repositories/{repo_id}/dependencies` | Dependency hotspots & weights |
| `GET /api/repositories/{repo_id}/metrics` | Aggregate LOC and average cyclomatic complexity |
| `GET /api/repositories/{repo_id}/security` | Static secret & dangerous pattern scan findings |
| `GET /api/repositories/{repo_id}/evolution` | Recent git commit churn & complexity trends |
| `POST /api/repositories/{repo_id}/search` | CodeBERT semantic search (`{"query": "..."}`) |
| `POST /api/repositories/{repo_id}/ask` | Grounded architecture + code RAG assistant (`{"question": "..."}`) |
| `GET /api/ml/model-info` | Active ML model metadata, feature schema, and class distributions |
| `GET /api/ml/evaluation` | Multi-model benchmark evaluation metrics |

---

## Testing & Verification

Run the backend test suite (graph resolver, Python AST extractor, ML model loading, SHAP diversity, and API checks):
```bash
pytest backend/tests/ -v
```

Run the offline graph verification harness against a cloned repository:
```bash
python backend/verify_graph.py
```

Retrain the defect prediction pipeline and regenerate `models/defect_predictor/` artifacts:
```bash
python backend/scripts/train_defect_predictor.py
```

Build the frontend for production:
```bash
cd frontend && npm run build
```

---

## Project Structure

```text
Atlas Ai/
├── backend/
│   ├── api/                 # FastAPI routers (repository, analysis, ml)
│   ├── core/                # AST extractors, graph resolver/mapper, ML & SHAP, RAG, security, git
│   ├── models/              # Pydantic request/response schemas
│   ├── scripts/             # Model training CLI (train_defect_predictor.py)
│   ├── tests/               # Pytest unit & integration tests
│   ├── main.py              # FastAPI app entrypoint
│   └── verify_graph.py      # Offline graph verification harness
├── frontend/
│   └── src/                 # React UI (ConnectScreen, ArchitectureGraph, RiskTable, MLPanel, AIAssistant, etc.)
├── data/
│   └── promise/jm1.csv      # NASA PROMISE JM1 benchmark dataset
├── models/
│   └── defect_predictor/    # Serialized XGBoost model (.joblib/.ubj), scaler, schema, metadata, evaluation
├── ARCHITECTURE.md
├── DATASET.md
├── ML_PIPELINE.md
├── docker-compose.yml
└── run_local.bat
```

---

## Team

Developed by **Yogesh Kumar**

---

## License

Licensed under the **Apache License 2.0** — Copyright 2026 Yogesh Kumar. See [LICENSE](LICENSE). Historical benchmark metrics originate from the public NASA PROMISE JM1 dataset as documented in [DATASET.md](DATASET.md).
