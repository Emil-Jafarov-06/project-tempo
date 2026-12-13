# monitoring (Django app)

Owner: Nuran. Design: `Tempo_Stage1_System_Design` section 9. Runbooks: `monitoring/runbooks/`.
Requires PostgreSQL and Django-Q2. Not yet run against a live Django project: expect small fixes on first start.

## How it is wired in

Already done in this repo (see `config/settings.py`, `config/urls.py`, `requirements.txt`, `docker-compose.yml`):

- `INSTALLED_APPS`: `django_q`, `apps.monitoring`. `MonitoringMiddleware` is FIRST in `MIDDLEWARE`.
- JSON logging and Sentry start in `settings.py` (`LOG_LEVEL`, `SENTRY_DSN`, `TEMPO_ENV`, `TEMPO_COMPONENT`).
- `/health/live` and `/health/ready` are for the Watchdog; `/api/health/` (Emil) is unchanged.
- `/admin/ops/` is the staff-only Ops Dashboard.
- Django-Q2 uses PostgreSQL as its queue (`Q_CLUSTER`). The `backend-worker` service runs
  `setup_monitoring_schedules` and then `qcluster`.
- Cookie flags: session cookie HttpOnly, Secure when `DEBUG` is off, SameSite=Lax.

```
python manage.py migrate
python manage.py setup_monitoring_schedules      # heartbeat, alert manager (1 min), prune, memory check (daily)
DATABASE_URL=postgresql://... pytest apps/monitoring   # the Alert Manager SQL needs PostgreSQL, not SQLite
```

Environment: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `SENTRY_DSN`, `ALERT_EMAIL`. Unset Telegram token = alerts
are only logged.

## What other code must do

- **AI client** (Emil): send `X-Request-ID` (`request_id_var.get()`) and `X-Internal-Token` on every call to the AI
  service; on 401 log `ai.auth_failed` and call `sentry_sdk.capture_message`.
- **Background jobs**: decorate with `@tracked_job("name")` (from `monitoring.jobs`); pass `request_id=` when
  enqueuing from a request.
- **Feedback and chat**: `record("plan.decision", decision="approved")` (or `"edited"`, `"declined"`) when the user
  decides on a plan, and `record("ai.intent", intent=i)` for each entry of the response `intents`. Labels hold enums
  only, never text.

## Where the data comes from

| Rule | Source |
|---|---|
| API slow, error spike, failed logins, background jobs, memory consistency | `monitoring_metric` (this app) |
| Memory operations per day (dashboard) | `ai.memory_ops` (AI service) |
| AI failures, AI slow, invalid AI output | `ai.llm_calls` (AI service) |
| Scheduling errors, plan rejection rate | `ai.plan_outcomes` (AI service) |
| Backend, database, Qdrant, Ollama, workers, disk | Watchdog (`monitoring/watchdog`), not this app |
