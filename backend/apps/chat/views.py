import uuid
from datetime import date

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.chat.ai_client import (
    AIServiceError,
    build_message_request,
    delete_user_memory,
    fetch_user_memories,
    send_to_ai,
)
from apps.chat.analyzer import compute_user_insights
from apps.chat.models import ChatMessage, Conversation, PlanProposal, TaskOutcomeLog
from apps.chat.plan_applier import apply_plan_operations
from apps.chat.serializers import (
    ChatMessageSerializer,
    ConversationSerializer,
    LogOutcomeSerializer,
    MemoriesResponseSerializer,
    PlanProposalSerializer,
    ResolvePlanResponseSerializer,
    ResolvePlanSerializer,
    SendMessageResponseSerializer,
    SendMessageSerializer,
)
from apps.planner.models import Task


class ConversationViewSet(viewsets.ModelViewSet):
    serializer_class = ConversationSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return Conversation.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class ChatMessagesView(APIView):
    permission_classes = [IsAuthenticated]

    def _resolve_conversation(
        self, request: Request, conversation_id=None, create_if_missing=False
    ):
        if conversation_id:
            return get_object_or_404(Conversation, id=conversation_id, user=request.user)
        if create_if_missing:
            return Conversation.objects.create(user=request.user, title="New conversation")
        return Conversation.objects.filter(user=request.user).order_by("-updated_at").first()

    @extend_schema(responses={200: ChatMessageSerializer(many=True)})
    def get(self, request: Request) -> Response:
        conv_id = request.query_params.get("conversation_id")
        qs = ChatMessage.objects.filter(user=request.user).select_related("plan_proposal")
        if conv_id:
            conv = get_object_or_404(Conversation, id=conv_id, user=request.user)
            qs = qs.filter(conversation=conv)
        else:
            latest = Conversation.objects.filter(user=request.user).order_by("-updated_at").first()
            if latest is not None:
                qs = qs.filter(conversation=latest)
        return Response(ChatMessageSerializer(qs.order_by("created_at"), many=True).data)

    @extend_schema(
        request=SendMessageSerializer,
        responses={201: SendMessageResponseSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = SendMessageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        text = serializer.validated_data["message"]
        week_start = serializer.validated_data.get("week_start")
        conversation_id = serializer.validated_data.get("conversation_id")
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex

        conversation = self._resolve_conversation(
            request,
            conversation_id=conversation_id,
            create_if_missing=True,
        )

        ai_payload = build_message_request(
            request.user,
            text,
            week_start=week_start,
            conversation=conversation,
        )
        try:
            ai_resp = send_to_ai(ai_payload, request_id=request_id)
        except AIServiceError as exc:
            return Response({"detail": str(exc)}, status=exc.status_code)

        detected_events = ai_resp.get("events") or []
        plan_data = ai_resp.get("plan")

        with transaction.atomic():
            user_msg = ChatMessage.objects.create(
                user=request.user,
                conversation=conversation,
                role=ChatMessage.Role.USER,
                text=text,
                request_id=request_id,
            )
            assistant_msg = ChatMessage.objects.create(
                user=request.user,
                conversation=conversation,
                role=ChatMessage.Role.ASSISTANT,
                text=ai_resp.get("reply") or "",
                intents=ai_resp.get("intents") or [],
                detected_events=detected_events,
                plan_error=ai_resp.get("plan_error"),
                model_version=ai_resp.get("model_version") or "",
                request_id=ai_resp.get("request_id") or request_id,
            )

            # Auto-title new conversations from the first user message
            update_fields = ["updated_at"]
            conversation.updated_at = timezone.now()
            if conversation.title == "New conversation":
                snippet = " ".join(text.split())
                conversation.title = (snippet[:48] + "…") if len(snippet) > 48 else snippet
                update_fields.append("title")
            conversation.save(update_fields=update_fields)

            if plan_data and plan_data.get("operations"):
                PlanProposal.objects.create(
                    user=request.user,
                    chat_message=assistant_msg,
                    operations=plan_data["operations"],
                    status=PlanProposal.Status.PENDING,
                    decision=PlanProposal.Decision.PENDING,
                    model_version=ai_resp.get("model_version") or "",
                    request_id=ai_resp.get("request_id") or request_id,
                )

            user_tasks_by_id = {str(t.id): t for t in Task.objects.filter(user=request.user)}
            for ev in detected_events:
                task_id = ev.get("task_id")
                matched_task = user_tasks_by_id.get(str(task_id)) if task_id else None
                raw_date = ev.get("date")
                try:
                    ev_date = date.fromisoformat(raw_date) if raw_date else date.today()
                except ValueError:
                    ev_date = date.today()
                outcome = ev.get("outcome") or TaskOutcomeLog.Outcome.DONE
                if matched_task and outcome == TaskOutcomeLog.Outcome.DONE:
                    # "I finished physics" closes the task, so it is not planned again
                    matched_task.status = Task.Status.DONE
                    matched_task.save(update_fields=["status", "updated_at"])
                TaskOutcomeLog.objects.create(
                    user=request.user,
                    task=matched_task,
                    task_ref=ev.get("task_ref") or "task",
                    category=matched_task.category if matched_task else "General",
                    outcome=outcome,
                    date=ev_date,
                    note=ev.get("note"),
                    source=TaskOutcomeLog.Source.CHAT,
                )

        assistant_msg = ChatMessage.objects.select_related("plan_proposal").get(
            pk=assistant_msg.pk
        )
        return Response(
            {
                "conversation": ConversationSerializer(conversation).data,
                "user_message": ChatMessageSerializer(user_msg).data,
                "assistant_message": ChatMessageSerializer(assistant_msg).data,
            },
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(responses={204: None})
    def delete(self, request: Request) -> Response:
        conv_id = request.query_params.get("conversation_id")
        if conv_id:
            conv = get_object_or_404(Conversation, id=conv_id, user=request.user)
            ChatMessage.objects.filter(user=request.user, conversation=conv).delete()
        else:
            ChatMessage.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PlanProposalListView(APIView):
    """List plan proposals for the authenticated user (filterable by ?status=pending)."""

    permission_classes = [IsAuthenticated]

    def _cleanup_stale_pending(self, user) -> None:
        """Auto-dismiss pending proposals whose referenced calendar events no longer exist."""
        from apps.planner.models import CalendarEvent

        pending = list(
            PlanProposal.objects.filter(user=user, status=PlanProposal.Status.PENDING)
        )
        if not pending:
            return
        existing_ids = {
            str(eid) for eid in CalendarEvent.objects.filter(user=user).values_list("id", flat=True)
        }
        for proposal in pending:
            ops = proposal.operations or []
            remaining = [
                op
                for op in ops
                if op.get("op") == "create" or str(op.get("event_id") or "") in existing_ids
            ]
            if len(remaining) == len(ops):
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

    @extend_schema(responses={200: PlanProposalSerializer(many=True)})
    def get(self, request: Request) -> Response:
        self._cleanup_stale_pending(request.user)
        qs = PlanProposal.objects.filter(user=request.user)
        status_param = request.query_params.get("status")
        if status_param:
            qs = qs.filter(status=status_param)
        return Response(PlanProposalSerializer(qs[:25], many=True).data)


class PlanProposalResolveView(APIView):
    """Approve (all/subset/edited) or decline a pending PlanProposal atomically."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ResolvePlanSerializer,
        responses={200: ResolvePlanResponseSerializer},
    )
    def post(self, request: Request, plan_id) -> Response:
        proposal = get_object_or_404(PlanProposal, id=plan_id, user=request.user)
        if proposal.status != PlanProposal.Status.PENDING:
            return Response(
                {"detail": f"Plan has already been {proposal.decision}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = ResolvePlanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        action = serializer.validated_data["action"]
        submitted_ops = serializer.validated_data.get("operations")

        if action == "decline" or (submitted_ops is not None and len(submitted_ops) == 0):
            proposal.status = PlanProposal.Status.REJECTED
            proposal.decision = PlanProposal.Decision.DECLINED
            proposal.final_operations = []
            proposal.resolved_at = timezone.now()
            proposal.save(
                update_fields=["status", "decision", "final_operations", "resolved_at"]
            )
            return Response(
                {
                    "proposal": PlanProposalSerializer(proposal).data,
                    "applied_count": 0,
                }
            )

        ops_to_apply = submitted_ops if submitted_ops is not None else proposal.operations
        applied_ops = apply_plan_operations(request.user, ops_to_apply)

        was_edited = submitted_ops is not None and submitted_ops != proposal.operations
        proposal.status = PlanProposal.Status.ACCEPTED
        proposal.decision = (
            PlanProposal.Decision.EDITED if was_edited else PlanProposal.Decision.APPROVED
        )
        proposal.final_operations = applied_ops
        proposal.resolved_at = timezone.now()
        proposal.save(
            update_fields=["status", "decision", "final_operations", "resolved_at"]
        )

        return Response(
            {
                "proposal": PlanProposalSerializer(proposal).data,
                "applied_count": len(applied_ops),
            }
        )


class MemoriesView(APIView):
    """Read learned AI memories for the authenticated user (proxied from ai-service)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: MemoriesResponseSerializer})
    def get(self, request: Request) -> Response:
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        result = fetch_user_memories(str(request.user.id), request_id=request_id)
        return Response(result)


class MemoryDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={204: None})
    def delete(self, request: Request, memory_id: str) -> Response:
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        try:
            delete_user_memory(str(request.user.id), memory_id, request_id=request_id)
        except AIServiceError as exc:
            return Response({"detail": str(exc)}, status=exc.status_code)
        return Response(status=status.HTTP_204_NO_CONTENT)


