from rest_framework import serializers

from apps.planner.models import ActionLog, CalendarEvent, Notification, Task


class TaskSerializer(serializers.ModelSerializer):
    est_minutes = serializers.IntegerField(min_value=1, max_value=1440)

    class Meta:
        model = Task
        fields = (
            "id",
            "title",
            "category",
            "priority",
            "deadline",
            "est_minutes",
            "status",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_title(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Title cannot be empty.")
        return cleaned

    def validate_category(self, value: str) -> str:
        cleaned = value.strip()
        return cleaned or "General"


class CalendarEventSerializer(serializers.ModelSerializer):
    task_id = serializers.PrimaryKeyRelatedField(
        source="task",
        queryset=Task.objects.all(),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = CalendarEvent
        fields = (
            "id",
            "task_id",
            "title",
            "start",
            "end",
            "is_fixed",
            "source",
            "recurrence",
            "recurrence_until",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "source", "created_at", "updated_at")

    def validate_task_id(self, task: Task | None) -> Task | None:
        if task is not None:
            request = self.context.get("request")
            if request and task.user_id != request.user.id:
                raise serializers.ValidationError("Task does not belong to the current user.")
        return task

    def validate_title(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Title cannot be empty.")
        return cleaned

    def validate(self, attrs: dict) -> dict:
        start = attrs.get("start", getattr(self.instance, "start", None))
        end = attrs.get("end", getattr(self.instance, "end", None))
        if start and end and end <= start:
            raise serializers.ValidationError({"end": "end must be after start"})

        recurrence = attrs.get(
            "recurrence",
            getattr(self.instance, "recurrence", CalendarEvent.Recurrence.NONE),
        )
        recurrence_until = attrs.get(
            "recurrence_until",
            getattr(self.instance, "recurrence_until", None),
        )
        if recurrence == CalendarEvent.Recurrence.NONE:
            attrs["recurrence_until"] = None
        elif recurrence_until is not None and start is not None:
            if recurrence_until < start.date():
                raise serializers.ValidationError(
                    {"recurrence_until": "Repeat until date must be on or after the event date."}
                )
        return attrs


class ActionLogSerializer(serializers.ModelSerializer):
    can_revert = serializers.SerializerMethodField()

    class Meta:
        model = ActionLog
        fields = (
            "id",
            "action_type",
            "summary",
            "can_revert",
            "reverted_at",
            "created_at",
        )
        read_only_fields = fields

    def get_can_revert(self, obj: ActionLog) -> bool:
        return obj.reverted_at is None


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ("id", "kind", "title", "body", "is_read", "created_at")
        read_only_fields = fields


class NotificationListResponseSerializer(serializers.Serializer):
    unread_count = serializers.IntegerField()
    notifications = NotificationSerializer(many=True)
