"""QdrantStore against a fake Qdrant: checks the exact HTTP requests we send."""

import asyncio
import json
from uuid import UUID

import httpx
import pytest

from app.vectors import QdrantStore, VectorStoreError

USER = UUID("6f1c2d3e-4b5a-4c7d-8e9f-0a1b2c3d4e5f")
MEMORY = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")


def store_with(handler) -> QdrantStore:
    return QdrantStore("http://qdrant.test", "memories", 4, transport=httpx.MockTransport(handler))


def run(coro):
    return asyncio.run(coro)


class Recorder:
    """Fake Qdrant that records requests and answers with prepared bodies."""

    def __init__(self, *responses):
        self.requests = []
        self.responses = list(responses)

    def __call__(self, request):
        body = json.loads(request.content) if request.content else None
        self.requests.append((request.method, request.url.path, body))
        status, payload = self.responses.pop(0) if self.responses else (200, {"result": True})
        return httpx.Response(status, json=payload)


def test_ensure_collection_creates_it_with_indexes_when_missing():
    qdrant = Recorder((404, {}))
    run(store_with(qdrant).ensure_collection())
    methods_paths = [(m, p) for m, p, _ in qdrant.requests]
    assert methods_paths == [
        ("GET", "/collections/memories"),
        ("PUT", "/collections/memories"),
        ("PUT", "/collections/memories/index"),
        ("PUT", "/collections/memories/index"),
    ]
    assert qdrant.requests[1][2] == {"vectors": {"size": 4, "distance": "Cosine"}}
    assert [r[2]["field_name"] for r in qdrant.requests[2:]] == ["user_id", "status"]


def test_ensure_collection_does_nothing_when_it_exists():
    qdrant = Recorder((200, {"result": {}}))
    run(store_with(qdrant).ensure_collection())
    assert len(qdrant.requests) == 1


def test_upsert_sends_id_vector_and_filter_payload():
    qdrant = Recorder()
    run(store_with(qdrant).upsert(MEMORY, [0.1, 0.2, 0.3, 0.4], USER, "candidate"))
    method, path, body = qdrant.requests[0]
    assert (method, path) == ("PUT", "/collections/memories/points")
    assert body["points"][0] == {
        "id": str(MEMORY),
        "vector": [0.1, 0.2, 0.3, 0.4],
        "payload": {"user_id": str(USER), "status": "candidate"},
    }


def test_search_filters_by_user_and_status_and_returns_ids_with_scores():
    qdrant = Recorder((200, {"result": [{"id": str(MEMORY), "score": 0.91}]}))
    hits = run(store_with(qdrant).search([0.1] * 4, USER, ("candidate", "active"), limit=3, min_score=0.8))
    assert hits == [(MEMORY, 0.91)]
    body = qdrant.requests[0][2]
    assert body["limit"] == 3 and body["score_threshold"] == 0.8
    assert body["filter"]["must"] == [
        {"key": "user_id", "match": {"value": str(USER)}},
        {"key": "status", "match": {"any": ["candidate", "active"]}},
    ]


def test_set_status_delete_and_delete_user():
    qdrant = Recorder()
    store = store_with(qdrant)
    run(store.set_status(MEMORY, "archived"))
    run(store.delete([MEMORY]))
    run(store.delete_user(USER))
    assert qdrant.requests[0][2] == {"payload": {"status": "archived"}, "points": [str(MEMORY)]}
    assert qdrant.requests[1][2] == {"points": [str(MEMORY)]}
    assert qdrant.requests[2][2]["filter"]["must"][0]["match"]["value"] == str(USER)


def test_count():
    assert run(store_with(Recorder((200, {"result": {"count": 7}}))).count()) == 7


def test_errors_become_vector_store_error():
    def refuse(request):
        raise httpx.ConnectError("refused")

    with pytest.raises(VectorStoreError, match="qdrant PUT /collections/memories/points failed"):
        run(store_with(refuse).upsert(MEMORY, [0.0] * 4, USER, "active"))
    with pytest.raises(VectorStoreError):
        run(store_with(Recorder((500, {}))).count())
