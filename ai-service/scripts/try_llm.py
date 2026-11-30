"""Quick end-to-end check of the LLM client against your running Ollama.

Run from the ai-service folder (with Ollama up):  python scripts/try_llm.py
"""

import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pydantic import BaseModel

from app import db, metrics
from app.config import get_settings
from app.llm import OllamaClient


class Capital(BaseModel):
    country: str
    capital: str


async def main() -> None:
    settings = get_settings()
    await db.connect(settings.database_url)  # optional: metrics are skipped if Postgres is down
    llm = OllamaClient(
        settings.ollama_url, settings.chat_model, settings.embed_model, recorder=metrics.record_llm_call
    )

    print("missing models:", await llm.missing_models() or "none")

    started = time.perf_counter()
    answer = await llm.chat_json(
        "try", [{"role": "user", "content": "What is the capital of Azerbaijan?"}], Capital
    )
    print(f"chat_json -> {answer!r} ({time.perf_counter() - started:.1f}s)")

    started = time.perf_counter()
    vectors = await llm.embed(["I focus better in the morning"])
    print(f"embed -> {len(vectors[0])} numbers ({time.perf_counter() - started:.1f}s)")

    await llm.close()
    await db.close()


asyncio.run(main())
