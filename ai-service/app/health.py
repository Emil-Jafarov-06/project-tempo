"""Readiness checks: is every dependency of the AI service reachable?

Used by GET /health/ready, which the Health Watchdog calls every 30 seconds.
Each check returns "ok" or a short reason, and never raises.
"""

import asyncio

import httpx

from app import db
from app.llm import OllamaClient


async def check_postgres() -> str:
    return "ok" if await db.ping() else "down"


async def check_qdrant(qdrant_url: str) -> str:
    try:
        async with httpx.AsyncClient(timeout=3) as http:
            response = await http.get(f"{qdrant_url}/readyz")
        return "ok" if response.status_code == 200 else "down"
    except httpx.HTTPError:
        return "down"


async def check_ollama(llm: OllamaClient) -> str:
    try:
        missing = await llm.missing_models()
    except httpx.HTTPError:
        return "down"
    return "ok" if not missing else "missing model: " + ", ".join(missing)


async def readiness(llm: OllamaClient, qdrant_url: str) -> dict[str, str]:
    """Run all checks at the same time, so a slow dependency doesn't delay the others."""
    postgres, qdrant, ollama = await asyncio.gather(
        check_postgres(), check_qdrant(qdrant_url), check_ollama(llm)
    )
    return {"postgres": postgres, "qdrant": qdrant, "ollama": ollama}