class InsightsView(APIView):
    """Compute productivity insights, streaks, weekly history & AnalyzerSummary."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: dict})
    def get(self, request: Request) -> Response:
        return Response(compute_user_insights(request.user))


class OutcomeLogCreateView(APIView):
    """Manually log a task outcome (done/missed/partial/rescheduled + actual duration)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=LogOutcomeSerializer, responses={201: dict})
    def post(self, request: Request) -> Response:
        serializer = LogOutcomeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        v = serializer.validated_data

        matched_task = None
        if v.get("task_id"):
            matched_task = Task.objects.filter(id=v["task_id"], user=request.user).first()

        category = (
            (v.get("category") or "").strip()
            or (matched_task.category if matched_task else "General")
        )
        est = v.get("estimated_minutes") or (matched_task.est_minutes if matched_task else None)
        entry = TaskOutcomeLog.objects.create(
            user=request.user,
            task=matched_task,
            task_ref=v["task_ref"],
            category=category,
            outcome=v["outcome"],
            date=v.get("date") or timezone.now().date(),
            scheduled_start=v.get("scheduled_start"),
            estimated_minutes=est,
            actual_minutes=v.get("actual_minutes"),
            note=v.get("note") or None,
            source=TaskOutcomeLog.Source.MANUAL,
        )
        return Response(
            {
                "id": str(entry.id),
                "task_ref": entry.task_ref,
                "category": entry.category,
                "outcome": entry.outcome,
                "date": entry.date.isoformat(),
                "estimated_minutes": entry.estimated_minutes,
                "actual_minutes": entry.actual_minutes,
            },
            status=status.HTTP_201_CREATED,
        )


class OutcomeLogDeleteView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={204: None})
    def delete(self, request: Request, outcome_id) -> Response:
        entry = get_object_or_404(TaskOutcomeLog, id=outcome_id, user=request.user)
        entry.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
