# Vector database unavailable

Alert: Qdrant check failed 3 times. Memory retrieval is degraded; chat should keep working without memories.

1. `docker compose ps qdrant`, then `curl -s localhost:6333/readyz`.
2. Check disk and the last log lines, then `docker compose restart qdrant`. Vectors persist in the volume.
3. After recovery run the memory consistency check (Ops Dashboard, or wait for the nightly job). If the PostgreSQL
   and Qdrant counts differ, rebuild the index from PostgreSQL, which is the source of truth (ask Ali: the rebuild is part of the
   Memory Manager in the AI service).
