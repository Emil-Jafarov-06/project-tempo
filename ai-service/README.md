# Tempo AI Service

Turns a user's chat message into a reply, detected events and, when asked, a
validated schedule proposal. Called only by the Tempo backend.

**Current stage: Step 0 — contract + mock.** `/v1/messages` returns
realistic, contract-valid answers chosen by keywords, so the backend can
integrate now. The real Planner, Validator and Router replace the mock in
Steps 2–3 without changing the contract.

## Run locally

```bash
cd ai-service
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env               # macOS/Linux: cp .env.example .env
uvicorn app.main:app --reload --port 8001
```

Open http://localhost:8001/docs for the interactive API docs.

## Run with Docker

```bash
docker build -t tempo-ai ./ai-service
docker run -p 8001:8001 -e AI_INTERNAL_TOKEN=change-me tempo-ai
```

## Try it

```bash
curl -X POST http://localhost:8001/v1/messages \
  -H "Content-Type: application/json" \
  -H "X-Internal-Token: change-me" \
  -H "X-Request-ID: demo-1" \
  --data @tests/fixtures/base_request.json
```

Mock keywords:

| Message contains | Intents | Result |
|---|---|---|
| plan, schedule, move, put, add, shift, postpone | `schedule_change` | moves the first movable event by one day, or creates a block for an open task |
| missed, couldn't, didn't, skipped / finished, completed | `reflection` | one event (`missed` / `done`), matched to a task by title |
| why | `question` | explains using `last_plan` reasons |
| anything else | `chitchat` | short reply |

## Tests and lint

```bash
pytest
ruff check . && ruff format --check .
```

## Contract

- Schemas: `app/schemas.py` — the single source of truth.
- Spec for the backend: open http://localhost:8001/docs, or run `python scripts/export_openapi.py`
  to write `docs/ai-service-openapi.json` (local only, not in git). Tell the backend team about any change.
- Headers: `X-Internal-Token` (required on `/v1/*`), `X-Request-ID` (optional, echoed back).
- Errors: 401 bad token · 422 request does not match the contract · 503 AI dependencies unavailable.

## Layout

```
app/
├── main.py      FastAPI app: endpoints, token check, request IDs and logging
├── schemas.py   the API contract (request/response models)
├── mock.py      Step 0 keyword-based answers
└── config.py    settings from env (AI_ prefix)
tests/           pytest + fixtures
scripts/         export_openapi.py
```

No `__init__.py` files are needed: Python 3.3+ treats plain folders as packages,
and `pyproject.toml` tells pytest where to find `app`.

## Roadmap

0. ✅ Contract + mock
1. Skeleton & infra: Docker Compose with Ollama, Qdrant, Postgres; LLM client; real health checks
2. Planner + Validator
3. Router / Extractor
4. Memory: Qdrant, Memory Manager, full Context Builder
5. Derived facts, summaries, AI quality metrics
