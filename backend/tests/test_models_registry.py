import pytest
from django.core.management import call_command

from audit.models import AuditLog
from chat.models import Conversation, Message
from core import valkey
from models_registry.config import build_gateway_config
from models_registry.models import ModelProvider, RegisteredModel
from models_registry.status import KEY, encode_status


@pytest.fixture
def admin(make_user, client_for):
    return client_for(make_user("admin", "admin"))


def _publish(model, *, available=True, installed=("tiny:latest", "extra")):
    provider = {
        "id": str(model.provider_id),
        "name": "Engine",
        "healthy": True,
        "error": "",
        "installed": list(installed),
        "loaded": [],
    }
    row = {"id": str(model.pk), "available": available, "running": 1, "queued": 2}
    valkey.client().set(KEY, encode_status({"providers": [provider], "models": [row]}))


def test_register_activate_and_make_default(admin, model):
    data = {"provider": str(model.provider_id), "engine_name": "big", "display_name": "Big"}
    created = admin.post("/api/admin/models", data, format="json").json()
    assert not created["is_active"]
    url = f"/api/admin/models/{created['id']}"
    assert admin.post(f"{url}/default").status_code == 409
    assert admin.patch(url, {"is_active": True}, format="json").status_code == 200
    assert admin.post(f"{url}/default").status_code == 200
    assert RegisteredModel.objects.get(is_default=True).display_name == "Big"
    assert admin.patch(url, {"is_active": False}, format="json").status_code == 409
    assert AuditLog.objects.filter(action__startswith="models.").count() == 3


@pytest.mark.parametrize(
    "change",
    [
        {"reasoning": {"huge": "x"}},
        {"reasoning": {"fast": 3}},
        {"max_output_tokens": 4096},
        {"max_parallel": 0},
    ],
)
def test_bad_settings_are_refused(admin, model, change):
    reply = admin.patch(f"/api/admin/models/{model.pk}", change, format="json")
    assert reply.status_code == 400


@pytest.mark.parametrize("url", ["file:///etc/passwd", "http://user:pw@host", "ollama:11434"])
def test_bad_provider_addresses_are_refused(admin, url):
    data = {"name": "X", "kind": "vllm", "base_url": url}
    assert admin.post("/api/admin/providers", data, format="json").status_code == 400


def test_used_model_cannot_be_deleted(admin, model, make_user):
    chat = Conversation.objects.create(user=make_user())
    Message.objects.create(conversation=chat, role="assistant", model=model)
    assert admin.delete(f"/api/admin/models/{model.pk}").status_code == 409
    assert RegisteredModel.objects.filter(pk=model.pk).exists()


def test_status_lists_unregistered_models(admin, model):
    _publish(model)
    body = admin.get("/api/admin/models/status").json()
    assert body["gateway_ok"]
    assert [m["engine_name"] for m in body["unregistered"]] == ["extra"]


def test_availability_in_the_selector(admin, model):
    row = admin.get("/api/models").json()[0]
    assert row["is_available"] is False
    _publish(model)
    row = admin.get("/api/models").json()[0]
    assert row["is_available"] is True
    assert row["supports_reasoning"] is True


def test_config_version_follows_changes(model):
    before = build_gateway_config()
    assert before == build_gateway_config()
    model.max_parallel += 1
    model.save()
    assert build_gateway_config()["version"] != before["version"]


def test_overview(admin, model):
    _publish(model)
    body = admin.get("/api/admin/overview").json()
    services = {s["name"]: s["healthy"] for s in body["services"]}
    assert services == {
        "PostgreSQL": True,
        "Qdrant": True,
        "Document processing": False,
        "Studio worker": False,
        "Agent worker": False,
        "Valkey": True,
        "Chat worker": True,
        "Model gateway": True,
        "Engine": True,
    }
    assert (body["running"], body["queued"]) == (1, 2)
    assert (body["active_agents"], body["active_workflows"], body["waiting_approvals"]) == (0, 0, 0)


def test_register_provider_command(db):
    call_command("register_provider", "Remote", "http://remote-ollama:11434/")
    call_command("register_provider", "Remote", "http://other:11434")
    assert ModelProvider.objects.get().base_url == "http://other:11434"
