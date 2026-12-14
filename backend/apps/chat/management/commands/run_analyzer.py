from django.core.management.base import BaseCommand

from apps.accounts.models import User
from apps.chat.analyzer import save_analyzer_report


class Command(BaseCommand):
    help = "Compute and store AnalyzerReport snapshots for all active users."

    def handle(self, *args, **options):
        count = 0
        for user in User.objects.filter(is_active=True):
            save_analyzer_report(user)
            count += 1
        self.stdout.write(self.style.SUCCESS(f"Saved {count} analyzer report(s)."))
