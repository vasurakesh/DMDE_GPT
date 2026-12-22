from pathlib import Path

from django.core.management.base import BaseCommand

from knowledge.ingest import used_models
from knowledge.models import VersionIndex
from knowledge.vectors import index_name, store


class Command(BaseCommand):
    help = (
        "Load the search indexes from a directory made by vectors_backup. An index that is not "
        "there is computed again in the background. Without a directory that happens to all."
    )

    def add_arguments(self, parser):
        parser.add_argument("directory", type=Path, nargs="?")

    def handle(self, directory, **options):
        for model in used_models():
            name = index_name(model)
            source = directory / f"{name}.snapshot" if directory else None
            if source and source.is_file():
                store().restore(name, source)
                self.stdout.write(f"Restored the index of {model.display_name}.")
                continue
            store().drop(name)
            VersionIndex.objects.filter(model=model).delete()
            self.stdout.write(f"The index of {model.display_name} will be computed again.")
