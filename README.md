# Atlas AI

Atlas AI gives engineering teams an MRI scan of their software. It is an AI-powered software architecture intelligence and codebase analysis platform.

## Features
- Structural code analysis via Tree-sitter
- Code Knowledge Graph via Neo4j
- Software metrics & Defect Risk prediction
- AI Assistant with RAG (Phase 2)
- Architecture Evolution (Phase 3)

## Quickstart
1. Start Neo4j and PostgreSQL: `docker-compose up -d`
2. Run backend: `cd backend && uvicorn main:app --reload`
3. Run frontend: `cd frontend && npm run dev`
