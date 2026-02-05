from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from social.signals import _seed_user


class Command(BaseCommand):
    help = "Seed demo data for a user or all users."

    def add_arguments(self, parser):
        parser.add_argument("--username", type=str, help="Username to seed.")
        parser.add_argument("--all", action="store_true", help="Seed all users.")

    def handle(self, *args, **options):
        username = options.get("username")
        seed_all = options.get("all")
        User = get_user_model()

        if not username and not seed_all:
            raise CommandError("Provide --username or --all.")

        if username:
            user = User.objects.filter(username=username).first()
            if not user:
                raise CommandError(f"User '{username}' not found.")
            _seed_user(user)
            self.stdout.write(self.style.SUCCESS(f"Seeded demo data for {username}."))
            return

        if seed_all:
            count = 0
            for user in User.objects.all():
                _seed_user(user)
                count += 1
            self.stdout.write(self.style.SUCCESS(f"Seeded demo data for {count} users."))
