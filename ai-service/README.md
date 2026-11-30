# Tempo AI Service

Turns a user's chat message into a reply, detected events and, when asked, a
validated schedule proposal. Called only by the Tempo backend.

**Current stage: Step 2 — Planner + Validator.** With `AI_MODE=live`, schedule requests go
through the real chain: Context Builder → Planner (Qwen3) → Validator → one repair round.
Intents and events still come from the keyword mock until the Router arrives in Step 3.
With `AI_MODE=mock` everything is canned, which the backend can use without a GPU.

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

Measure plan quality with the real model (Ollama must be running):

```
python scripts/eval_planner.py
```

It runs the scenarios in `evals/planning.json` and prints PASS/FAIL, the plan and the time for each.
The target is at least 80% passing.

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
├── main.py       HTTP layer and wiring: endpoints, token check, request IDs, startup/shutdown
├── schemas.py    the API contract (request/response models)
├── pipeline.py   request path in live mode: plan, validate, repair once
├── context.py    Context Builder: request -> text for the model (labels, local times, free slots)
├── planner.py    Planner: prompt the model, convert its answer into a contract Plan
├── prompts/      planner.md (system prompt; version in planner.PROMPT_VERSION)
├── validator.py  hard rules in plain code: overlaps, breaks, fixed events, work hours, deadlines, past
├── mock.py       keyword intents/events (Step 0); full canned answers in mock mode
├── llm.py        OllamaClient: the only code that calls Ollama (chat_json, embed)
├── metrics.py    LLMCall + record_llm_call: saves LLM call numbers to ai.llm_calls
├── health.py     readiness checks for Postgres, Qdrant and Ollama
├── db.py         Postgres connection pool and the `ai` schema
└── config.py    settings from env (AI_ prefix)
tests/           pytest + fixtures (Ollama is faked or scripted, no Docker needed)
scripts/         export_openapi.py, try_llm.py, eval_planner.py
evals/           planning.json: scenarios for eval_planner.py
docker-compose.yml   ai-service, ollama, qdrant, postgres
```

No `__init__.py` files are needed: Python 3.3+ treats plain folders as packages,
and `pyproject.toml` tells pytest where to find `app`.

## Roadmap

0. ✅ Contract + mock
1. ✅ Infra: Docker Compose with Ollama, Qdrant, Postgres; LLM client; real health checks
2. ✅ Planner + Validator
3. Router / Extractor
4. Memory: Qdrant, Memory Manager, full Context Builder
5. Derived facts, summaries, AI quality metrics
