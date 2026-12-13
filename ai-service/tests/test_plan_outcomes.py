"""make_plan reports how each plan request ended, for the Scheduling and Plan rejection alerts."""

import asyncio

import pytest

from app import metrics
from app.pipeline import make_plan
from app.schemas import MessageRequest
from tests.fakes import ScriptedLLM
from tests.test_pipeline import GOOD_PLAN, NOTHING, TOUCHES_FIXED


@pytest.fixture
def outcomes(monkeypatch):
    recorded = []

    async def fake(outcome, errors=()):
        recorded.append((outcome, list(errors)))

    monkeypatch.setattr(metrics, "record_plan_outcome", fake)
    return recorded


@pytest.fixture
def req(base_request) -> MessageRequest:
    base_request["message"] = "Move my reading to Friday"
    return MessageRequest.model_validate(base_request)


def test_first_try_is_valid(req, outcomes):
    asyncio.run(make_plan(req, ScriptedLLM(GOOD_PLAN)))
    assert outcomes == [("ok", [])]


def test_second_try_is_repaired(req, outcomes):
    asyncio.run(make_plan(req, ScriptedLLM(TOUCHES_FIXED, GOOD_PLAN)))
    assert outcomes == [("repaired", [])]


def test_still_invalid_is_rejected_with_errors(req, outcomes):
    asyncio.run(make_plan(req, ScriptedLLM(TOUCHES_FIXED, TOUCHES_FIXED)))
    assert len(outcomes) == 1 and outcomes[0][0] == "rejected" and outcomes[0][1]


def test_model_declining_to_change_anything_is_not_an_outcome(req, outcomes):
    asyncio.run(make_plan(req, ScriptedLLM(NOTHING)))
    assert outcomes == [("no_change", [])]