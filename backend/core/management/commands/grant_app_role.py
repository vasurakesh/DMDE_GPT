from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection
from psycopg import sql

APPEND_ONLY = "audit_auditlog"


class Command(BaseCommand):
    help = "Give the application's database role its rights. Run by the owner after migrating."

    def handle(self, **options):
        role = sql.Identifier(settings.DATABASE_APP_ROLE)
        statements = [
            "GRANT USAGE ON SCHEMA public TO {role}",
            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {role}",
            "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {role}",
            "REVOKE UPDATE, DELETE, TRUNCATE ON {audit} FROM {role}",
            "REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON django_migrations FROM {role}",
        ]
        with connection.cursor() as cursor:
            for statement in statements:
                cursor.execute(
                    sql.SQL(statement).format(role=role, audit=sql.Identifier(APPEND_ONLY))
                )
        self.stdout.write(f"Granted rights to {settings.DATABASE_APP_ROLE}.")
