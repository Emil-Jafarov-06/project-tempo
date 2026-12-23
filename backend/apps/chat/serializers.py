from rest_framework import serializers

from apps.chat.models import ChatMessage, Conversation, PlanProposal


class ConversationSerializer(serializers.ModelSerializer):
    message_count = serializers.SerializerMethodField()
    last_message_preview = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = (
            "id",
            "title",
            "message_count",
            "last_message_preview",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "message_count",
            "last_message_preview",
            "created_at",
            "updated_at",
        )

    def validate_title(self, value: str) -> str:
        cleaned = value.strip()
        return cleaned or "New conversation"

    def get_message_count(self, obj: Conversation) -> int:
        return obj.messages.count()

    def get_last_message_preview(self, obj: Conversation) -> str:
        last = obj.messages.order_by("-created_at").first()
        if not last:
            return ""
        return last.text[:80]


class PlanProposalSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlanProposal
        fields = (
            "id",
            "operations",
            "final_operations",
            "status",
            "decision",
            "model_version",
            "request_id",
            "created_at",
            "resolved_at",
        )
        read_only_fields = fields


class ResolvePlanSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["approve", "decline"])
    operations = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        allow_empty=True,
    )


class ResolvePlanResponseSerializer(serializers.Serializer):
    proposal = PlanProposalSerializer()
    applied_count = serializers.IntegerField()


class ChatMessageSerializer(serializers.ModelSerializer):
    plan_proposal = PlanProposalSerializer(read_only=True)
    conversation_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = ChatMessage
        fields = (
            "id",
            "conversation_id",
            "role",
            "text",
            "intents",
            "detected_events",
            "plan_proposal",
            "plan_error",
            "model_version",
            "created_at",
        )
        read_only_fields = fields


class SendMessageSerializer(serializers.Serializer):
    message = serializers.CharField(min_length=1, max_length=4000)
    week_start = serializers.DateField(required=False, allow_null=True)
    conversation_id = serializers.UUIDField(required=False, allow_null=True)

    def validate_message(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Message cannot be empty.")
        return cleaned


class SendMessageResponseSerializer(serializers.Serializer):
    conversation = ConversationSerializer()
    user_message = ChatMessageSerializer()
    assistant_message = ChatMessageSerializer()


class MemoriesResponseSerializer(serializers.Serializer):
    available = serializers.BooleanField()
    memories = serializers.ListField(child=serializers.DictField())
    detail = serializers.CharField(allow_null=True)


class LogOutcomeSerializer(serializers.Serializer):
    task_id = serializers.UUIDField(required=False, allow_null=True)
    task_ref = serializers.CharField(max_length=200)
    category = serializers.CharField(max_length=80, required=False, default="General")
    outcome = serializers.ChoiceField(choices=["done", "missed", "partial", "rescheduled"])
    date = serializers.DateField(required=False, allow_null=True)
    scheduled_start = serializers.DateTimeField(required=False, allow_null=True)
    estimated_minutes = serializers.IntegerField(
        min_value=1, max_value=1440, required=False, allow_null=True
    )
    actual_minutes = serializers.IntegerField(
        min_value=1, max_value=1440, required=False, allow_null=True
    )
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, allow_null=True)

    def validate_task_ref(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Task name is required.")
        return cleaned
