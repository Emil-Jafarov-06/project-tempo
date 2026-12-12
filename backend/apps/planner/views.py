from copy import copy
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.planner.history import revert_action_log, snapshot_event
from apps.planner.models import ActionLog, CalendarEvent, Notification, Task
from apps.planner.reminders import sync_user_reminders
from apps.planner.serializers import (
    ActionLogSerializer,
    CalendarEventSerializer,
    NotificationListResponseSerializer,
    NotificationSerializer,
    TaskSerializer,
)


def expand_events_for_week(
    events: list[CalendarEvent],
    week_start_date: date,
    tz: ZoneInfo,
) -> list[CalendarEvent]:
    """Return concrete CalendarEvent instances falling within [week_start, week_start + 7d).

    Weekly recurring events are projected onto the matching weekday of the target week
    while preserving local wall-clock time across DST boundaries.
    """
    window_start = datetime.combine(week_start_date, time.min, tzinfo=tz)
    window_end = window_start + timedelta(days=7)
    week_end_date = week_start_date + timedelta(days=6)

    result: list[CalendarEvent] = []
    for ev in events:
        if ev.recurrence != CalendarEvent.Recurrence.WEEKLY:
            if ev.end > window_start and ev.start < window_end:
                result.append(ev)
            continue

        local_start = ev.start.astimezone(tz)
        duration = ev.end - ev.start
        orig_date = local_start.date()

        if orig_date > week_end_date:
            continue

        # Days from orig_date to the occurrence in this week (same weekday as orig_date)
        delta_days = (week_start_date - orig_date).days
        if delta_days <= 0:
            occ_date = orig_date
        else:
            weeks = (delta_days + 6) // 7
            occ_date = orig_date + timedelta(days=weeks * 7)

        if occ_date < week_start_date or occ_date > week_end_date:
            continue
        if ev.recurrence_until is not None and occ_date > ev.recurrence_until:
            continue

        occ_start = datetime.combine(occ_date, local_start.timetz().replace(tzinfo=None), tzinfo=tz)
        occ_end = occ_start + duration

        projected = copy(ev)
        projected.start = occ_start
        projected.end = occ_end
        result.append(projected)

    result.sort(key=lambda item: item.start)
    return result


class TaskViewSet(viewsets.ModelViewSet):
    serializer_class = TaskSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = Task.objects.filter(user=self.request.user)
        status_param = self.request.query_params.get("status")
        category_param = self.request.query_params.get("category")
        if status_param:
            qs = qs.filter(status=status_param)
        if category_param:
            qs = qs.filter(category__iexact=category_param)
        return qs

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def perform_update(self, serializer):
        from apps.chat.models import TaskOutcomeLog

        was_done = serializer.instance.status == Task.Status.DONE
        task = serializer.save()
        if not was_done and task.status == Task.Status.DONE:
            TaskOutcomeLog.objects.create(
                user=self.request.user,
                task=task,
                task_ref=task.title,
                category=task.category,
                outcome=TaskOutcomeLog.Outcome.DONE,
                date=timezone.now().date(),
                scheduled_start=timezone.now(),
                estimated_minutes=task.est_minutes,
                source=TaskOutcomeLog.Source.MANUAL,
            )


