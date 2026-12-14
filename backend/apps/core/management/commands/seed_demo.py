from django.core.management.base import BaseCommand

from apps.core.demo_seed import get_or_create_demo_user, seed_demo_data


class Command(BaseCommand):
    help = "Create or reset the demo@tempo.app account with realistic presentation data."

    def handle(self, *args, **options):
        user = get_or_create_demo_user()
        counts = seed_demo_data(user, reset=True)
        self.stdout.write(
            self.style.SUCCESS(
                f"Demo account ready ({user.email}): "
                f"{counts['tasks']} tasks, {counts['events']} events, "
                f"{counts['outcomes']} outcomes."
            )
        )
