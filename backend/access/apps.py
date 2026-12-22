from django.apps import AppConfig
from django.db.models.signals import post_migrate


class AccessConfig(AppConfig):
    name = "access"

    def ready(self):
        from .sync import sync_catalog

        post_migrate.connect(sync_catalog, sender=self)
