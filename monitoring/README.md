# Monitoring

Owner: Nuran (Security & Monitoring). Design: `Tempo_Stage1_System_Design`, section 9.

| Part | Where | What |
|---|---|---|
| Health Watchdog | `monitoring/watchdog/` | Standalone container, standard library only. Availability alerts to Telegram |
| JSON logging, Sentry scrubber | `ai-service/app/logging_setup.py`, `sentry_setup.py` | Copied unchanged into `backend/apps/monitoring/` |
| Plan and LLM metrics | `ai-service/app/metrics.py` (Ali) | Tables `ai.llm_calls`, `ai.plan_outcomes`, `ai.memory_ops`, `ai.heartbeats` |
| Django app: middleware, health views, Alert Manager, Ops Dashboard | `backend/apps/monitoring/` | See its README |
| Runbooks | `monitoring/runbooks/` | One file per ALERT |

## Health Watchdog

Every 30 s it calls `/health/live` and `/health/ready` on each service, checks free disk space, and sends alerts
straight to Telegram (3 failed checks in a row -> ALERT, 15-minute reminder, `[RESOLVED]` on recovery).

In `docker compose up` it runs as the `watchdog` service. Put the Telegram settings in a `.env` file next to
`docker-compose.yml` (copy `.env.example`); without them it only prints alerts.

```
cd monitoring/watchdog
pytest                         # no Docker or internet needed
python watchdog.py --once      # one pass against the services in your environment
```

| Variable | Default | Meaning |
|---|---|---|
| `AI_URL` | `http://ai-service:8001` | AI service base URL |
| `BACKEND_URL` | (unset) | Backend base URL (`http://backend:8000` in docker-compose) |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | (unset) | Unset = alerts are only printed (dry run) |
| `DISK_PATH`, `DISK_MIN_FREE_PCT` | `/`, `10` | Disk rule. Set the percent to 99 to trigger the alert in a demo |
| `SENTRY_DSN` | (unset) | If set (and `sentry-sdk` is installed), undeliverable alerts go to Sentry |
| `WATCHDOG_INTERVAL_S` | `30` | Pass interval |

`/health/ready` body formats understood: `{"checks": {"qdrant": "ok" | "<reason>"}}` (AI service) and
`{"checks": {"qdrant": {"ok": true}}}` (backend), plus optional `{"info": {"worker_age_s": 12}}` heartbeat ages (`worker`, `alert_manager`, `ai_worker`).
