"""The three memory endpoints, with memory_access replaced by fakes."""

from datetime import datetime, timezone
from uuid import UUID

from app import main, memory_access
from app.memories import Memory
from app.memory_access import MemoryUnavailable

USER = "6f1c2d3e-4b5a-4c7d-8e9f-0a1b2c3d4e5f"
MEMORY_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
STAMP = datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc)
MEMORY = Memory(
    UUID(MEMORY_ID),
    UUID(USER),
    "Likes mornings",
    "preference",
    "medium",
    "active",
    evidence_count=2,
    created_at=STAMP,
    updated_at=STAMP,
)


def test_list_memories(client, auth, monkeypatch):
    async def fake(user_id, include_inactive=False):
        return [MEMORY]

    monkeypatch.setattr(memory_access, "list_memories", fake)
    r = client.get(f"/v1/users/{USER}/memories", headers=auth)
    assert r.status_code == 200
    [item] = r.json()
    assert item["text"] == "Likes mornings" and item["status"] == "active" and item["evidence_count"] == 2
    assert "user_id" not in item  # the caller already knows whose memories these are


def test_endpoints_need_the_token(client):
    assert client.get(f"/v1/users/{USER}/memories").status_code == 401
    assert client.delete(f"/v1/users/{USER}").status_code == 401


def test_delete_memory_found_and_not_found(client, auth, monkeypatch):
    monkeypatch.setattr(main.app.state, "vectors", None, raising=False)

    async def found(user_id, memory_id, vectors):
        return str(memory_id) == MEMORY_ID

    monkeypatch.setattr(memory_access, "forget_memory", found)
    assert client.delete(f"/v1/users/{USER}/memories/{MEMORY_ID}", headers=auth).status_code == 204
    other = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
    assert client.delete(f"/v1/users/{USER}/memories/{other}", headers=auth).status_code == 404


def test_delete_user_and_outage(client, auth, monkeypatch):
    monkeypatch.setattr(main.app.state, "vectors", None, raising=False)

    async def ok(user_id, vectors):
        return None

    async def down(user_id, vectors):
        raise MemoryUnavailable("db down")

    monkeypatch.setattr(memory_access, "forget_user", ok)
    assert client.delete(f"/v1/users/{USER}", headers=auth).status_code == 204
    monkeypatch.setattr(memory_access, "forget_user", down)
    assert client.delete(f"/v1/users/{USER}", headers=auth).status_code == 503


def test_bad_ids_are_rejected(client, auth):
    assert client.get("/v1/users/not-a-uuid/memories", headers=auth).status_code == 422


# ------------------------------------------------------------------ POST /v1/memories/derived

DERIVED = {"user_id": USER, "facts": [{"text": "Completes most tasks before noon", "type": "habit"}]}


def test_derived_facts_are_queued_as_derived(client, auth, monkeypatch):
    queued = []

    async def fake_enqueue(user_id, facts, source="user"):
        queued.append((str(user_id), [f.text for f in facts], source))
        return len(facts)

    monkeypatch.setattr(main.settings, "mode", "live")
    monkeypatch.setattr(main.jobs, "enqueue_facts", fake_enqueue)
    r = client.post("/v1/memories/derived", json=DERIVED, headers=auth)
    assert r.status_code == 202 and r.json() == {"queued": 1}
    assert queued == [(USER, ["Completes most tasks before noon"], "derived")]


def test_derived_facts_database_down(client, auth, monkeypatch):
    async def nothing_saved(user_id, facts, source="user"):
        return 0

    monkeypatch.setattr(main.settings, "mode", "live")
    monkeypatch.setattr(main.jobs, "enqueue_facts", nothing_saved)
    assert client.post("/v1/memories/derived", json=DERIVED, headers=auth).status_code == 503


def test_derived_facts_validation_and_token(client, auth):
    assert client.post("/v1/memories/derived", json=DERIVED).status_code == 401
    assert (
        client.post("/v1/memories/derived", json={"user_id": USER, "facts": []}, headers=auth).status_code
        == 422
    )
    bad = {"user_id": USER, "facts": [{"text": "x", "type": "mood"}]}
    assert client.post("/v1/memories/derived", json=bad, headers=auth).status_code == 422


def test_derived_facts_in_mock_mode_are_accepted_but_not_stored(client, auth):
    assert client.post("/v1/memories/derived", json=DERIVED, headers=auth).json() == {"queued": 1}
