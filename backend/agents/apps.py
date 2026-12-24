from django.apps import AppConfig
from django.db.models.signals import post_migrate


class AgentsConfig(AppConfig):
    name = "agents"

    def ready(self):
        from .catalog import sync_agents

        post_migrate.connect(sync_agents, sender=self)
