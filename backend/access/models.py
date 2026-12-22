from django.conf import settings
from django.db import models

from core.models import BaseModel


class Permission(models.Model):
    code = models.CharField(max_length=60, primary_key=True)
    description = models.CharField(max_length=200)

    def __str__(self):
        return self.code


class Role(BaseModel):
    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    permissions = models.ManyToManyField(Permission, related_name="roles")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class AccessGrant(BaseModel):
    """Lets a person, a group or everyone use one resource, such as a library."""

    class Level(models.TextChoices):
        VIEW = "view", "Can read"
        EDIT = "edit", "Can add and change"
        MANAGE = "manage", "Can also share and delete"

    class Principal(models.TextChoices):
        USER = "user", "Person"
        GROUP = "group", "Group"
        EVERYONE = "everyone", "Everyone"

    resource_type = models.CharField(max_length=30)
    resource_id = models.UUIDField()
    principal = models.CharField(max_length=10, choices=Principal.choices)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, related_name="+"
    )
    group = models.ForeignKey(
        "accounts.UserGroup", on_delete=models.CASCADE, null=True, related_name="+"
    )
    level = models.CharField(max_length=10, choices=Level.choices)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["resource_type", "resource_id", "principal", "user", "group"],
                nulls_distinct=False,
                name="one_grant_per_principal",
            ),
            models.CheckConstraint(
                condition=models.Q(principal="user", user__isnull=False, group__isnull=True)
                | models.Q(principal="group", user__isnull=True, group__isnull=False)
                | models.Q(principal="everyone", user__isnull=True, group__isnull=True),
                name="grant_names_its_principal",
            ),
        ]

    def __str__(self):
        return f"{self.principal} {self.level} {self.resource_type} {self.resource_id}"

    @property
    def tag(self) -> str:
        return principal_tag(self.principal, self.user_id or self.group_id)


def principal_tag(principal: str, pk=None) -> str:
    """How a principal is written in the search index."""
    return f"{principal}:{pk}" if pk else principal
