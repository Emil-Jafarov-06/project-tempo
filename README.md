# project-tempo

AI-powered weekly scheduling system (CSCI 3509, Group 1).

## Structure

- `frontend/` — Next.js + TypeScript web app (port `3000`)
- `backend/` — Django + DRF API (port `8000`)
- `ai-service/` — FastAPI AI scheduling service (port `8001`, internal-only)

## Quick Start (Docker)

Runs Postgres, `ai-service` (in `mock` mode, no GPU required), `backend`, and `frontend`:

```bash
docker compose up -d --build
```

- Web app: http://localhost:3000
- Backend Swagger docs: http://localhost:8000/api/docs/
- AI Service docs: http://localhost:8001/docs

For local non-Docker development, see `backend/README.md`, `frontend/README.md`, and `ai-service/README.md`.
