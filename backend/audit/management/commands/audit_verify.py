from django.core.management.base import BaseCommand, CommandError

from audit import service


class Command(BaseCommand):
    help = "Recompute the audit log's hash chain and fail if any row was changed or removed."

    def handle(self, **options):
        result = service.verify()
        if result.broken_at is not None:
            raise CommandError(f"Audit chain is broken at entry {result.broken_at}.")
        self.stdout.write(f"{result.checked} entries verified. Last hash: {result.last_hash}")
