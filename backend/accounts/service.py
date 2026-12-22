"""Sign-in, lockout, sessions and account changes."""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth import SESSION_KEY, login, password_validation
from django.contrib.auth.hashers import make_password
from django.contrib.sessions.models import Session
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied, ValidationError

from access.catalog import ADMIN_ROLES, SUPER_ADMIN
from access.models import Role
from audit.service import record
from core.exceptions import Conflict
from core.middleware import client_ip

from .models import LoginEvent, User, UserSession

_GENERIC = "The username or password is not correct, or the account is temporarily locked."


def sign_in(request, username: str, password: str) -> User:
    """Check credentials and start a session.

    The reply is the same for an unknown user, a wrong password and a locked account, and each
    case hashes a password once, so neither the text nor the timing shows which names exist.
    """
    with transaction.atomic():
        user = User.objects.select_for_update().filter(username__iexact=username).first()
        if user is None or not user.is_active or user.is_locked:
            make_password(password)
            result = LoginEvent.Result.FAILED
            if user is not None and user.is_locked:
                result = LoginEvent.Result.LOCKED
        elif user.check_password(password):
            result = LoginEvent.Result.SUCCESS
            user.failed_logins = 0
            user.locked_until = None
            user.last_login = timezone.now()
            user.save(update_fields=["failed_logins", "locked_until", "last_login"])
        else:
            result = LoginEvent.Result.FAILED
            _count_failure(request, user)
        LoginEvent.objects.create(
            user=user,
            username=username[:150],
            ip_address=client_ip(request),
            user_agent=_user_agent(request),
            result=result,
        )
        success = result == LoginEvent.Result.SUCCESS
        record(
            "auth.login",
            request=request,
            actor=user,
            success=success,
            detail={} if success else {"username": username[:150], "result": str(result)},
        )
    if not success:
        raise AuthenticationFailed(_GENERIC, code="invalid_credentials")
    login(request, user, backend="accounts.backends.LocalBackend")
    request.session.save()
    UserSession.objects.create(
        user=user,
        session_key=request.session.session_key,
        ip_address=client_ip(request),
        user_agent=_user_agent(request),
    )
    return user


def _count_failure(request, user):
    user.failed_logins += 1
    if user.failed_logins >= settings.LOGIN_MAX_FAILURES:
        user.failed_logins = 0
        user.locked_until = timezone.now() + timedelta(minutes=settings.LOGIN_LOCK_MINUTES)
        record("auth.lockout", request=request, actor=user, target=user)
    user.save(update_fields=["failed_logins", "locked_until"])


def _user_agent(request) -> str:
    return request.META.get("HTTP_USER_AGENT", "")[:300]


def end_sessions(user: User, *, keep: str | None = None) -> int:
    """Sign the user out everywhere, except in the session named by `keep`."""
    keys = list(
        user.user_sessions.exclude(session_key=keep or "").values_list("session_key", flat=True)
    )
    Session.objects.filter(session_key__in=keys).delete()
    user.user_sessions.filter(session_key__in=keys).delete()
    return len(keys)


def validate_password(password: str, user: User):
    try:
        password_validation.validate_password(password, user)
    except DjangoValidationError as error:
        raise ValidationError({"new_password": error.messages}) from error


@transaction.atomic
def change_own_password(request, current: str, new: str):
    user = User.objects.select_for_update().get(pk=request.user.pk)
    if not user.check_password(current):
        raise ValidationError({"current_password": ["The current password is not correct."]})
    if current == new:
        raise ValidationError({"new_password": ["Choose a password you are not using now."]})
    validate_password(new, user)
    user.set_password(new)
    user.must_change_password = False
    user.save(update_fields=["password", "must_change_password"])
    end_sessions(user, keep=request.session.session_key)
    # Keeps this browser signed in: Django ties the session to the password hash.
    request.session["_auth_user_hash"] = user.get_session_auth_hash()
    request.session[SESSION_KEY] = str(user.pk)
    record("auth.password_change", request=request, target=user)


def assert_may_manage(actor: User, target: User | None, role_codes: set[str]):
    """Only someone who may manage administrators can touch, create or appoint one."""
    if "users.manage_admins" in actor.permission_codes:
        return
    existing = set(target.roles.values_list("code", flat=True)) if target else set()
    if (existing | role_codes) & ADMIN_ROLES:
        raise PermissionDenied("Only a Super Administrator can manage administrators.")


@transaction.atomic
def save_user(request, *, user: User | None, data: dict) -> User:
    role_codes = set(data.pop("roles", None) or [])
    password = data.pop("password", None)
    assert_may_manage(request.user, user, role_codes)
    created = user is None
    if created:
        user = User(must_change_password=True)
    before = {} if created else _describe(user)
    for name, value in data.items():
        setattr(user, name, value)
    if password:
        validate_password(password, user)
        user.set_password(password)
        user.must_change_password = True
        user.failed_logins = 0
        user.locked_until = None
    user.save()
    if role_codes:
        user.roles.set(Role.objects.filter(code__in=role_codes))
    _assert_super_admin_remains()
    if not created and (password or not user.is_active):
        end_sessions(user)
    after = _describe(user)
    changed = {key: after[key] for key in after if before.get(key) != after[key]}
    if password and not created:
        changed["password"] = "reset"  # noqa: S105
    record(
        "users.create" if created else "users.update",
        request=request,
        target=user,
        detail=changed,
    )
    return user


def _describe(user: User) -> dict:
    return {
        "username": user.username,
        "display_name": user.display_name,
        "email": user.email,
        "is_active": user.is_active,
        "roles": sorted(user.roles.values_list("code", flat=True)),
    }


def _assert_super_admin_remains():
    # Lock the role row so that two requests cannot each remove one of the last two.
    Role.objects.select_for_update().get(code=SUPER_ADMIN)
    if not User.objects.filter(roles__code=SUPER_ADMIN, is_active=True).exists():
        raise Conflict("At least one active Super Administrator must remain.")


@transaction.atomic
def unlock(request, user: User):
    assert_may_manage(request.user, user, set())
    user.failed_logins = 0
    user.locked_until = None
    user.save(update_fields=["failed_logins", "locked_until"])
    record("users.unlock", request=request, target=user)
