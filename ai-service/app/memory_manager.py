"""Memory Manager: turns facts from the Router into clean, deduplicated memories.

For each fact (one "memory.ingest" job):
  1. embed the fact and look for similar live memories of the same user in Qdrant
  2. nothing similar   -> ADD a new memory (no LLM needed)
  3. something similar -> ask the LLM: add (different topic after all), update, merge,
     delete (old one contradicted) or none (already known)
Writes go to PostgreSQL first (source of truth), then Qdrant.

Lifecycle (design doc 7.3): a new memory starts as "candidate" unless its importance is high.
A candidate becomes "active" (used by the Planner) once it has been seen PROMOTE_AT times.
Derived facts (from the backend's Analyzer, source "derived") are backed by weeks of data, so they start
active and promote a matching candidate at once.
"""

import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import BaseModel

from app import memories
from app.llm import OllamaClient
from app.memories import LIVE, Memory
from app.vectors import QdrantStore

log = logging.getLogger("ai.memory")

PROMPT_VERSION = "memory-resolve-v1"
SYSTEM_PROMPT = (Path(__file__).parent / "prompts" / "memory_resolve.md").read_text(encoding="utf-8")
# Cosine similarity above which two memories may be "about the same thing" (then the LLM decides).
# Measured with bge-m3: unrelated sentences ~0.50, paraphrases 0.69-0.83, so 0.80 missed many paraphrases.
SIMILARITY = 0.70
MAX_SIMILAR = 3
TYPE_LABEL = re.compile(r"\s*\((?:constraint|preference|habit|goal)\)")
PROMOTE_AT = 2  # evidence needed before a candidate memory is used by the Planner


class MemoryStoreError(Exception):
    """PostgreSQL rejected or couldn't take a memory write. The job should be retried."""


class Decision(BaseModel):
    """The LLM's answer when a new fact resembles existing memories."""

    action: Literal["add", "none", "update", "merge", "delete"]
    memory: str  # label of the existing memory concerned: "M1", "M2", ...
    text: str | None = None  # new sentence for update / merge


class MemoryManager:
    def __init__(self, llm: OllamaClient, vectors: QdrantStore) -> None:
        self.llm = llm
        self.vectors = vectors

    async def ingest(self, fact: dict, job_id: int) -> str:
        """Process one fact. Returns what was done ("add", "update", ...) for logs and metrics.

        Raises (so the worker retries the job): LLMError, VectorStoreError, MemoryStoreError.
        """
        user_id = UUID(fact["user_id"])
        [vector] = await self.llm.embed([fact["text"]])
        hits = await self.vectors.search(vector, user_id, LIVE, limit=MAX_SIMILAR, min_score=SIMILARITY)
        similar = await self._load_in_order([memory_id for memory_id, _ in hits])
        if not similar:
            await self._add(fact, user_id, vector, job_id)
            return "add"

        decision = await self._decide(fact["text"], similar)
        target = similar.get(decision.memory) or next(iter(similar.values()))  # unknown label: closest one
        if decision.action == "add":
            await self._add(fact, user_id, vector, job_id)
        elif decision.action == "delete":
            await self._archive(target)
            await self._add(fact, user_id, vector, job_id)
        elif decision.action in ("update", "merge"):
            await self._rewrite(target, _clean(decision.text or fact["text"]), fact)
        else:
            await self._confirm(target, fact)
        return decision.action

    async def _load_in_order(self, ids: list[UUID]) -> dict[str, Memory]:
        """Fetch the similar memories from PostgreSQL, keyed by label M1, M2... in similarity order."""
        if not ids:
            return {}
        rows = await memories.get_many(ids)
        if rows is None:
            raise MemoryStoreError("could not read similar memories")
        by_id = {m.id: m for m in rows}
        found = [by_id[i] for i in ids if i in by_id]  # a vector without a row is ignored
        return {f"M{n}": memory for n, memory in enumerate(found, 1)}

    async def _decide(self, new_text: str, similar: dict[str, Memory]) -> Decision:
        existing = "\n".join(f"{label}: {m.text} ({m.type})" for label, m in similar.items())
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"NEW fact: {new_text}\n\nEXISTING memories:\n{existing}"},
        ]
        return await self.llm.chat_json("memory", messages, Decision, temperature=0.0)

    async def _add(self, fact: dict, user_id: UUID, vector: list[float], job_id: int) -> None:
        memory = Memory(
            # Derived from the job, so a retried job inserts the same row instead of a duplicate.
            id=uuid5(NAMESPACE_URL, f"tempo/memory-job/{job_id}"),
            user_id=user_id,
            text=fact["text"],
            type=fact["type"],
            importance=fact["importance"],
            status="active" if _confirmed(fact) else "candidate",
            source=fact.get("source", "user"),
            expires_at=_parse_expiry(fact.get("expires_at")),
        )
        if not await memories.insert(memory):
            raise MemoryStoreError("could not insert memory")
        await self.vectors.upsert(memory.id, vector, user_id, memory.status)

    async def _rewrite(self, target: Memory, text: str, fact: dict) -> None:
        """update / merge: new wording for an existing memory, counted as more evidence."""
        status = _promoted_status(target, fact)
        changes = {"text": text, "evidence_count": target.evidence_count + 1, "status": status}
        if not await memories.update(target.id, **changes):
            raise MemoryStoreError("could not update memory")
        [vector] = await self.llm.embed([text])  # the wording changed, so the vector must too
        await self.vectors.upsert(target.id, vector, target.user_id, status)

    async def _confirm(self, target: Memory, fact: dict) -> None:
        """none: already known. Seeing it again is evidence, which can promote a candidate to active."""
        status = _promoted_status(target, fact)
        if not await memories.update(target.id, evidence_count=target.evidence_count + 1, status=status):
            raise MemoryStoreError("could not update memory")
        if status != target.status:
            await self.vectors.set_status(target.id, status)

    async def _archive(self, target: Memory) -> None:
        """delete: the old memory is contradicted. Archived, not removed, so history stays possible."""
        if not await memories.update(target.id, status="archived"):
            raise MemoryStoreError("could not archive memory")
        await self.vectors.set_status(target.id, "archived")


def _confirmed(fact: dict) -> bool:
    """Strong enough to use without waiting for more evidence."""
    return fact["importance"] == "high" or fact.get("source") == "derived"


def _promoted_status(target: Memory, fact: dict) -> str:
    if target.status == "active" or _confirmed(fact):
        return "active"
    return "active" if target.evidence_count + 1 >= PROMOTE_AT else "candidate"


def _clean(text: str) -> str:
    """The model sometimes copies the "(habit)" shown after each existing memory into the new sentence."""
    return TYPE_LABEL.sub("", text).strip()


def _parse_expiry(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None
