# LLM service unavailable

Alert: the model endpoint failed 3 checks, or a configured model is missing (the alert text says which).
Chat and planning fail with "AI temporarily unavailable" (503); user messages are kept.

1. `curl -s localhost:11434/api/tags | jq '.models[].name'`: `qwen3:8b` and `bge-m3` must be listed.
   Missing model: `docker compose exec ollama ollama pull <model>`.
2. `ollama ps` shows what is loaded. `nvidia-smi` shows whether GPU memory is full or another process holds it.
3. `docker compose restart ollama` (or `systemctl restart ollama` if it runs on the host).
4. The first requests after a restart are slow while the model loads, so an "AI responses unusually slow" WARNING
   right after recovery is expected.
