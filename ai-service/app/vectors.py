"""Memory vectors in Qdrant, through its HTTP API.

One collection for all users; every point has the same id as its row in
ai.memories and a small payload (user_id, status) used only for filtering.
Qdrant holds nothing that isn't also in PostgreSQL, so it can always be
rebuilt. All failures are raised as VectorStoreError, so callers don't
depend on httpx.
"""

import logging
from uuid import UUID

import httpx

log = logging.getLogger("ai.vectors")


class VectorStoreError(Exception):
    """Qdrant was unreachable or rejected a request."""


class QdrantStore:
    def __init__(
        self,
        base_url: str,
        collection: str = "memories",
        dimensions: int = 1024,
        transport: httpx.AsyncBaseTransport | None = None,  # tests pass a fake Qdrant here
    ) -> None:
        self.collection = collection
        self.dimensions = dimensions
        self._http = httpx.AsyncClient(base_url=base_url, timeout=10, transport=transport)

    async def close(self) -> None:
        await self._http.aclose()

    async def ensure_collection(self) -> None:
        """Create the collection and its filter indexes if missing (safe to call on every startup)."""
        response = await self._request("GET", f"/collections/{self.collection}", allow_404=True)
        if response.status_code == 404:
            await self._request(
                "PUT",
                f"/collections/{self.collection}",
                json={"vectors": {"size": self.dimensions, "distance": "Cosine"}},
            )
            for field in ("user_id", "status"):
                await self._request(
                    "PUT",
                    f"/collections/{self.collection}/index",
                    json={"field_name": field, "field_schema": "keyword"},
                )
            log.info("created qdrant collection %s", self.collection)

    async def upsert(self, memory_id: UUID, vector: list[float], user_id: UUID, status: str) -> None:
        """Add or replace one memory's vector."""
        point = {
            "id": str(memory_id),
            "vector": vector,
            "payload": {"user_id": str(user_id), "status": status},
        }
        await self._request(
            "PUT", f"/collections/{self.collection}/points?wait=true", json={"points": [point]}
        )

    async def set_status(self, memory_id: UUID, status: str) -> None:
        """Keep the payload's status in step with ai.memories (e.g. a memory becomes archived)."""
        await self._request(
            "POST",
            f"/collections/{self.collection}/points/payload?wait=true",
            json={"payload": {"status": status}, "points": [str(memory_id)]},
        )

    async def search(
        self,
        vector: list[float],
        user_id: UUID,
        statuses: tuple[str, ...],
        limit: int = 5,
        min_score: float | None = None,
    ) -> list[tuple[UUID, float]]:
        """Most similar memories of ONE user with one of `statuses`: [(memory_id, similarity 0..1), ...]."""
        body = {
            "vector": vector,
            "limit": limit,
            "with_payload": False,
            "filter": {
                "must": [
                    {"key": "user_id", "match": {"value": str(user_id)}},
                    {"key": "status", "match": {"any": list(statuses)}},
                ]
            },
        }
        if min_score is not None:
            body["score_threshold"] = min_score
        response = await self._request("POST", f"/collections/{self.collection}/points/search", json=body)
        return [(UUID(hit["id"]), hit["score"]) for hit in response.json()["result"]]

    async def delete(self, memory_ids: list[UUID]) -> None:
        body = {"points": [str(i) for i in memory_ids]}
        await self._request("POST", f"/collections/{self.collection}/points/delete?wait=true", json=body)

    async def delete_user(self, user_id: UUID) -> None:
        body = {"filter": {"must": [{"key": "user_id", "match": {"value": str(user_id)}}]}}
        await self._request("POST", f"/collections/{self.collection}/points/delete?wait=true", json=body)

    async def count(self) -> int:
        response = await self._request(
            "POST", f"/collections/{self.collection}/points/count", json={"exact": True}
        )
        return response.json()["result"]["count"]

    async def _request(self, method: str, path: str, json: dict | None = None, allow_404: bool = False):
        try:
            response = await self._http.request(method, path, json=json)
            if not (allow_404 and response.status_code == 404):
                response.raise_for_status()
            return response
        except httpx.HTTPError as exc:
            raise VectorStoreError(
                f"qdrant {method} {path.split('?')[0]} failed ({type(exc).__name__})"
            ) from exc
