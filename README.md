# Project Tempo

An AI scheduling assistant that plans your week, learns your habits and explains every change.
You chat with Tempo ("plan my open tasks", "move the gym to Saturday morning", "I finished physics but I'm
tired"); it proposes a plan, and **nothing in your calendar changes until you approve it**.

CSCI 3509 Intro to Software Engineering, Group 1: Ali Taghizade, Emil Jafarov, Nuran Bayramov.
Instructor: Kamila Ismayilova.

## Contents

1. [Features](#features)
2. [Architecture](#architecture)
3. [Running it](#running-it)
4. [Configuration](#configuration)
5. [Tests](#tests)
6. [Monitoring and alerting](#monitoring-and-alerting)
7. [Proposal vs delivered](#proposal-vs-delivered)
8. [Repository layout](#repository-layout)
9. [Known limitations](#known-limitations)

## Features

- **Chat planning** in English, Azerbaijani and Russian: plan tasks, add, move, resize or cancel events, split
  long tasks into blocks before their deadlines, weekly events ("football every Tuesday at 18:00").
- **Plan Review**: every AI change comes with a reason; approve, edit or decline it. Applied plans can be undone.
- **Hard rules in code**: no overlaps, fixed commitments are never touched, deadlines are respected, breaks are
  kept. The language model proposes, code places the exact minutes and validates.
- **Learns the user**: reflections ("I skipped the gym, too tired") are logged as outcomes; lasting facts
  ("I can't study right after the gym") become memories used in later plans; the Analyzer finds best and worst
  times and how long each kind of task really takes.
- **Tasks and calendar**: tasks with priority, deadline and estimate; a week calendar with fixed and flexible
  events, editable by hand.
- **Insights**: completion rate, streaks, best and worst time slots, weekly history.
- **Reminders** for upcoming blocks, deadlines and missed tasks.
- **Settings**: work hours, break length, goals, language and theme.
- **Monitoring**: health watchdog, alert rules, Telegram alerts, Sentry, an ops dashboard.

## Architecture

```
frontend (Next.js) ──> backend (Django + DRF) ──POST /v1/messages──> ai-service (FastAPI)
   :3000                  :8000                                          :8001
                            │                                              ├─> Ollama: qwen3.5:9b (chat), bge-m3 (embeddings)
                            │                                              ├─> Qdrant: memory vectors
                            └──────────── PostgreSQL 16 (:5433) ───────────┘   (backend: public schema, AI: ai schema)

backend-worker (Django-Q2: alerts, reminders, heartbeats)   ai-worker (memory jobs)   watchdog (health -> Telegram)
```

- The **backend** owns users, tasks, calendar, chat history, plans and outcome logs. With each chat message it
  sends the AI service everything it needs (the next 7 days of calendar, tasks, profile, history summary).
- The **AI service** owns only what it learns (memories, its job queue and metrics). Per message:
  Router (1 LLM call: intents, events, facts) → for a schedule change: recall memories → Planner (1 LLM call:
  what and roughly when) → SlotFinder (exact times in code) → Validator → at most one repair round.
- Services talk over HTTP with a shared token (`X-Internal-Token`) and a request id (`X-Request-ID`).
  Message text is never logged.

More detail: `ai-service/README.md`, `backend/README.md`, `frontend/README.md`, `monitoring/README.md`.

## Running it

You need **Docker Desktop**. The real AI also needs an **NVIDIA GPU with 8 GB** (tested on an RTX 4060) and
about 10 GB of disk for the models.

### Mock mode (no GPU)

The AI service answers with simple rule-based plans. Good for trying the UI.

```bash
docker compose up -d --build
```

### Live mode (real AI)

1. Copy `.env.example` to `.env` (next to `docker-compose.yml`) and add:
   ```
   AI_MODE=live
   AI_INTERNAL_TOKEN=<any long random string>
   ```
2. Start everything, including Ollama, Qdrant and the AI worker:
   ```bash
   docker compose --profile live up -d --build
   ```
3. First time only, download the models:
   ```bash
   docker compose exec ollama ollama pull qwen3.5:9b
   docker compose exec ollama ollama pull bge-m3
   ```
4. Check: http://localhost:8001/health/ready should say `"mode":"live"` and `ok` for postgres, qdrant and
   ollama. The first chat message loads the model into the GPU and can take about a minute; later ones take
   5-20 seconds.

### Open it

| What | URL |
|---|---|
| Web app | http://localhost:3000 |
| Backend API docs (Swagger) | http://localhost:8000/api/docs/ |
| AI service API docs | http://localhost:8001/docs |
| Ops dashboard (needs a superuser) | http://localhost:8000/admin/ops/ |

Register a new account, or click **Launch Presentation Demo** on the login page: it signs into a demo student
account filled with tasks, events and history (reset on each launch; also `docker compose exec backend python
manage.py seed_demo`). For the ops dashboard: `docker compose exec backend python manage.py createsuperuser`.

Things to try in the chat:

- `Plan my open tasks for the next few days`
- `Move my essay to Saturday afternoon` / `Make the team meeting 30 minutes shorter` / `Cancel the dentist`
- `I play football every Tuesday at 18:00`
- `I can't study right after the gym` (remembered: see the memories on the Chat page)
- `Bu gün fizikanı bitirdim, amma çox yoruldum` (logged as done, the task is closed)
- `Why is the gym on Monday evening?`

## Configuration

Set these in the root `.env`; all are optional for local use.

| Variable | Default | Meaning |
|---|---|---|
| `AI_MODE` | `mock` | `live` uses Ollama (needs `--profile live`) |
| `AI_INTERNAL_TOKEN` | `change-me` | Shared secret between backend and AI service. Change it outside your laptop |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | empty | Alerts to Telegram. Empty = alerts are only printed in the logs |
| `SENTRY_DSN`, `AI_SENTRY_DSN` | empty | Error reporting for backend / AI service (user text is scrubbed). Empty = off |
| `TEMPO_ENV` | `dev` | Environment name in Sentry |
| `DJANGO_SECRET_KEY`, `DJANGO_DEBUG` | dev values | Set real values for any shared deployment |

AI settings (model names, timeouts, context size) are in `ai-service/app/config.py` and can be overridden with
`AI_*` variables; see `ai-service/README.md`.

## Tests

| Part | Command (from that folder) | Notes |
|---|---|---|
| AI service | `pip install -r requirements-dev.txt`, then `pytest` and `ruff check .` | No Docker needed: Ollama is faked. Runs in CI |
| Backend | `pip install -r requirements-dev.txt`, then `pytest` and `ruff check .` | Uses SQLite when `DATABASE_URL` is not set |
| Backend monitoring | `pytest apps/monitoring/tests` | The alert-rule tests need PostgreSQL (`DATABASE_URL`) |
| Watchdog | `cd monitoring/watchdog && pytest` | Standard library only |
| Frontend | `npm install`, then `npm run lint` and `npm run typecheck` | |

## Monitoring and alerting

All 12 alerts from the proposal are implemented:

- the **Health Watchdog** (`monitoring/watchdog/`, its own container) checks every service every 30 s;
- the **Alert Manager** (`backend/apps/monitoring/`, runs every minute in `backend-worker`) checks response
  times, error spikes, failed logins, AI failure rate and latency, invalid schedules and failing jobs;
- alerts go to **Telegram** (3 failures in a row → ALERT, `[RESOLVED]` on recovery), errors to **Sentry**;
- each alert has a runbook in `monitoring/runbooks/`.

Telegram and Sentry only send once their variables are set (see [Configuration](#configuration)).

## Proposal vs delivered

| ID | Requirement (short) | Delivered |
|---|---|---|
| FR-01 | Sign up, sign in, profile | Register, JWT login, profile and account settings, demo login |
| FR-02 | Tasks with priority, deadline, duration | Tasks on the Calendar page (create, edit, delete) |
| FR-03 | Weekly schedule from tasks and commitments | "Plan my week" in chat; plans the next 7 days |
| FR-04 | Respect deadlines and commitments | Code places times; Validator rejects overlaps, past-deadline and fixed-event changes |
| FR-05 | Manual move, reschedule, remove | Calendar editing; history with undo |
| FR-06 | Adjust schedules to own needs | Chat: move, resize, cancel, keep a day light, weekly events |
| FR-07 | Collect done / missed / time spent | Outcome logs from chat reflections and the outcome API |
| FR-08 (AI) | Analyze activity over time | Analyzer: completion rates, duration factors, best and worst slots |
| FR-09 (AI) | Habits and preferences | Insights page; memories on the Chat page (viewable and deletable) |
| FR-10 (AI) | Customized weekly schedules | Planner uses priorities, deadlines, history and memories |
| FR-11 (AI) | Adapt to completed / missed tasks | Outcomes feed the Analyzer summary sent with every request; done tasks are closed |
| FR-12 | Productivity data, streaks | Insights page |
| FR-13 | Reminders | Notifications for upcoming blocks, deadlines and missed tasks |
| FR-14 | Work hours, breaks, goals | Settings page |
| FR-15 | Past schedules and behaviour | Calendar history, action history, weekly insights |
| FR-16 (AI) | Explain recommendations | A reason on every operation; "why" questions in chat |
| FR-17 | Store data securely | Per-user data, JWT, internal service token, no message text in logs, Sentry scrubbing |
| FR-18 | Approve, decline or change AI decisions | Plan Review: approve, edit or decline |

**Differences from the proposal**

- **Model:** the proposal named Qwen3 8B. We switched to **qwen3.5:9b** after comparing both on the same
  prompts: it was clearly better at respecting memories, fixed events and task splits, and still fits an 8 GB
  GPU. Qwen3 8B can still be used by setting `AI_CHAT_MODEL` for the AI service.
- **Breaks (feature 9):** the break length between blocks is a user setting, not yet learned from habits.
  The Analyzer does learn best and worst times and real task durations.
- **Team roles:** the proposal listed Ali as System Design & AI and Emil as Frontend & Backend. In the project
  Emil built the AI service, Ali the frontend and the backend apps, and Nuran security and monitoring.
- **Architecture:** the AI runs as its own FastAPI service with its own schema, so the model, prompts and
  memory can change without touching the backend.

## Repository layout

```
frontend/      Next.js + TypeScript web app (calendar, chat, plan review, tasks, insights, settings)
backend/       Django + DRF: accounts, planner (tasks, calendar, reminders, history), chat (AI bridge,
               plans, Analyzer), monitoring (middleware, alert rules, ops dashboard), core (health, demo)
ai-service/    FastAPI: router, planner, scheduler, validator, memory manager, worker; prompts/, tests/,
               evals/, scripts/
monitoring/    watchdog/ (health checks -> Telegram) and runbooks/
docker-compose.yml   the whole stack; --profile live adds Ollama, Qdrant and the AI worker
```

## Known limitations

- The 9B model is not always consistent: the same message can pass in one run and need the repair round, or
  fail, in another. Code guards cover the common mistakes (wrong days in text, over-long or duplicate blocks,
  false refusals), but not all.
- Preference statements are sometimes treated as requests and planned.
- "Keep tomorrow light" may move more blocks than needed.
- Planning covers the next 7 days; a request about "next week" is planned inside that window.
- The live AI needs a local NVIDIA GPU; there is no cloud deployment.
