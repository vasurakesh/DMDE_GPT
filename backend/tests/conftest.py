import pytest
from rest_framework.test import APIClient

from access.models import Role
from access.sync import sync_catalog
from accounts.models import User
from core import valkey
from models_registry.models import ModelProvider, RegisteredModel

PASSWORD = "correct horse battery"


@pytest.fixture(autouse=True)
def clean_valkey():
    valkey.client().flushdb()


@pytest.fixture
def make_user(db):
    sync_catalog()  # A test that commits empties every table afterwards, roles included.

    def make(username="ana", role="standard", password=None, **fields):
        user = User.objects.create_user(username, password, display_name=username, **fields)
        user.roles.set([Role.objects.get(code=role)])
        return user

    return make


@pytest.fixture
def client_for():
    def make(user):
        client = APIClient()
        client.force_login(user)
        return client

    return make


@pytest.fixture
def model(db):
    provider = ModelProvider.objects.create(
        name="Engine", kind="ollama", base_url="http://engine:11434"
    )
    return RegisteredModel.objects.create(
        provider=provider,
        engine_name="tiny",
        display_name="Tiny",
        context_tokens=4096,
        max_output_tokens=512,
        reasoning={"fast": False, "deep": True},
        is_active=True,
        is_default=True,
    )
