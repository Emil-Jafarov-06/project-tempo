# Backend or AI service DOWN

Alert: `/health/live` failed 3 times in a row. Users cannot use the app (backend) or get AI replies (AI service).

1. `docker compose ps <service>`. If it exited, read the last 50 log lines. Usual causes: a missing environment
   variable, a failed migration, out of memory (`docker inspect -f '{{.State.OOMKilled}}' <container>`).
2. Running but live fails: the server is hung or all workers are busy. `docker compose restart <service>`.
3. If it started failing right after a deploy, roll back to the previous image or commit first, debug afterwards.
4. Done when `[RESOLVED]` arrives and `/health/ready` returns 200. Write the cause in the Telegram thread.
   Two failed restarts: call the owner of that service (backend: Emil, AI service: Ali).
