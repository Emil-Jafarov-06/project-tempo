from django.contrib import admin

from apps.chat.models import (
    AnalyzerReport,
    ChatMessage,
    Conversation,
    PlanProposal,
    TaskOutcomeLog,
)


@admin.register(AnalyzerReport)
class AnalyzerReportAdmin(admin.ModelAdmin):
    list_display = ("user", "period_end", "sample_size", "created_at")


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "updated_at", "created_at")
    search_fields = ("title", "user__email")


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("role", "user", "short_text", "model_version", "created_at")
    list_filter = ("role", "model_version")
    search_fields = ("text", "user__email")

    def short_text(self, obj):
        return obj.text[:60]


@admin.register(PlanProposal)
class PlanProposalAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "status",
        "decision",
        "model_version",
        "created_at",
        "resolved_at",
    )
    list_filter = ("status", "decision")


@admin.register(TaskOutcomeLog)
class TaskOutcomeLogAdmin(admin.ModelAdmin):
    list_display = ("task_ref", "user", "category", "outcome", "date", "source")
    list_filter = ("outcome", "source", "category")
