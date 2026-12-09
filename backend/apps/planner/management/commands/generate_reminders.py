from django.core.management.base import BaseCommand

from apps.accounts.models import User
from apps.planner.reminders import sync_user_reminders


class Command(BaseCommand):
    help = "Generate due reminders (upcoming events, deadlines, missed tasks) for active users."

    def handle(self, *args, **options):
        total = 0
        for user in User.objects.filter(is_active=True):
            total += sync_user_reminders(user)
        self.stdout.write(self.style.SUCCESS(f"Created {total} reminder notification(s)."))
