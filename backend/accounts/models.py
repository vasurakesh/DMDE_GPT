from functools import cached_property

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from access.models import Role
from core.models import BaseModel


class UserManager(BaseUserManager):
    def create_user(self, username, password=None, **fields):
        user = self.model(username=username.strip(), **fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def get_by_natural_key(self, username):
        return self.get(username__iexact=username)


class User(BaseModel, AbstractBaseUser):
    username = models.CharField(max_length=150)
    display_name = models.CharField(max_length=150)
    email = models.EmailField(blank=True)
    is_active = models.BooleanField(default=True)
    must_change_password = models.BooleanField(default=False)
    failed_logins = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    preferences = models.JSONField(default=dict, blank=True)
    roles = models.ManyToManyField(Role, related_name="users")

    objects = UserManager()
    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["display_name"]

    class Meta:
        ordering = ["username"]
        constraints = [models.UniqueConstraint(Lower("username"), name="user_username_ci_unique")]

    def __str__(self):
        return self.username

    @cached_property
    def permission_codes(self) -> frozenset[str]:
        if not self.is_active:
            return frozenset()
        return frozenset(
            code for code in self.roles.values_list("permissions__code", flat=True) if code
        )

    @property
    def is_locked(self) -> bool:
        return self.locked_until is not None and self.locked_until > timezone.now()


class UserSession(BaseModel):
    """One signed-in browser. Deleting the row's session key signs that browser out."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="user_sessions")
    session_key = models.CharField(max_length=40, unique=True)
    ip_address = models.GenericIPAddressField(null=True)
    user_agent = models.CharField(max_length=300, blank=True)
    last_seen_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-last_seen_at"]

    def __str__(self):
        return f"{self.user_id} {self.last_seen_at}"


class LoginEvent(BaseModel):
    class Result(models.TextChoices):
        SUCCESS = "success", "Signed in"
        FAILED = "failed", "Wrong username or password"
        LOCKED = "locked", "Account locked"

    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, related_name="login_events")
    username = models.CharField(max_length=150)
    ip_address = models.GenericIPAddressField(null=True)
    user_agent = models.CharField(max_length=300, blank=True)
    result = models.CharField(max_length=10, choices=Result.choices)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "-created_at"])]

    def __str__(self):
        return f"{self.username} {self.result}"


class UserGroup(BaseModel):
    """People who are given access together, such as a department."""

    name = models.CharField(max_length=120)
    description = models.CharField(max_length=300, blank=True)
    members = models.ManyToManyField(User, related_name="user_groups", blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(Lower("name"), name="group_name_ci_unique")]

    def __str__(self):
        return self.name
