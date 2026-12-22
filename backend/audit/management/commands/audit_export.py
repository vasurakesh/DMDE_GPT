import json

from django.core.management.base import BaseCommand

from audit.models import AuditLog


class Command(BaseCommand):
    help = "Write audit entries as JSON lines, for a copy on another system."

    def add_arguments(self, parser):
        parser.add_argument("--after", type=int, default=0, help="Only entries after this number.")

    def handle(self, **options):
        names = [field.name for field in AuditLog._meta.fields]
        rows = AuditLog.objects.filter(seq__gt=options["after"]).order_by("seq")
        for entry in rows.iterator(chunk_size=2000):
            row = {name: getattr(entry, name) for name in names}
            self.stdout.write(json.dumps(row, default=str, ensure_ascii=False))
