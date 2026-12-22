import getpass
import sys

from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from access.catalog import SUPER_ADMIN
from access.models import Role
from accounts.models import User
from audit.service import record


class Command(BaseCommand):
    help = "Create a Super Administrator. Asks for a password, or reads one line from stdin."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--display-name", default="")

    @transaction.atomic
    def handle(self, username, display_name, **options):
        if User.objects.filter(username__iexact=username).exists():
            raise CommandError(f"The user {username} already exists.")
        user = User(username=username, display_name=display_name or username)
        password = self._read_password()
        try:
            password_validation.validate_password(password, user)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from error
        user.set_password(password)
        user.save()
        user.roles.set([Role.objects.get(code=SUPER_ADMIN)])
        record("users.create", target=user, detail={"source": "console", "roles": [SUPER_ADMIN]})
        self.stdout.write(f"Created Super Administrator {username}.")

    def _read_password(self) -> str:
        if not sys.stdin.isatty():
            return sys.stdin.readline().rstrip("\n")
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Repeat password: "):
            raise CommandError("The passwords do not match.")
        return password
