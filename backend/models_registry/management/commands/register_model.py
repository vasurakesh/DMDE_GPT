import json

from django.core.management.base import BaseCommand
from django.db import transaction

from audit.service import record
from models_registry.models import ModelProvider, RegisteredModel


class Command(BaseCommand):
    help = "Register and activate a model from the console, for use during installation."

    def add_arguments(self, parser):
        parser.add_argument("engine_name")
        parser.add_argument("--display-name", default="")
        parser.add_argument(
            "--role", choices=RegisteredModel.Role.values, default=RegisteredModel.Role.CHAT
        )
        parser.add_argument(
            "--query-prefix",
            default="",
            help="What an embedding model needs before a search text. \\n is a new line.",
        )
        parser.add_argument("--provider", default="Ollama")
        parser.add_argument("--kind", choices=ModelProvider.Kind.values, default="ollama")
        parser.add_argument("--url", default="http://ollama:11434")
        parser.add_argument("--context", type=int, default=8192)
        parser.add_argument("--max-output", type=int, default=2048)
        parser.add_argument("--parallel", type=int, default=2)
        parser.add_argument("--reasoning", type=json.loads, default={}, help="JSON object")

    @transaction.atomic
    def handle(self, engine_name, **options):
        provider, _ = ModelProvider.objects.get_or_create(
            name=options["provider"], defaults={"kind": options["kind"], "base_url": options["url"]}
        )
        role = options["role"]
        has_default = RegisteredModel.objects.filter(role=role, is_default=True).exists()
        model, created = RegisteredModel.objects.update_or_create(
            provider=provider,
            engine_name=engine_name,
            role=role,
            defaults={
                "display_name": options["display_name"] or engine_name,
                "context_tokens": options["context"],
                "max_output_tokens": options["max_output"],
                "max_parallel": options["parallel"],
                "reasoning": options["reasoning"],
                "query_prefix": options["query_prefix"],
                "is_active": True,
            },
        )
        if not has_default:
            model.is_default = True
            model.save(update_fields=["is_default"])
        record("models.register", target=model, detail={"source": "console"})
        self.stdout.write(f"{'Registered' if created else 'Updated'} {model.display_name}.")
