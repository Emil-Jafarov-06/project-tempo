# Tempo AI Service

Turns a user's chat message into a reply, detected events and, when asked, a
validated schedule proposal. Called only by the Tempo backend.

**Current stage: Step 1 — infrastructure.** Ollama, Qdrant and Postgres run in Docker; the LLM client and real health checks are in place. `/v1/messages` still returns
realistic, contract-valid answers chosen by keywords, so the backend can
integrate now. The real Planner, Validator and Router replace the mock in
Steps 2–3 without changing the contract.

## Run locally

First time only: if you started Ollama earlier with `docker run --name ollama ...`, remove that
container (the downloaded models are kept in the `ollama` volume):

```
docker rm -f ollama
```

**Option A: everything in Docker**

```
docker compose up -d --build
docker compose ps                 # all four should be running
```

**Option B: dependencies in Docker, the app on your machine** (best while coding, auto-reload)

```
docker compose up -d ollama qdrant postgres
python -m venv .venv
.venv\Scripts\activate           # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env            # PowerShell: Copy-Item .env.example .env
uvicorn app.main:app --reload --port 8001
```

Then open http://localhost:8001/docs, and check http://localhost:8001/health/ready: all three
checks should say `ok`.

Test the LLM client directly: `python scripts/try_llm.py`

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
├── main.py      HTTP layer and wiring: endpoints, token check, request IDs, startup/shutdown
├── schemas.py   the API contract (request/response models)
├── mock.py      Step 0 keyword-based answers (used while AI_MODE=mock)
├── llm.py       OllamaClient: the only code that calls Ollama (chat_json, embed)
├── metrics.py   LLMCall + record_llm_call: saves LLM call numbers to ai.llm_calls
├── health.py    readiness checks for Postgres, Qdrant and Ollama
├── db.py        Postgres connection pool and the `ai` schema
└── config.py    settings from env (AI_ prefix)
tests/           pytest + fixtures (Ollama is faked, no Docker needed)
scripts/         export_openapi.py, try_llm.py
docker-compose.yml   ai-service, ollama, qdrant, postgres
```

No `__init__.py` files are needed: Python 3.3+ treats plain folders as packages,
and `pyproject.toml` tells pytest where to find `app`.

## Roadmap

0. ✅ Contract + mock
1. ✅ Infra: Docker Compose with Ollama, Qdrant, Postgres; LLM client; real health checks
2. Planner + Validator
3. Router / Extractor
4. Memory: Qdrant, Memory Manager, full Context Builder
5. Derived facts, summaries, AI quality metrics
