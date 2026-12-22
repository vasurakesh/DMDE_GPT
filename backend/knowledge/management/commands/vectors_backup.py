from pathlib import Path

from django.core.management.base import BaseCommand

from knowledge.ingest import used_models
from knowledge.vectors import index_name, store


class Command(BaseCommand):
    help = "Write a snapshot of every search index to a directory."

    def add_arguments(self, parser):
        parser.add_argument("directory", type=Path)

    def handle(self, directory, **options):
        directory.mkdir(parents=True, exist_ok=True)
        for model in used_models():
            name = index_name(model)
            store().snapshot(name, directory / f"{name}.snapshot")
            self.stdout.write(f"Saved the index of {model.display_name}.")
