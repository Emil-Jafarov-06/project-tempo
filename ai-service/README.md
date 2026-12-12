# Tempo AI Service

Turns a user's chat message into a reply, detected events and, when asked, a
validated schedule proposal. Called only by the Tempo backend.

**Stage 1 complete (Step 5).** With `AI_MODE=live`, every message goes through the
Router (intents, events, facts, reply). Facts — and derived patterns from the backend's
Analyzer — are queued and turned into memories by the background worker (Memory Manager:
add / update / merge / archive / confirm). Schedule changes recall the user's relevant
memories, then go through Planner → Scheduler → Validator → one repair round; a failed plan
tells the user the real cause. Monitoring numbers go to `ai.*` tables that the backend's
Alert Manager reads. With `AI_MODE=mock` everything is canned, no GPU needed.

The whole stack (frontend, backend, AI) can also run from the repo root:
`docker compose --profile live up -d --build` with `AI_MODE=live` (see the root compose file).

## Models

| Use | Model | Why |
|---|---|---|
| Router, Planner, Memory Manager | `qwen3.5:9b` (6.6 GB) | Measured against `qwen3:8b` on the cases that failed in live tests: respects memories, leaves fixed events alone, splits long tasks correctly, recognises a repeated fact. About 9 s per plan instead of 5.5 s. |
| Embeddings | `bge-m3` (1.2 GB) | Memory similarity (thresholds measured with it: 0.70 / 0.55) |

Both fit together on an 8 GB GPU (RTX 4060) at the default `AI_LLM_CONTEXT_TOKENS=6144`; at 8192 part of
the chat model runs on the CPU and gets slower. First time: `ollama pull qwen3.5:9b` and `ollama pull bge-m3`
(or `docker compose exec ollama ollama pull ...`). To go back, set `AI_CHAT_MODEL=qwen3:8b`; every response's
`model_version` names the model that made it.

## Run locally

First time only: if you started Ollama earlier with `docker run --name ollama ...`, remove that
container (the downloaded models are kept in the `ollama` volume):

```
docker rm -f ollama
```

**Option A: everything in Docker**

```
docker compose up -d --build
docker compose ps                 # ai-service, ai-worker, ollama, qdrant, postgres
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
- Memory endpoints: `GET /v1/users/{id}/memories`, `DELETE /v1/users/{id}/memories/{memory_id}`,
  `DELETE /v1/users/{id}` (account deleted: removes all AI data of that user).
- `POST /v1/memories/derived` (202): the Analyzer sends strong patterns as sentences,
  `{"user_id": ..., "facts": [{"text": "Completes most tasks before noon", "type": "habit",
  "importance": "medium"}]}`. They start active and promote a matching candidate memory.

## Monitoring tables (read by the backend's Alert Manager and Ops Dashboard)

Codes and numbers only, never user text. Created on startup in the shared PostgreSQL.

| Table | One row per | Used by |
|---|---|---|
| `ai.llm_calls` | LLM call: component, latency_ms, ok, json_valid, tokens | AI failures, AI slow, invalid output, JSON-valid rate |
| `ai.plan_outcomes` | planning request: `ok` / `repaired` / `rejected` / `no_change`, reason codes | Scheduling errors, plan rejection rate, repair rate |
| `ai.memory_ops` | memory change: add / none / update / merge / delete / expire / forget, source | memory operations per day |
| `ai.heartbeats` | process (`ai-worker`), last_seen, updated every 30 s | Worker alive |
| `ai.jobs` | queued fact; failed jobs retry after 30 s, then 60 s | oldest queued job |

The worker also logs `memory_consistency mismatch` when PostgreSQL and Qdrant disagree (hourly).

## Layout

```
app/
├── main.py       HTTP layer and wiring: endpoints, token check, request IDs, startup/shutdown
├── schemas.py    the API contract (request/response models)
├── pipeline.py   request path in live mode: route, queue facts, plan, validate, repair once
├── router.py     Router: understand a message (intents, events, facts, reply)
├── jobs.py       background job queue in ai.jobs (add, claim, finish, retry)
├── worker.py     background worker process: runs queued jobs, expires memories, consistency check
├── memory_manager.py  turns facts into memories (embed, find similar, LLM decides, write)
├── memory_access.py   recall memories for planning; delete one memory or a whole user
├── memories.py   SQL for ai.memories (source of truth)
├── vectors.py    QdrantStore: memory vectors, filtered per user
├── context.py    request -> text for the model: Planner context and Router context
├── planner.py    Planner: the model picks what + day/part of day; converts it into a contract Plan
├── scheduler.py  SlotFinder: exact free-time placement in code (breaks, events, deadlines, now)
├── prompts/      planner.md, router.md, memory_resolve.md (versions in PROMPT_VERSION)
├── validator.py  hard rules in plain code: overlaps, breaks, fixed events, work hours, deadlines, past
├── mock.py       canned answers in mock mode; keyword fallback if the Router fails
├── llm.py        OllamaClient: the only code that calls Ollama (chat_json, embed)
├── metrics.py    monitoring rows: LLM calls, plan outcomes, memory operations, heartbeats
├── health.py     readiness checks for Postgres, Qdrant and Ollama
├── db.py         Postgres connection pool and the `ai` schema (tables: see "Monitoring tables")
└── config.py     settings from env (AI_ prefix)
tests/           pytest + fixtures (Ollama is faked or scripted, no Docker needed)
scripts/         export_openapi.py, try_llm.py, eval_planner.py, eval_router.py
evals/           planning.json, routing.json: scenarios for the eval scripts
docker-compose.yml   ai-service, ai-worker, ollama, qdrant, postgres
```

No `__init__.py` files are needed: Python 3.3+ treats plain folders as packages,
and `pyproject.toml` tells pytest where to find `app`.

## Roadmap

0. ✅ Contract + mock
1. ✅ Infra: Docker Compose with Ollama, Qdrant, Postgres; LLM client; real health checks
2. ✅ Planner + Validator
3. ✅ Router / Extractor
4. ✅ Memory: Qdrant, Memory Manager, worker, recall in the Planner context, memory endpoints
5. ✅ Derived facts from the Analyzer, AI quality tables for monitoring, clearer planning failures, CI

Not in Stage 1: LLM-written weekly summaries (optional in the design doc; the Analyzer's numbers are
shown as they are) and LoRA fine-tuning of the Planner (Stage 2).