class CalendarEventViewSet(viewsets.ModelViewSet):
    serializer_class = CalendarEventSerializer
    permission_classes = [IsAuthenticated]

    def _user_zone(self) -> ZoneInfo:
        profile = getattr(self.request.user, "profile", None)
        tz_name = profile.timezone if profile else "UTC"
        try:
            return ZoneInfo(tz_name)
        except Exception:
            return ZoneInfo("UTC")

    def get_queryset(self):
        return CalendarEvent.objects.filter(user=self.request.user)

    def list(self, request, *args, **kwargs):
        week_start_raw = request.query_params.get("week_start")
        if not week_start_raw:
            return super().list(request, *args, **kwargs)

        try:
            week_start_date = date.fromisoformat(week_start_raw)
        except ValueError:
            raise ValidationError({"week_start": "Use YYYY-MM-DD format."}) from None

        tz = self._user_zone()
        window_start = datetime.combine(week_start_date, time.min, tzinfo=tz)
        window_end = window_start + timedelta(days=7)

        candidates = list(
            self.get_queryset().filter(
                Q(
                    recurrence=CalendarEvent.Recurrence.NONE,
                    end__gt=window_start,
                    start__lt=window_end,
                )
                | Q(recurrence=CalendarEvent.Recurrence.WEEKLY, start__lt=window_end)
            )
        )
        expanded = expand_events_for_week(candidates, week_start_date, tz)
        serializer = self.get_serializer(expanded, many=True)
        return Response(serializer.data)

    def perform_create(self, serializer):
        ev = serializer.save(user=self.request.user)
        ActionLog.objects.create(
            user=self.request.user,
            action_type=ActionLog.ActionType.EVENT_CREATED,
            summary=f'Created event "{ev.title}"',
            revert_payload={"event_id": str(ev.id)},
        )

    def perform_update(self, serializer):
        before = snapshot_event(serializer.instance)
        ev = serializer.save()
        ActionLog.objects.create(
            user=self.request.user,
            action_type=ActionLog.ActionType.EVENT_UPDATED,
            summary=f'Updated event "{ev.title}"',
            revert_payload={"before": before},
        )

    def perform_destroy(self, instance: CalendarEvent):
        from apps.chat.models import PlanProposal

        before = snapshot_event(instance)
        deleted_id = str(instance.id)
        title = instance.title
        instance.delete()

        ActionLog.objects.create(
            user=self.request.user,
            action_type=ActionLog.ActionType.EVENT_DELETED,
            summary=f'Deleted event "{title}"',
            revert_payload={"before": before},
        )

        # Prune or dismiss any pending AI plan proposals targeting this deleted event
        pending = PlanProposal.objects.filter(
            user=self.request.user,
            status=PlanProposal.Status.PENDING,
        )
        for proposal in pending:
            remaining = [
                op
                for op in (proposal.operations or [])
                if str(op.get("event_id") or "") != deleted_id
            ]
            if len(remaining) == len(proposal.operations or []):
                continue
            if not remaining:
                proposal.status = PlanProposal.Status.REJECTED
                proposal.decision = PlanProposal.Decision.DECLINED
                proposal.final_operations = []
                proposal.resolved_at = timezone.now()
                proposal.save(
                    update_fields=["status", "decision", "final_operations", "resolved_at"]
                )
            else:
                proposal.operations = remaining
                proposal.save(update_fields=["operations"])


class ActionHistoryListView(APIView):
    """Recent reversible calendar and AI plan actions for the current user."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: ActionLogSerializer(many=True)})
    def get(self, request: Request) -> Response:
        logs = ActionLog.objects.filter(user=request.user)[:30]
        return Response(ActionLogSerializer(logs, many=True).data)


class ActionHistoryRevertView(APIView):
    """Atomically undo a logged calendar or AI plan action."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: ActionLogSerializer})
    def post(self, request: Request, action_id) -> Response:
        action = get_object_or_404(ActionLog, id=action_id, user=request.user)
        reverted = revert_action_log(request.user, action)
        return Response(ActionLogSerializer(reverted).data)


class NotificationListView(APIView):
    """Sync due reminders and return the user's notifications."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: NotificationListResponseSerializer})
    def get(self, request: Request) -> Response:
        sync_user_reminders(request.user)
        qs = Notification.objects.filter(user=request.user)
        unread_count = qs.filter(is_read=False).count()
        items = qs[:25]
        return Response(
            {
                "unread_count": unread_count,
                "notifications": NotificationSerializer(items, many=True).data,
            }
        )


class NotificationReadView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: NotificationSerializer})
    def post(self, request: Request, notification_id) -> Response:
        item = get_object_or_404(Notification, id=notification_id, user=request.user)
        if not item.is_read:
            item.is_read = True
            item.save(update_fields=["is_read"])
        return Response(NotificationSerializer(item).data)


class NotificationReadAllView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: NotificationListResponseSerializer})
    def post(self, request: Request) -> Response:
        Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        items = Notification.objects.filter(user=request.user)[:25]
        return Response(
            {
                "unread_count": 0,
                "notifications": NotificationSerializer(items, many=True).data,
            }
        )
