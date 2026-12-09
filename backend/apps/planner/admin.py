from django.contrib import admin

from apps.planner.models import ActionLog, CalendarEvent, Notification, Task


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "category", "priority", "status", "est_minutes", "deadline")
    list_filter = ("status", "priority", "category")
    search_fields = ("title", "user__email")


@admin.register(CalendarEvent)
class CalendarEventAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "user",
        "start",
        "end",
        "is_fixed",
        "source",
        "recurrence",
        "recurrence_until",
    )
    list_filter = ("is_fixed", "source", "recurrence")
    search_fields = ("title", "user__email")


@admin.register(ActionLog)
class ActionLogAdmin(admin.ModelAdmin):
    list_display = ("action_type", "user", "summary", "reverted_at", "created_at")
    list_filter = ("action_type",)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("kind", "user", "title", "is_read", "created_at")
    list_filter = ("kind", "is_read")
