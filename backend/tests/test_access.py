"""Every endpoint, for each of the seven roles. An endpoint missing from the table fails."""

import uuid

import pytest
from django.urls import URLPattern, get_resolver

from accounts.models import User
from chat.models import Conversation, Message
from models_registry.models import ModelProvider, RegisteredModel

ALL = {
    "super_admin",
    "admin",
    "manager",
    "researcher",
    "developer",
    "standard",
    "read_only",
}
ADMINS = {"super_admin", "admin"}
VIEWERS = ADMINS | {"manager"}
CHATTERS = ALL - {"read_only"}
PUBLIC = None

# Written out by hand rather than read from the code, so that it can disagree with the code.
ENDPOINTS = {
    ("GET", "health/live"): PUBLIC,
    ("GET", "health/ready"): PUBLIC,
    ("GET", "auth/session"): PUBLIC,
    ("POST", "auth/login"): PUBLIC,
    ("GET", "schema"): ALL,
    ("POST", "auth/logout"): ALL,
    ("POST", "auth/password"): ALL,
    ("PUT", "me/preferences"): ALL,
    ("GET", "me/sessions"): ALL,
    ("DELETE", "me/sessions"): ALL,
    ("GET", "admin/roles"): VIEWERS,
    ("GET", "admin/users"): VIEWERS,
    ("POST", "admin/users"): ADMINS,
    ("GET", "admin/users/{user}"): VIEWERS,
    ("PATCH", "admin/users/{user}"): ADMINS,
    ("POST", "admin/users/{user}/unlock"): ADMINS,
    ("GET", "admin/users/{user}/logins"): VIEWERS,
    ("GET", "models"): CHATTERS,
    ("GET", "admin/providers"): ADMINS,
    ("POST", "admin/providers"): ADMINS,
    ("GET", "admin/providers/{provider}"): ADMINS,
    ("PATCH", "admin/providers/{provider}"): ADMINS,
    ("DELETE", "admin/providers/{provider}"): ADMINS,
    ("GET", "admin/models"): ADMINS,
    ("POST", "admin/models"): ADMINS,
    ("GET", "admin/models/status"): ADMINS,
    ("GET", "admin/models/{model}"): ADMINS,
    ("PATCH", "admin/models/{model}"): ADMINS,
    ("DELETE", "admin/models/{model}"): ADMINS,
    ("POST", "admin/models/{model}/default"): ADMINS,
    ("GET", "conversations"): ALL,
    ("POST", "conversations"): CHATTERS,
    ("GET", "conversations/{chat}"): ALL,
    ("PATCH", "conversations/{chat}"): CHATTERS,
    ("DELETE", "conversations/{chat}"): CHATTERS,
    ("GET", "conversations/{chat}/messages"): ALL,
    ("POST", "conversations/{chat}/messages"): CHATTERS,
    ("GET", "conversations/{chat}/export"): ALL,
    ("POST", "messages/{message}/regenerate"): CHATTERS,
    ("POST", "messages/{message}/stop"): CHATTERS,
    ("GET", "admin/audit"): {"super_admin", "admin"},
    ("GET", "admin/overview"): VIEWERS,
}
_NAMES = {
    "admin/users/": "{user}",
    "admin/providers/": "{provider}",
    "admin/models/": "{model}",
    "conversations/": "{chat}",
    "messages/": "{message}",
}


def _routes(patterns, prefix=""):
    for pattern in patterns:
        route = prefix + str(pattern.pattern)
        if isinstance(pattern, URLPattern):
            for start, name in _NAMES.items():
                if route.startswith("api/" + start):
                    route = route.replace("<uuid:pk>", name)
            yield route.removeprefix("api/"), pattern.callback.cls
        else:
            yield from _routes(pattern.url_patterns, route)


def test_every_endpoint_is_in_the_table():
    found = {
        (method.upper(), route)
        for route, view in _routes(get_resolver().url_patterns)
        for method in view.http_method_names
        if method not in {"options", "head"} and hasattr(view, method)
    }
    assert found == set(ENDPOINTS)


@pytest.fixture
def paths(make_user, model):
    owned = {}

    def build(path, user):
        chat = Conversation.objects.create(user=user, title="Mine")
        question = Message.objects.create(conversation=chat, role="user", content="Hi")
        answer = Message.objects.create(
            conversation=chat, parent=question, role="assistant", content="Hello"
        )
        other = User.objects.filter(username="other").first() or make_user("other")
        engine = ModelProvider.objects.create(name=f"For {user}", kind="vllm", base_url="http://x")
        spare = RegisteredModel.objects.create(
            provider=engine, engine_name="spare", display_name="Spare", is_active=True
        )
        owned.update(
            user=other.pk,
            provider=engine.pk,
            model=spare.pk,
            chat=chat.pk,
            message=answer.pk,
        )
        return "/api/" + path.format(**owned)

    return build


@pytest.mark.parametrize(("method", "path"), ENDPOINTS, ids=lambda v: v.replace("/", "."))
def test_roles(method, path, paths, make_user, client_for):
    allowed = ENDPOINTS[method, path]
    for role in ALL:
        user = make_user(f"user-{role}", role)
        body = {"content": "Hi"} if path.endswith("/messages") else {}
        response = client_for(user).generic(
            method, paths(path, user), data=_json(body), content_type="application/json"
        )
        if allowed is PUBLIC or role in allowed:
            assert response.status_code not in {401, 403, 404, 405, 500}, (role, response.content)
        else:
            assert response.status_code == 403, role


def _json(body):
    import json

    return json.dumps(body)


@pytest.mark.parametrize(
    ("method", "path"), [k for k, v in ENDPOINTS.items() if v is not PUBLIC], ids=str
)
def test_signed_out_is_refused(method, path, db, client):
    path = path.format(
        **dict.fromkeys(["user", "provider", "model", "chat", "message"], uuid.uuid4())
    )
    assert client.generic(method, f"/api/{path}").status_code == 401


@pytest.mark.parametrize(
    ("method", "path"), [k for k in ENDPOINTS if "{chat}" in k[1] or "{message}" in k[1]], ids=str
)
@pytest.mark.parametrize("intruder_role", ["super_admin", "standard"])
def test_no_one_reaches_another_persons_chat(
    method, path, intruder_role, paths, make_user, client_for
):
    url = paths(path, make_user("owner"))
    intruder = client_for(make_user("intruder", intruder_role))
    response = intruder.generic(
        method, url, data=_json({"content": "Hi"}), content_type="application/json"
    )
    assert response.status_code == 404


def test_first_password_blocks_everything_but_changing_it(make_user, client_for):
    client = client_for(make_user(must_change_password=True))
    refused = client.get("/api/conversations")
    assert refused.status_code == 403
    assert refused.json()["code"] == "password_change_required"
    assert client.get("/api/auth/session").status_code == 200
    assert client.post("/api/auth/logout").status_code == 204
