"""API contract between the backend and the AI service.

This file is the agreement with the backend team: change it only after telling
them, then run `python scripts/export_openapi.py`.
IDs are UUIDs; datetimes must include a UTC offset (e.g. 2026-11-25T14:00:00+04:00).
"""

from datetime import date, time
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator


class Model(BaseModel):
    # Reject unknown fields so contract mistakes show up immediately.
    model_config = ConfigDict(extra="forbid")


# ------------------------------------------------------------------ request


class ChatTurn(Model):
    role: Literal["user", "assistant"]
    text: str


class WorkHours(Model):
    start: time
    end: time


class Profile(Model):
    timezone: str  # IANA name, e.g. "Asia/Baku"
    language: str = "en"
    work_hours: WorkHours
    break_minutes: int = Field(default=10, ge=0)
    goals: list[str] = []

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except Exception:
            raise ValueError(f"unknown timezone: {value}") from None
        return value


class CalendarEvent(Model):
    id: UUID
    task_id: UUID | None = None  # null for events without a task (classes, work)
    title: str
    start: AwareDatetime
    end: AwareDatetime
    is_fixed: bool = False  # the AI must never move, resize or delete fixed events

    @model_validator(mode="after")
    def check_times(self):
        if self.end <= self.start:
            raise ValueError("end must be after start")
        return self


class Calendar(Model):
    week_start: date
    events: list[CalendarEvent] = []


class Task(Model):
    id: UUID
    title: str
    category: str
    priority: Literal["low", "medium", "high"] = "medium"
    deadline: AwareDatetime | None = None
    est_minutes: int = Field(gt=0)
    status: Literal["open", "in_progress", "done"] = "open"


class TimeSlot(Model):
    weekday: str  # "mon-fri", "sat-sun" or "any"
    hours: str  # "09-12"
    completion_rate: float = Field(ge=0, le=1)


class OftenMissed(Model):
    category: str
    miss_rate: float = Field(ge=0, le=1)  # (missed + rescheduled) / scheduled


class AnalyzerSummary(Model):
    period_end: date
    sample_size: int
    best_slots: list[TimeSlot] = []
    worst_slots: list[TimeSlot] = []
    duration_factor: dict[str, float] = {}  # actual / estimated minutes per category
    often_missed: list[OftenMissed] = []


# ------------------------------------------------------------------ plan operations


class CreateOp(Model):
    op: Literal["create"] = "create"
    task_id: UUID | None = None
    title: str
    start: AwareDatetime
    end: AwareDatetime
    reason: str  # shown to the user in Plan Review
    recurrence: Literal["none", "weekly"] = "none"  # "weekly": repeats every week at this time


class MoveOp(Model):
    op: Literal["move"] = "move"
    event_id: UUID
    start: AwareDatetime
    end: AwareDatetime
    reason: str


class ResizeOp(Model):
    op: Literal["resize"] = "resize"
    event_id: UUID
    start: AwareDatetime
    end: AwareDatetime
    reason: str


class DeleteOp(Model):
    op: Literal["delete"] = "delete"
    event_id: UUID
    reason: str


# The "op" field decides which of the four shapes an operation has.
Operation = Annotated[CreateOp | MoveOp | ResizeOp | DeleteOp, Field(discriminator="op")]


class Plan(Model):
    operations: list[Operation]


class LastPlan(Model):
    plan_id: UUID
    operations: list[Operation] = []


class MessageRequest(Model):
    user_id: UUID
    message: str = Field(min_length=1)
    recent_turns: list[ChatTurn] = []
    now: AwareDatetime
    profile: Profile
    calendar: Calendar
    tasks: list[Task] = []
    analyzer_summary: AnalyzerSummary | None = None  # null until the user has enough history
    last_plan: LastPlan | None = None


# ------------------------------------------------------------------ response

Intent = Literal["schedule_change", "reflection", "feedback_on_plan", "question", "chitchat"]


class DetectedEvent(Model):
    task_id: UUID | None = None  # null if the words matched no known task
    task_ref: str  # the words the user used
    outcome: Literal["done", "missed", "partial", "rescheduled"]
    date: date
    note: str | None = None


class MessageResponse(Model):
    request_id: str
    intents: list[Intent]
    reply: str
    events: list[DetectedEvent] = []
    plan: Plan | None = None  # null when no schedule change was asked for
    plan_error: str | None = None  # friendly message when no valid plan could be made
    model_version: str


# ------------------------------------------------------------------ memories (GET /v1/users/{id}/memories)


class MemoryOut(Model):
    """One thing Tempo has learned about a user, as shown to the backend."""

    id: UUID
    text: str
    type: Literal["constraint", "preference", "habit", "goal"]
    importance: Literal["high", "medium", "low"]
    status: Literal["candidate", "active", "expired", "archived"]
    evidence_count: int
    source: Literal["user", "derived"]
    expires_at: AwareDatetime | None = None
    created_at: AwareDatetime
    updated_at: AwareDatetime


class DerivedFact(Model):
    """A strong, data-backed pattern from the backend's Analyzer, written as one sentence.

    Example: {"text": "Completes most tasks before noon", "type": "habit", "importance": "medium"}
    """

    text: str = Field(min_length=3, max_length=300)
    type: Literal["constraint", "preference", "habit", "goal"] = "habit"
    importance: Literal["high", "medium", "low"] = "medium"
    expires_at: AwareDatetime | None = None


class DerivedMemoriesRequest(Model):
    user_id: UUID
    facts: list[DerivedFact] = Field(min_length=1, max_length=20)


class DerivedMemoriesResponse(Model):
    queued: int  # facts accepted; the Memory Manager processes them in the background
