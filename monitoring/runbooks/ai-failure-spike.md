# AI failure spike

Alert: more than 20% of LLM calls failed over 5 minutes (at least 10 calls).

1. If the Ollama alert is also firing, use [ollama-down.md](ollama-down.md).
2. See what is failing:

```sql
SELECT component, ok, json_valid, count(*)
FROM ai.llm_calls WHERE created_at > now() - interval '15 minutes' GROUP BY 1, 2, 3 ORDER BY 4 DESC;
```

3. `ok = false` with long latencies are timeouts (the AI service waits 60 s): the model is overloaded. Check
   `ollama ps`, GPU memory, concurrent requests, then restart Ollama.
4. `ok = false` with short latencies are connection errors: the Ollama container is down. `docker compose ps`.
5. `ok = true, json_valid = false` is a format problem, not an outage: a prompt or model change broke the schema.
   Roll back the prompt (`model_version` in responses shows which versions ran).
6. If the backend gets 401 from the AI service, `AI_INTERNAL_TOKEN` differs between the two after a redeploy.
   Compare hashes (`printenv AI_INTERNAL_TOKEN | sha256sum` in each container). Never print the token.
