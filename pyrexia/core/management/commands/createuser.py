import os
from getpass import getpass

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create a user. The password is read from PYREXIA_PASSWORD or prompted."

    def add_arguments(self, parser):
        parser.add_argument("name")

    def handle(self, *args, name, **options):
        users = get_user_model().objects
        if users.filter(username=name).exists():
            raise CommandError(f"{name} already exists.")
        password = os.environ.get("PYREXIA_PASSWORD") or self.prompt_password()
        users.create_user(name, password=password)
        self.stdout.write(self.style.SUCCESS(f"Created {name}."))

    def prompt_password(self):
        password = getpass("Password: ")
        if not password or password != getpass("Password (again): "):
            raise CommandError("The passwords are empty or do not match.")
        return password
