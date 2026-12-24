import io
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from access.sync import sync_catalog
from accounts.models import LoginEvent, User, UserSession
from audit.models import AuditLog

from .conftest import PASSWORD


def sign_in(username="ana", password=PASSWORD, client=None):
    client = client or APIClient()
    data = {"username": username, "password": password}
    return client, client.post("/api/auth/login", data, format="json")


def test_sign_in_and_out(make_user):
    make_user(password=PASSWORD)
    client, reply = sign_in("ANA")
    assert reply.status_code == 200
    assert reply.json()["permissions"] == [
        "agents.use",
        "artifacts.read",
        "artifacts.use",
        "chat.read",
        "chat.use",
        "knowledge.read",
        "knowledge.use",
        "projects.read",
        "projects.use",
        "skills.create",
        "skills.use",
    ]
    assert client.get("/api/auth/session").json()["user"]["username"] == "ana"
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/session").json()["user"] is None
    assert not UserSession.objects.exists()


def test_failures_look_the_same(make_user):
    make_user(password=PASSWORD)
    make_user("off", password=PASSWORD, is_active=False)
    make_user("locked", password=PASSWORD, locked_until=timezone.now() + timedelta(hours=1))
    replies = [
        sign_in("ana", "wrong")[1],
        sign_in("nobody")[1],
        sign_in("off")[1],
        sign_in("locked")[1],
    ]
    assert {r.status_code for r in replies} == {401}
    assert len({r.content for r in replies}) == 1


def test_lockout_and_unlock(make_user, client_for):
    user = make_user(password=PASSWORD)
    for _ in range(5):
        sign_in(password="wrong")
    assert sign_in()[1].status_code == 401
    user.refresh_from_db()
    assert user.is_locked
    assert AuditLog.objects.filter(action="auth.lockout").count() == 1
    assert LoginEvent.objects.filter(result="locked").count() == 1

    admin = client_for(make_user("admin", "admin"))
    assert admin.post(f"/api/admin/users/{user.pk}/unlock").status_code == 204
    assert sign_in()[1].status_code == 200


def test_lock_ends_by_itself(make_user):
    make_user(password=PASSWORD, locked_until=timezone.now() - timedelta(seconds=1))
    assert sign_in()[1].status_code == 200


def test_login_rate_limit(db):
    codes = [sign_in("nobody", "x")[1].status_code for _ in range(21)]
    assert codes[-1] == 429


def test_csrf_is_required(make_user):
    make_user(password=PASSWORD)
    client = APIClient(enforce_csrf_checks=True)
    assert sign_in(client=client)[1].status_code == 403
    client.get("/api/auth/session")
    client.credentials(HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value)
    assert sign_in(client=client)[1].status_code == 200
    client.credentials()
    assert client.post("/api/conversations", {}, format="json").status_code == 403


def test_password_change_keeps_this_browser_and_ends_others(make_user):
    make_user(password=PASSWORD, must_change_password=True)
    here, _ = sign_in()
    there, _ = sign_in()
    data = {"current_password": PASSWORD, "new_password": "another long sentence"}
    assert here.post("/api/auth/password", data, format="json").status_code == 204
    assert here.get("/api/me/sessions").status_code == 200
    assert there.get("/api/me/sessions").status_code == 401
    assert sign_in(password="another long sentence")[1].status_code == 200


@pytest.mark.parametrize("bad", ["short", "123456789012345", "password1234"])
def test_weak_passwords_are_refused(make_user, bad):
    make_user(password=PASSWORD)
    client, _ = sign_in()
    data = {"current_password": PASSWORD, "new_password": bad}
    reply = client.post("/api/auth/password", data, format="json")
    assert reply.status_code == 400
    assert "new_password" in reply.json()["fields"]


def test_sign_out_other_browsers(make_user):
    make_user(password=PASSWORD)
    here, _ = sign_in()
    there, _ = sign_in()
    assert [s["is_current"] for s in here.get("/api/me/sessions").json()].count(True) == 1
    assert here.delete("/api/me/sessions").status_code == 204
    assert here.get("/api/me/sessions").status_code == 200
    assert there.get("/api/me/sessions").status_code == 401


def test_deactivating_signs_the_person_out(make_user, client_for):
    user = make_user(password=PASSWORD)
    client, _ = sign_in()
    admin = client_for(make_user("admin", "admin"))
    make_user("root", "super_admin")
    url = f"/api/admin/users/{user.pk}"
    assert admin.patch(url, {"is_active": False}, format="json").status_code == 200
    assert client.get("/api/me/sessions").status_code == 401
    assert sign_in()[1].status_code == 401


def test_admin_creates_user_who_must_change_password(make_user, client_for):
    make_user("root", "super_admin")
    admin = client_for(make_user("admin", "admin"))
    data = {
        "username": "new",
        "display_name": "New",
        "roles": ["standard"],
        "password": "first long password",
    }
    reply = admin.post("/api/admin/users", data, format="json")
    assert reply.status_code == 201, reply.content
    assert "password" not in reply.json()
    assert User.objects.get(username="new").must_change_password
    again = admin.post("/api/admin/users", data | {"username": "NEW"}, format="json")
    assert "username" in again.json()["fields"]
    entry = AuditLog.objects.filter(action="users.create").get()
    assert "first long password" not in str(entry.detail)


def test_admin_cannot_touch_or_create_admins(make_user, client_for):
    root = make_user("root", "super_admin")
    me = make_user("admin", "admin")
    admin = client_for(me)
    data = {"display_name": "Mine now"}
    assert admin.patch(f"/api/admin/users/{root.pk}", data, format="json").status_code == 403
    data = {"roles": ["super_admin"]}
    assert admin.patch(f"/api/admin/users/{me.pk}", data, format="json").status_code == 403
    assert admin.post(f"/api/admin/users/{root.pk}/unlock").status_code == 403


def test_last_super_admin_stays(make_user, client_for):
    root = make_user("root", "super_admin")
    client = client_for(root)
    for change in ({"is_active": False}, {"roles": ["standard"]}):
        reply = client.patch(f"/api/admin/users/{root.pk}", change, format="json")
        assert reply.status_code == 409
    root = User.objects.get(pk=root.pk)
    assert root.is_active
    assert "users.manage_admins" in root.permission_codes


def test_create_super_admin_command(db, monkeypatch):
    sync_catalog()
    monkeypatch.setattr("sys.stdin", io.StringIO("first long password\n"))
    call_command("create_super_admin", "root")
    user = User.objects.get(username="root")
    assert "users.manage_admins" in user.permission_codes
    assert sign_in("root", "first long password")[1].status_code == 200
