"""Realistic student demo data seeder for presentations."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.apps import apps
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User, UserProfile

DEMO_EMAIL = "demo@tempo.app"
DEMO_PASSWORD = "demo-password-123"
DEMO_NAME = "Alex (Demo)"


def seed_demo_data(user: User, reset: bool = True) -> dict:
    """Populate `user` with realistic presentation data for whichever apps are installed."""
    tz = ZoneInfo("Asia/Baku")
    now_local = timezone.now().astimezone(tz)
    today = now_local.date()
    monday = today - timedelta(days=today.weekday())

    counts = {"tasks": 0, "events": 0, "outcomes": 0}

    with transaction.atomic():
        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile.timezone = "Asia/Baku"
        profile.language = "en"
        profile.work_hours_start = datetime.strptime("09:00", "%H:%M").time()
        profile.work_hours_end = datetime.strptime("18:00", "%H:%M").time()
        profile.break_minutes = 15
        profile.goals = [
            "Pass CSCI 3509 with A",
            "Finish Algorithms Lab 4 before Friday",
            "Gym 3x per week",
        ]
        profile.save()

        if apps.is_installed("apps.planner") and apps.is_installed("apps.chat"):
            from apps.chat.models import (
                AnalyzerReport,
                ChatMessage,
                Conversation,
                PlanProposal,
                TaskOutcomeLog,
            )
            from apps.planner.models import ActionLog, CalendarEvent, Notification, Task

            if reset:
                CalendarEvent.objects.filter(user=user).delete()
                Task.objects.filter(user=user).delete()
                Conversation.objects.filter(user=user).delete()
                ChatMessage.objects.filter(user=user).delete()
                PlanProposal.objects.filter(user=user).delete()
                TaskOutcomeLog.objects.filter(user=user).delete()
                AnalyzerReport.objects.filter(user=user).delete()
                ActionLog.objects.filter(user=user).delete()
                Notification.objects.filter(user=user).delete()

            t_algo = Task.objects.create(
                user=user,
                title="Algorithms Lab 4",
                category="Study",
                priority=Task.Priority.HIGH,
                deadline=datetime(
                    (monday + timedelta(days=4)).year,
                    (monday + timedelta(days=4)).month,
                    (monday + timedelta(days=4)).day,
                    23,
                    59,
                    tzinfo=tz,
                ),
                est_minutes=90,
                status=Task.Status.OPEN,
            )
            t_se = Task.objects.create(
                user=user,
                title="CSCI 3509 Presentation Slides",
                category="Study",
                priority=Task.Priority.HIGH,
                deadline=now_local + timedelta(hours=18),
                est_minutes=60,
                status=Task.Status.IN_PROGRESS,
            )
            Task.objects.create(
                user=user,
                title="Evening Gym Session",
                category="Health",
                priority=Task.Priority.MEDIUM,
                est_minutes=60,
                status=Task.Status.OPEN,
            )
            Task.objects.create(
                user=user,
                title="Read Chapter 5: Graph Routing",
                category="Reading",
                priority=Task.Priority.LOW,
                est_minutes=45,
                status=Task.Status.DONE,
            )

            semester_end = today + timedelta(days=60)
            for day_offset, title, start_h, end_h in [
                (0, "CSCI 3509 Software Eng.", 9, 10),
                (2, "CSCI 3509 Software Eng.", 9, 10),
                (1, "Algorithms Lecture", 11, 12),
                (3, "Algorithms Lecture", 11, 12),
            ]:
                d = monday + timedelta(days=day_offset)
                CalendarEvent.objects.create(
                    user=user,
                    title=title,
                    start=datetime(d.year, d.month, d.day, start_h, 0, tzinfo=tz),
                    end=datetime(d.year, d.month, d.day, end_h, 30, tzinfo=tz),
                    is_fixed=True,
                    recurrence=CalendarEvent.Recurrence.WEEKLY,
                    recurrence_until=semester_end,
                    source=CalendarEvent.Source.MANUAL,
                )

            tue = monday + timedelta(days=1)
            CalendarEvent.objects.create(
                user=user,
                task=t_algo,
                title="Algorithms Lab 4",
                start=datetime(tue.year, tue.month, tue.day, 14, 0, tzinfo=tz),
                end=datetime(tue.year, tue.month, tue.day, 15, 30, tzinfo=tz),
                is_fixed=False,
                source=CalendarEvent.Source.MANUAL,
            )

            soon_start = (now_local + timedelta(minutes=40)).replace(second=0, microsecond=0)
            CalendarEvent.objects.create(
                user=user,
                task=t_se,
                title="Group 1 Sync & Slide Prep",
                start=soon_start,
                end=soon_start + timedelta(minutes=45),
                is_fixed=False,
                source=CalendarEvent.Source.MANUAL,
            )

            for i in range(12):
                d = today - timedelta(days=(i % 14) + 1)
                while d.weekday() >= 5:
                    d -= timedelta(days=1)
                TaskOutcomeLog.objects.create(
                    user=user,
                    task_ref=f"Morning Study #{i + 1}",
                    category="Study",
                    outcome=TaskOutcomeLog.Outcome.DONE,
                    date=d,
                    scheduled_start=datetime(d.year, d.month, d.day, 10, 0, tzinfo=tz),
                    estimated_minutes=60,
                    actual_minutes=75,
                    source=TaskOutcomeLog.Source.MANUAL,
                )

            for i in range(6):
                d = today - timedelta(days=(i * 2) + 1)
                TaskOutcomeLog.objects.create(
                    user=user,
                    task_ref=f"Night Reading #{i + 1}",
                    category="Reading",
                    outcome=(
                        TaskOutcomeLog.Outcome.DONE if i < 2 else TaskOutcomeLog.Outcome.MISSED
                    ),
                    date=d,
                    scheduled_start=datetime(d.year, d.month, d.day, 22, 0, tzinfo=tz),
                    estimated_minutes=30,
                    actual_minutes=35 if i < 2 else None,
                    source=TaskOutcomeLog.Source.CHAT,
                )

            for i in range(4):
                d = today - timedelta(days=(i * 3) + 2)
                TaskOutcomeLog.objects.create(
                    user=user,
                    task_ref=f"Gym Session #{i + 1}",
                    category="Health",
                    outcome=(
                        TaskOutcomeLog.Outcome.DONE if i < 3 else TaskOutcomeLog.Outcome.RESCHEDULED
                    ),
                    date=d,
                    scheduled_start=datetime(d.year, d.month, d.day, 17, 0, tzinfo=tz),
                    estimated_minutes=60,
                    actual_minutes=60 if i < 3 else None,
                    source=TaskOutcomeLog.Source.CHAT,
                )

            conv = Conversation.objects.create(user=user, title="Weekly Study Plan")
            ChatMessage.objects.create(
                user=user,
                conversation=conv,
                role=ChatMessage.Role.USER,
                text="When am I most productive?",
            )
            ChatMessage.objects.create(
                user=user,
                conversation=conv,
                role=ChatMessage.Role.ASSISTANT,
                intents=["question"],
                text=(
                    "Based on your last 22 logged tasks, your peak focus window is weekday "
                    "mornings (09:00–12:00) with 100% completion, while late-night reading "
                    "sessions are often missed."
                ),
                model_version="demo-seed",
            )

            ActionLog.objects.create(
                user=user,
                action_type=ActionLog.ActionType.EVENT_CREATED,
                summary='Created event "Algorithms Lab 4"',
                revert_payload={},
                reverted_at=timezone.now(),
            )

            counts = {
                "tasks": Task.objects.filter(user=user).count(),
                "events": CalendarEvent.objects.filter(user=user).count(),
                "outcomes": TaskOutcomeLog.objects.filter(user=user).count(),
            }

    return counts


def get_or_create_demo_user() -> User:
    user, created = User.objects.get_or_create(
        email=DEMO_EMAIL,
        defaults={"name": DEMO_NAME},
    )
    if created:
        user.set_password(DEMO_PASSWORD)
        user.save()
    return user
