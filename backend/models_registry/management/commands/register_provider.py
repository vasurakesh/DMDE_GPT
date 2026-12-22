from django.core.management.base import BaseCommand
from django.db import transaction

from audit.service import record
from models_registry.models import ModelProvider


class Command(BaseCommand):
    help = "Add a model server, or change its address, from the console."

    def add_arguments(self, parser):
        parser.add_argument("name")
        parser.add_argument("url")
        parser.add_argument("--kind", choices=ModelProvider.Kind.values, default="ollama")

    @transaction.atomic
    def handle(self, name, url, kind, **options):
        provider, created = ModelProvider.objects.update_or_create(
            name=name, defaults={"kind": kind, "base_url": url.rstrip("/"), "is_enabled": True}
        )
        record("providers.register", target=provider, detail={"source": "console", "url": url})
        self.stdout.write(f"{'Added' if created else 'Updated'} the model server {name}.")
