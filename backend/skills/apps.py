from django.apps import AppConfig
from django.db.models.signals import post_migrate


class SkillsConfig(AppConfig):
    name = "skills"

    def ready(self):
        from .library import sync_library

        post_migrate.connect(sync_library, sender=self)
