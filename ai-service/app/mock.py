"""Step 0 mock: contract-valid answers picked by keywords.

Lets the backend integrate before the real AI exists. It uses real IDs from
the request, so a mock plan can be applied to the calendar like a real one.
Replaced by the Planner + Validator (Step 2) and the Router (Step 3).
"""

import re
from datetime import timedelta

from app.schemas import CreateOp, DetectedEvent, MessageRequest, MessageResponse, MoveOp, Plan, Task

SCHEDULE_WORDS = ["plan", "schedule", "move", "put", "add", "shift", "postpone"]
MISSED_WORDS = ["missed", "couldn't", "didn't", "skipped"]
DONE_WORDS = ["finished", "completed"]


def contains(text: str, words: list[str]) -> bool:
    return any(re.search(rf"\b{re.escape(word)}\b", text) for word in words)


def find_task(text: str, tasks: list[Task]) -> Task | None:
    """Return the first task whose title word appears in the message."""
    for task in tasks:
        if any(len(word) > 2 and word in text for word in task.title.lower().split()):
            return task
    return None


def make_plan(req: MessageRequest, task: Task | None) -> Plan | None:
    # Prefer moving a movable event (the task's own, if it has one) to the next day.
    movable = [e for e in req.calendar.events if not e.is_fixed]
    own = [e for e in movable if task and e.task_id == task.id]
    event = (own or movable or [None])[0]
    if event:
        return Plan(
            operations=[
                MoveOp(
                    event_id=event.id,
                    start=event.start + timedelta(days=1),
                    end=event.end + timedelta(days=1),
                    reason=f"[mock] Moved '{event.title}' to the next day.",
                )
            ]
        )

    # Otherwise create a block for an open task tomorrow at 10:00.
    task = task or next((t for t in req.tasks if t.status != "done"), None)
    if task:
        start = (req.now + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
        return Plan(
            operations=[
                CreateOp(
                    task_id=task.id,
                    title=task.title,
                    start=start,
                    end=start + timedelta(minutes=task.est_minutes),
                    reason=f"[mock] Scheduled '{task.title}' tomorrow morning.",
                )
            ]
        )

    return None


def mock_respond(req: MessageRequest, request_id: str) -> MessageResponse:
    text = req.message.lower()
    task = find_task(text, req.tasks)
    res = MessageResponse(request_id=request_id, intents=[], reply="", model_version="mock-v0")
    replies = []

    # 1. Reflection: the user tells us something happened to a task.
    if contains(text, MISSED_WORDS + DONE_WORDS):
        missed = contains(text, MISSED_WORDS)
        ref = task or (req.tasks[0] if req.tasks else None)
        day = req.now.date() - timedelta(days=1) if "yesterday" in text else req.now.date()
        res.intents.append("reflection")
        res.events.append(
            DetectedEvent(
                task_id=ref.id if ref else None,
                task_ref=ref.title if ref else "unknown task",
                outcome="missed" if missed else "done",
                date=day,
            )
        )
        replies.append("Thanks for telling me." if missed else "Nice work!")

    # 2. Question about the last plan ("why did you put...").
    if "why" in text:
        res.intents.append("question")
        if req.last_plan and req.last_plan.operations:
            replies.append("Here's why: " + req.last_plan.operations[0].reason)
        else:
            replies.append("I don't have a recent plan to explain yet.")

    # 3. Schedule change (skipped for "why" questions).
    elif contains(text, SCHEDULE_WORDS):
        res.intents.append("schedule_change")
        res.plan = make_plan(req, task)
        if res.plan:
            replies.append("Here is a proposed change. Approve or decline it in Plan Review.")
        else:
            res.plan_error = "I couldn't find anything to schedule yet. Add a task first."
            replies.append(res.plan_error)

    # 4. Anything else.
    if not res.intents:
        res.intents.append("chitchat")
        replies.append("[mock] I'm here to help with your schedule.")

    res.reply = " ".join(replies)
    return res
