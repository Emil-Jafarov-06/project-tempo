# Runbooks

One file per ALERT rule; find the alert text in the table below. Whoever sees an ALERT replies "ack" in the
Telegram group; WARNINGs are reviewed at the next working session.

| Alert | Runbook |
|---|---|
| Tempo backend is DOWN / Tempo AI service is DOWN | [service-down.md](service-down.md) |
| Tempo database is unavailable | [database-down.md](database-down.md) |
| Tempo vector database is unavailable | [qdrant-down.md](qdrant-down.md) |
| Tempo LLM service is unavailable | [ollama-down.md](ollama-down.md) |
| Tempo AI service failure rate is N% | [ai-failure-spike.md](ai-failure-spike.md) |
| Tempo scheduling validation failed | [scheduling-failure.md](scheduling-failure.md) |
| Background worker stalled / Alert Manager is not running | [worker-stalled.md](worker-stalled.md) |
| Tempo monitoring could not deliver Telegram alerts | [telegram-failed.md](telegram-failed.md) |

Commands used everywhere (service names are from `docker-compose.yml`; adjust if yours differ):

```bash
docker compose ps
docker compose logs --no-log-prefix --since 10m ai-service | jq -c 'select(.level=="ERROR" or .level=="WARNING")'
curl -s localhost:8001/health/ready | jq               # per-check results
docker compose logs --no-log-prefix --since 30m | grep <request_id>   # follow one request across services
```
