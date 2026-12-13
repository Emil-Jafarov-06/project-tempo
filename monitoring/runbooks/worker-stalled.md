# Worker stalled / Alert Manager not running

Alert: no worker heartbeat for 2 minutes, or no Alert Manager heartbeat. (For "AI worker stalled" see the end.) The Alert Manager runs in the worker, so only
Watchdog alerts reach you until the worker is back.

1. `docker compose ps backend-worker`, then the last 50 log lines. An exited container is usually out of memory or a
   database error.
2. If it is running: `docker compose exec backend-worker python manage.py qinfo` and `qmonitor` show whether tasks are consumed.
3. Django admin, Django Q, Failed tasks: a task that fails repeatedly or hangs points to the culprit job.
   The `job.run` metrics show which job failed (`SELECT labels->>'job', labels->>'ok' FROM monitoring_metric
   WHERE name='job.run' ORDER BY ts DESC LIMIT 20;`).
4. `docker compose restart backend-worker`.
5. Afterwards check the Ops Dashboard for rules that could not fire while the Alert Manager was down.
6. If only the Alert Manager heartbeat is stale, the job is crashing: look for `alert.rule_failed` log lines.

## AI worker stalled

Alert: "Tempo AI worker stalled. Chat facts are not being turned into memories." It is the `ai-worker` container
(live profile only), and it writes `ai.heartbeats` every 30 s.

1. `docker compose ps ai-worker` and `docker compose logs --tail 50 ai-worker`.
2. Queued facts are kept in `ai.jobs`, so nothing is lost: `SELECT status, count(*) FROM ai.jobs GROUP BY 1;`
3. `docker compose restart ai-worker`. Jobs left `running` are picked up again when their lease ends.
4. If it keeps stopping, check Ollama and Qdrant first (the worker needs both).
