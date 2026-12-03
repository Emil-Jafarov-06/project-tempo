# Tempo AI Service

Turns a user's chat message into a reply, detected events and, when asked, a
validated schedule proposal. Called only by the Tempo backend.

**Current stage: Step 3 — Router.** With `AI_MODE=live`, every message goes through the
Router (one LLM call: intents, events, facts, reply). Schedule changes then go through
Context Builder → Planner (model picks what and roughly when) → Scheduler (code picks
exact times) → Validator → one repair round. Facts are queued in `ai.jobs`
for the Memory Manager (Step 4). With `AI_MODE=mock` everything is canned, no GPU needed.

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

Measure the Router the same way (target: at least 90% passing):

```
python scripts/eval_router.py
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
├── main.py       HTTP layer and wiring: endpoints, token check, request IDs, startup/shutdown
├── schemas.py    the API contract (request/response models)
├── pipeline.py   request path in live mode: route, queue facts, plan, validate, repair once
├── router.py     Router: understand a message (intents, events, facts, reply)
├── jobs.py       background job queue in ai.jobs (facts wait here for the Memory Manager)
├── context.py    request -> text for the model: Planner context and Router context
├── planner.py    Planner: the model picks what + day/part of day; converts it into a contract Plan
├── scheduler.py  SlotFinder: exact free-time placement in code (breaks, events, deadlines, now)
├── prompts/      planner.md, router.md (versions in PROMPT_VERSION of each module)
├── validator.py  hard rules in plain code: overlaps, breaks, fixed events, work hours, deadlines, past
├── mock.py       canned answers in mock mode; keyword fallback if the Router fails
├── llm.py        OllamaClient: the only code that calls Ollama (chat_json, embed)
├── metrics.py    LLMCall + record_llm_call: saves LLM call numbers to ai.llm_calls
├── health.py     readiness checks for Postgres, Qdrant and Ollama
├── db.py         Postgres connection pool and the `ai` schema (llm_calls, jobs)
└── config.py     settings from env (AI_ prefix)
tests/           pytest + fixtures (Ollama is faked or scripted, no Docker needed)
scripts/         export_openapi.py, try_llm.py, eval_planner.py, eval_router.py
evals/           planning.json, routing.json: scenarios for the eval scripts
docker-compose.yml   ai-service, ollama, qdrant, postgres
```

No `__init__.py` files are needed: Python 3.3+ treats plain folders as packages,
and `pyproject.toml` tells pytest where to find `app`.

## Roadmap

0. ✅ Contract + mock
1. ✅ Infra: Docker Compose with Ollama, Qdrant, Postgres; LLM client; real health checks
2. ✅ Planner + Validator
3. ✅ Router / Extractor
4. Memory: Qdrant, Memory Manager, full Context Builder
5. Derived facts, summaries, AI quality metrics
