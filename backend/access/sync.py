from django.db import transaction

from .catalog import PERMISSIONS, ROLES


@transaction.atomic
def sync_catalog(**_kwargs):
    """Make the stored roles and permissions match the catalog."""
    from .models import Permission, Role

    for code, description in PERMISSIONS.items():
        Permission.objects.update_or_create(code=code, defaults={"description": description})
    Permission.objects.exclude(code__in=PERMISSIONS).delete()
    for code, (name, permissions) in ROLES.items():
        role, _ = Role.objects.update_or_create(code=code, defaults={"name": name})
        role.permissions.set(permissions)
