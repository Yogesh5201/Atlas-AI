# Architecture

Atlas AI consists of four intelligence layers:
1. **Structural Intelligence**: Tree-sitter + Neo4j
2. **Predictive Intelligence**: PROMISE dataset + ML (Logistic Regression / XGBoost)
3. **Semantic Intelligence** (Phase 2): GraphCodeBERT + Qdrant + RAG
4. **Historical/Security Intelligence** (Phase 3): PyDriller + OSV

## Components
- **Frontend**: React, TypeScript, Vite, Tailwind CSS, React Flow
- **Backend**: Python, FastAPI, GitPython, Tree-sitter
- **Graph DB**: Neo4j
- **Relational DB**: PostgreSQL
