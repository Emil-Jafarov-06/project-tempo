from django.contrib import admin

from apps.planner.models import CalendarEvent, Task


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "category", "priority", "status", "est_minutes", "deadline")
    list_filter = ("status", "priority", "category")
    search_fields = ("title", "user__email")


@admin.register(CalendarEvent)
class CalendarEventAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "start", "end", "is_fixed", "recurrence", "recurrence_until")
    list_filter = ("is_fixed", "recurrence")
    search_fields = ("title", "user__email")
