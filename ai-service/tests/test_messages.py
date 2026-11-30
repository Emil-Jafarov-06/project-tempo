import pytest

from app.schemas import MessageResponse

URL = "/v1/messages"
READING_EVENT_ID = "22222222-2222-4222-8222-222222222222"
READING_TASK_ID = "33333333-3333-4333-8333-333333333333"
LECTURE_EVENT_ID = "11111111-1111-4111-8111-111111111111"


def post(client, auth, body, **headers):
    return client.post(URL, json=body, headers={**auth, **headers})


# ----------------------------------------------------------------- auth & validation


def test_missing_token_is_rejected(client, base_request):
    r = client.post(URL, json=base_request)
    assert r.status_code == 401


def test_wrong_token_is_rejected(client, base_request):
    r = client.post(URL, json=base_request, headers={"X-Internal-Token": "nope"})
    assert r.status_code == 401


def test_unknown_field_is_rejected(client, auth, base_request):
    base_request["surprise"] = 1
    assert post(client, auth, base_request).status_code == 422


def test_naive_datetime_is_rejected(client, auth, base_request):
    base_request["now"] = "2026-11-25T14:00:00"
    assert post(client, auth, base_request).status_code == 422


def test_bad_timezone_is_rejected(client, auth, base_request):
    base_request["profile"]["timezone"] = "Mars/Olympus"
    assert post(client, auth, base_request).status_code == 422


def test_event_ending_before_start_is_rejected(client, auth, base_request):
    ev = base_request["calendar"]["events"][0]
    ev["end"], ev["start"] = ev["start"], ev["end"]
    assert post(client, auth, base_request).status_code == 422


def test_analyzer_summary_may_be_null(client, auth, base_request):
    base_request["analyzer_summary"] = None
    assert post(client, auth, base_request).status_code == 200


# ----------------------------------------------------------------- mock behaviour


def test_schedule_request_returns_valid_plan(client, auth, base_request):
    r = post(client, auth, base_request, **{"X-Request-ID": "req-1"})
    assert r.status_code == 200
    data = MessageResponse.model_validate(r.json())
    assert data.request_id == "req-1"
    assert "schedule_change" in data.intents
    assert data.plan is not None and data.plan_error is None
    op = data.plan.operations[0]
    # never touches the fixed lecture
    assert str(getattr(op, "event_id", "")) != LECTURE_EVENT_ID
    assert op.reason


def test_move_uses_linked_event(client, auth, base_request):
    base_request["message"] = "I couldn't finish my reading yesterday, move it to tomorrow"
    data = post(client, auth, base_request).json()
    assert set(data["intents"]) == {"reflection", "schedule_change"}
    assert data["events"][0]["task_id"] == READING_TASK_ID
    assert data["events"][0]["outcome"] == "missed"
    assert data["events"][0]["date"] == "2026-11-24"
    op = data["plan"]["operations"][0]
    assert op["op"] == "move" and op["event_id"] == READING_EVENT_ID


def test_create_when_no_movable_events(client, auth, base_request):
    base_request["calendar"]["events"] = [base_request["calendar"]["events"][0]]  # only the fixed lecture
    base_request["message"] = "Please schedule the gym"
    op = post(client, auth, base_request).json()["plan"]["operations"][0]
    assert op["op"] == "create"
    assert op["title"] == "Gym"


def test_plan_error_when_nothing_to_schedule(client, auth, base_request):
    base_request["calendar"]["events"] = []
    base_request["tasks"] = []
    data = post(client, auth, base_request).json()
    assert data["plan"] is None
    assert data["plan_error"]


def test_why_question_uses_last_plan(client, auth, base_request):
    base_request["message"] = "Why did you put reading at 7 am?"
    base_request["last_plan"] = {
        "plan_id": "55555555-5555-4555-8555-555555555555",
        "operations": [
            {
                "op": "move",
                "event_id": READING_EVENT_ID,
                "start": "2026-11-27T07:00:00+04:00",
                "end": "2026-11-27T08:30:00+04:00",
                "reason": "Mornings are your most productive time.",
            }
        ],
    }
    data = post(client, auth, base_request).json()
    assert data["intents"] == ["question"]
    assert data["plan"] is None
    assert "most productive" in data["reply"]


def test_chitchat(client, auth, base_request):
    base_request["message"] = "Thanks!"
    data = post(client, auth, base_request).json()
    assert data["intents"] == ["chitchat"]
    assert data["events"] == [] and data["plan"] is None


@pytest.mark.parametrize("message", ["put the gym on Friday", "shift reading"])
def test_schedule_words_match(client, auth, base_request, message):
    base_request["message"] = message
    assert post(client, auth, base_request).json()["intents"] == ["schedule_change"]


@pytest.mark.parametrize("message", ["Update my address", "I love the planet"])
def test_keywords_match_whole_words_only(client, auth, base_request, message):
    base_request["message"] = message
    assert post(client, auth, base_request).json()["intents"] == ["chitchat"]


def test_model_version_is_set(client, auth, base_request):
    assert post(client, auth, base_request).json()["model_version"] == "mock-v0"
