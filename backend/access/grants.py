"""Who may use which resource. Other apps ask here and never read the grants themselves."""

from django.db import transaction
from django.db.models import Q, QuerySet

from .models import AccessGrant, principal_tag

_ORDER = [AccessGrant.Level.VIEW, AccessGrant.Level.EDIT, AccessGrant.Level.MANAGE]


def at_least(level: str) -> list[str]:
    return _ORDER[_ORDER.index(level) :]


def _applies_to(user) -> Q:
    return (
        Q(principal=AccessGrant.Principal.EVERYONE)
        | Q(user=user)
        | Q(group__in=user.user_groups.all())
    )


def granted_ids(user, resource_type: str, level: str = AccessGrant.Level.VIEW) -> QuerySet:
    """The ids of the resources that the user has at least this level on, as a subquery."""
    return AccessGrant.objects.filter(
        _applies_to(user), resource_type=resource_type, level__in=at_least(level)
    ).values("resource_id")


def tags_for(user) -> list[str]:
    """Every way in which the search index may name this user."""
    groups = user.user_groups.values_list("pk", flat=True)
    return [
        "everyone",
        principal_tag("user", user.pk),
        *(principal_tag("group", g) for g in groups),
    ]


def grants_on(resource_type: str, resource_id) -> QuerySet[AccessGrant]:
    return (
        AccessGrant.objects.filter(resource_type=resource_type, resource_id=resource_id)
        .select_related("user", "group")
        .order_by("created_at")
    )


def level_of(user, owner_id, grants) -> AccessGrant.Level | None:
    """The highest level that a list of grants gives this user. The owner may do everything."""
    if owner_id == user.pk:
        return AccessGrant.Level.MANAGE
    groups = {group.pk for group in user.user_groups.all()}
    mine = {
        g.level
        for g in grants
        if g.principal == AccessGrant.Principal.EVERYONE
        or g.user_id == user.pk
        or g.group_id in groups
    }
    return next((level for level in reversed(_ORDER) if level in mine), None)


def describe(grants: list[dict]) -> list[dict]:
    """New grants as they go into the audit log."""
    return [
        {
            "principal": g["principal"],
            "name": str(g.get("user") or g.get("group") or ""),
            "level": g["level"],
        }
        for g in grants
    ]


@transaction.atomic
def replace_grants(resource_type: str, resource_id, grants: list[dict]):
    """Store this list and nothing else. Each item has principal, user or group, and level."""
    grants_on(resource_type, resource_id).delete()
    AccessGrant.objects.bulk_create(
        AccessGrant(resource_type=resource_type, resource_id=resource_id, **grant)
        for grant in grants
    )


def remove_grants(resource_type: str, resource_ids):
    AccessGrant.objects.filter(
        resource_type=resource_type, resource_id__in=list(resource_ids)
    ).delete()
