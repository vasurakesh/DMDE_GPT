import json
import re
import zlib

import httpx
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from access.models import Role
from access.sync import sync_catalog
from accounts.models import User
from agents import tasks as run_tasks
from agents.catalog import sync_agents
from agents.models import Agent
from core import valkey
from knowledge import files, inference, ingest, parser_client, tasks
from knowledge.vectors import index_name, store
from models_registry.models import ModelProvider, RegisteredModel
from skills.library import sync_library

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
def agents(db, monkeypatch):
    """The agents and skills of the release, as the migrate step makes them."""
    monkeypatch.setattr(run_tasks.work, "delay", lambda *args: None)
    sync_agents()
    sync_library()
    return {agent.code: agent for agent in Agent.objects.all()}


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


# --- documents


@pytest.fixture
def file_store(settings, tmp_path):
    settings.FILES_DIR = str(tmp_path / "files")
    settings.PARSER_JOBS_DIR = str(tmp_path / "jobs")
    return files.root()


def _words(text):
    return {w.removesuffix("s") for w in re.findall(r"\w+", text.lower()) if len(w) > 3}


class Engine:
    """Stands in for the gateway: texts are alike when they share words."""

    def __init__(self):
        self.calls = []
        self.plan = ""
        self.answers = []  # What the model writes next, in this order. Then the plan again.
        self.down = False

    def handle(self, request):
        body = json.loads(request.content)
        self.calls.append((request.url.path, body))
        if self.down:
            return httpx.Response(503, json={"detail": "The model is not running."})
        if request.url.path == "/v1/embed":
            return httpx.Response(200, json={"vectors": [self._vector(t) for t in body["texts"]]})
        if request.url.path == "/v1/rerank":
            query = _words(body["query"])
            scores = [len(query & _words(text)) / max(1, len(query)) for text in body["documents"]]
            return httpx.Response(200, json={"scores": scores})
        text = self.answers.pop(0) if self.answers else self.plan
        text = text if isinstance(text, str) else json.dumps(text)
        done = {"type": "done", "finish_reason": "stop", "tokens_in": 5, "tokens_out": 7}
        lines = [{"type": "content", "text": text}, done]
        return httpx.Response(200, text="".join(json.dumps(line) + "\n" for line in lines))

    def _vector(self, text):
        vector = [0.01] * 64
        for word in _words(text):
            vector[zlib.crc32(word.encode()) % 64] += 1
        return vector


def parse_text(source, extension, target):
    """Reads plain text in the way of the parser: "# " is a heading, a form feed a new page."""
    text = source.read_text()
    if text.startswith("BROKEN"):
        raise parser_client.ParseFailed("This file could not be read. It may be damaged.")
    blocks, pages = [], text.split("\f")
    for page, content in enumerate(pages, 1):
        for line in filter(str.strip, content.split("\n")):
            level = len(line) - len(line.lstrip("#"))
            kind = "heading" if level else "text"
            box = [0.1, 0.1, 0.9, 0.2]
            blocks.append(
                {
                    "type": kind,
                    "text": line.lstrip("# "),
                    "level": level or None,
                    "page": page,
                    "boxes": [box],
                }
            )
    target.mkdir(parents=True, exist_ok=True)
    sizes = [{"number": n, "width": 600, "height": 800} for n in range(1, len(pages) + 1)]
    parsed = {"blocks": blocks, "pages": sizes, "metadata": {"kind": "text"}}
    (target / "document.json").write_text(json.dumps(parsed))


@pytest.fixture
def engine(monkeypatch):
    engine = Engine()
    client = httpx.Client(base_url="http://gateway", transport=httpx.MockTransport(engine.handle))
    monkeypatch.setattr(inference, "_client", lambda: client)
    return engine


def make_model(role, name):
    provider, _ = ModelProvider.objects.get_or_create(
        name="Inference", defaults={"kind": "llamacpp", "base_url": "http://inference:8080"}
    )
    return RegisteredModel.objects.create(
        provider=provider,
        engine_name=name,
        display_name=name,
        role=role,
        context_tokens=2048,
        is_active=True,
        is_default=True,
    )


@pytest.fixture
def knowledge(db, file_store, engine, monkeypatch):
    """Real PostgreSQL and Qdrant, with background tasks that run at once."""
    embedding = make_model("embedding", "embed")
    make_model("reranking", "rerank")
    monkeypatch.setattr(parser_client, "parse", parse_text)
    monkeypatch.setattr(tasks.process, "delay", ingest.run)
    monkeypatch.setattr(tasks.sync_document, "delay", tasks.sync_document)
    monkeypatch.setattr(tasks.sync_library, "delay", tasks.sync_library)
    monkeypatch.setattr(tasks.sync_project, "delay", tasks.sync_project)
    yield engine
    for name in {index_name(embedding)}:
        store().drop(name)


@pytest.fixture
def upload(django_capture_on_commit_callbacks):
    def send(client, library, name, text, *, version_of=None):
        path = f"knowledge/libraries/{library}/documents"
        if version_of:
            path = f"knowledge/documents/{version_of}/versions"
        body = {"file": SimpleUploadedFile(name, text.encode())}
        with django_capture_on_commit_callbacks(execute=True):
            response = client.post(f"/api/{path}", body, format="multipart")
        assert response.status_code == 201, response.content
        return response.json()

    return send
