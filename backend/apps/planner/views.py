from copy import copy
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Q
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.planner.models import CalendarEvent, Task
from apps.planner.serializers import CalendarEventSerializer, TaskSerializer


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
        serializer.save(user=self.request.user)

    def perform_destroy(self, instance: CalendarEvent):
        from apps.chat.models import PlanProposal

        deleted_id = str(instance.id)
        instance.delete()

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
