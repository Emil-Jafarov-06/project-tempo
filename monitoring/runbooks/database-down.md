# Database unavailable

Alert: PostgreSQL check failed 3 times. `/health/live` stays green, so this is the first alert. Error-spike and
background-job alerts follow within minutes.

1. `docker compose ps postgres` and `docker compose exec postgres pg_isready -U tempo`.
2. Check disk first (`df -h`, `docker system df`). A full disk is the most common cause. Free space (old logs,
   `docker image prune`) before restarting.
3. If connections are exhausted: `SELECT state, count(*) FROM pg_stat_activity GROUP BY state;`, then restart the
   backend, worker and AI service.
4. `docker compose restart postgres`. NEVER run `docker compose down -v`: it deletes the data volume, and PostgreSQL
   is the only source of truth.
5. Afterwards restart the worker (stale connections) and confirm the worker and Alert Manager heartbeats resume on
   the Ops Dashboard.
