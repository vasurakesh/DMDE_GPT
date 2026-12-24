"""Every endpoint, for each of the seven roles. An endpoint missing from the table fails."""

import io
import re
import uuid
from datetime import timedelta

import pytest
from django.urls import URLPattern, get_resolver
from django.utils import timezone

from accounts.models import User, UserGroup
from agents import tasks as run_tasks
from agents.models import Agent, Approval, Run, Step, Workflow
from artifacts import service as artifact_service
from artifacts import store
from artifacts import tasks as artifact_tasks
from artifacts.models import ArtifactComment, ArtifactFile, StudioJob
from chat.models import Conversation, Message
from knowledge import files, search_queue, tasks
from knowledge.models import (
    Document,
    DocumentChunk,
    DocumentVersion,
    IngestionJob,
    KnowledgeLibrary,
)
from memory.models import Memory, Note
from models_registry.models import ModelProvider, RegisteredModel
from projects.models import Project
from skills import package as packages
from skills import store as skill_store
from skills.models import Skill, SkillVersion
from skills.package import Package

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
    ("GET", "admin/groups"): ADMINS,
    ("POST", "admin/groups"): ADMINS,
    ("GET", "admin/groups/{group}"): ADMINS,
    ("PATCH", "admin/groups/{group}"): ADMINS,
    ("DELETE", "admin/groups/{group}"): ADMINS,
    ("GET", "knowledge/libraries"): ALL,
    ("POST", "knowledge/libraries"): CHATTERS,
    ("GET", "knowledge/libraries/{library}"): ALL,
    ("PATCH", "knowledge/libraries/{library}"): CHATTERS,
    ("DELETE", "knowledge/libraries/{library}"): CHATTERS,
    ("GET", "knowledge/libraries/{library}/access"): CHATTERS,
    ("PUT", "knowledge/libraries/{library}/access"): CHATTERS,
    ("GET", "knowledge/libraries/{library}/documents"): ALL,
    ("POST", "knowledge/libraries/{library}/documents"): CHATTERS,
    ("POST", "knowledge/my-files"): CHATTERS,
    ("GET", "knowledge/documents"): ALL,
    ("GET", "knowledge/documents/{document}"): ALL,
    ("PATCH", "knowledge/documents/{document}"): CHATTERS,
    ("DELETE", "knowledge/documents/{document}"): CHATTERS,
    ("GET", "knowledge/documents/{document}/access"): CHATTERS,
    ("PUT", "knowledge/documents/{document}/access"): CHATTERS,
    ("POST", "knowledge/documents/{document}/versions"): CHATTERS,
    ("POST", "knowledge/versions/{version}/retry"): CHATTERS,
    ("GET", "knowledge/versions/{version}/file"): ALL,
    ("GET", "knowledge/versions/{version}/pages/1"): ALL,
    ("GET", "knowledge/versions/{version}/sections"): ALL,
    ("GET", "knowledge/versions/{version}/changes?since={old_version}"): ALL,
    ("GET", "knowledge/chunks/{chunk}"): ALL,
    ("POST", "knowledge/search"): ALL,
    ("GET", "knowledge/principals"): CHATTERS,
    ("GET", "admin/knowledge"): ADMINS,
    ("PATCH", "admin/knowledge/settings"): ADMINS,
    ("GET", "admin/libraries"): ADMINS,
    ("PATCH", "admin/libraries/{library}"): ADMINS,
    ("GET", "projects"): ALL,
    ("POST", "projects"): CHATTERS,
    ("GET", "projects/{project}"): ALL,
    ("PATCH", "projects/{project}"): CHATTERS,
    ("DELETE", "projects/{project}"): CHATTERS,
    ("GET", "projects/{project}/members"): ALL,
    ("PUT", "projects/{project}/members"): CHATTERS,
    ("POST", "projects/{project}/leave"): ALL,
    ("GET", "projects/{project}/instructions"): ALL,
    ("POST", "projects/{project}/instructions"): CHATTERS,
    ("GET", "projects/{project}/activity"): ALL,
    ("PUT", "projects/{project}/libraries/{library}"): CHATTERS,
    ("DELETE", "projects/{project}/libraries/{library}"): CHATTERS,
    ("GET", "admin/projects"): ADMINS,
    ("PATCH", "admin/projects/{project}"): ADMINS,
    ("GET", "memories"): ALL,
    ("POST", "memories"): CHATTERS,
    ("DELETE", "memories"): CHATTERS,
    ("GET", "memories/{memory}"): ALL,
    ("PATCH", "memories/{memory}"): CHATTERS,
    ("DELETE", "memories/{memory}"): CHATTERS,
    ("GET", "notes"): ALL,
    ("POST", "notes"): CHATTERS,
    ("GET", "notes/{note}"): ALL,
    ("PATCH", "notes/{note}"): CHATTERS,
    ("DELETE", "notes/{note}"): CHATTERS,
    ("GET", "artifacts"): ALL,
    ("POST", "artifacts"): CHATTERS,
    ("POST", "artifacts/generate"): CHATTERS,
    ("POST", "artifacts/import"): CHATTERS,
    ("GET", "artifacts/slide-options"): ALL,
    ("GET", "artifacts/{artifact}"): ALL,
    ("PATCH", "artifacts/{artifact}"): CHATTERS,
    ("DELETE", "artifacts/{artifact}"): CHATTERS,
    ("PUT", "artifacts/{artifact}/content"): CHATTERS,
    ("POST", "artifacts/{artifact}/copy"): CHATTERS,
    ("GET", "artifacts/{artifact}/versions"): ALL,
    ("POST", "artifacts/{artifact}/versions"): CHATTERS,
    ("GET", "artifacts/{artifact}/versions/1"): ALL,
    ("POST", "artifacts/{artifact}/versions/1/restore"): CHATTERS,
    ("GET", "artifacts/{artifact}/comments"): ALL,
    ("POST", "artifacts/{artifact}/comments"): CHATTERS,
    ("PATCH", "artifacts/{artifact}/comments/{comment}"): CHATTERS,
    ("DELETE", "artifacts/{artifact}/comments/{comment}"): CHATTERS,
    ("POST", "artifacts/{artifact}/files"): CHATTERS,
    ("GET", "artifacts/{artifact}/files/{file}"): ALL,
    ("POST", "artifacts/{artifact}/assist"): CHATTERS,
    ("POST", "artifacts/{artifact}/export"): ALL,
    ("GET", "studio/jobs/{job}"): ALL,
    ("POST", "studio/jobs/{job}/cancel"): ALL,
    ("GET", "studio/jobs/{job}/file"): ALL,
    ("GET", "learning/overview"): ALL,
    ("GET", "learning/decks/{deck}/reviews"): ALL,
    ("POST", "learning/decks/{deck}/reviews"): ALL,
    ("GET", "learning/quizzes/{quiz}/attempts"): ALL,
    ("POST", "learning/quizzes/{quiz}/attempts"): ALL,
    ("GET", "skills"): CHATTERS,
    ("POST", "skills"): CHATTERS,
    ("POST", "skills/import"): CHATTERS,
    ("POST", "skills/suggest"): CHATTERS,
    ("GET", "skills/{skill}"): CHATTERS,
    ("PUT", "skills/{skill}"): CHATTERS,
    ("DELETE", "skills/{skill}"): CHATTERS,
    ("POST", "skills/{skill}/submit"): CHATTERS,
    ("GET", "skills/{skill}/access"): CHATTERS,
    ("PUT", "skills/{skill}/access"): CHATTERS,
    ("PUT", "skills/{skill}/projects/{project}"): CHATTERS,
    ("DELETE", "skills/{skill}/projects/{project}"): CHATTERS,
    ("GET", "skills/{skill}/export"): CHATTERS,
    ("GET", "skills/{skill}/file"): CHATTERS,
    ("GET", "admin/skills"): ADMINS,
    ("GET", "admin/skills/pending"): ADMINS,
    ("GET", "admin/skills/executions"): ADMINS,
    ("PATCH", "admin/skills/{skill}"): ADMINS,
    ("POST", "admin/skill-versions/{skill_version}/review"): ADMINS,
    ("GET", "admin/skill-versions/{skill_version}/file"): ADMINS,
    ("GET", "agents"): CHATTERS,
    ("GET", "agents/tools"): ALL,
    ("GET", "admin/agents"): ADMINS,
    ("POST", "admin/agents"): ADMINS,
    ("GET", "admin/agents/{agent}"): ADMINS,
    ("PATCH", "admin/agents/{agent}"): ADMINS,
    ("DELETE", "admin/agents/{agent}"): ADMINS,
    ("GET", "admin/sandbox"): ADMINS,
    ("GET", "runs"): CHATTERS,
    ("GET", "runs/{run}"): CHATTERS,
    ("DELETE", "runs/{run}"): CHATTERS,
    ("POST", "runs/{run}/cancel"): CHATTERS,
    ("POST", "runs/{run}/retry"): CHATTERS,
    ("POST", "runs/{run}/plan"): CHATTERS,
    ("POST", "runs/{run}/notebook"): CHATTERS,
    ("GET", "approvals"): CHATTERS,
    ("POST", "approvals/{approval}/decide"): CHATTERS,
    ("POST", "research"): CHATTERS,
    ("GET", "analyses"): CHATTERS,
    ("POST", "analyses"): CHATTERS,
    ("GET", "workflows"): CHATTERS,
    ("POST", "workflows"): CHATTERS,
    ("GET", "workflows/{workflow}"): CHATTERS,
    ("PUT", "workflows/{workflow}"): CHATTERS,
    ("DELETE", "workflows/{workflow}"): CHATTERS,
    ("POST", "workflows/{workflow}/runs"): CHATTERS,
    ("GET", "admin/audit"): {"super_admin", "admin"},
    ("GET", "admin/overview"): VIEWERS,
}
_NAMES = {
    "admin/users/": "{user}",
    "admin/providers/": "{provider}",
    "admin/models/": "{model}",
    "conversations/": "{chat}",
    "messages/": "{message}",
    "admin/groups/": "{group}",
    "admin/libraries/": "{library}",
    "knowledge/libraries/": "{library}",
    "knowledge/documents/": "{document}",
    "knowledge/versions/": "{version}",
    "knowledge/chunks/": "{chunk}",
    "admin/projects/": "{project}",
    "projects/": "{project}",
    "memories/": "{memory}",
    "notes/": "{note}",
    "artifacts/": "{artifact}",
    "studio/jobs/": "{job}",
    "learning/decks/": "{deck}",
    "learning/quizzes/": "{quiz}",
    "skills/": "{skill}",
    "admin/skills/": "{skill}",
    "admin/skill-versions/": "{skill_version}",
    "admin/agents/": "{agent}",
    "runs/": "{run}",
    "approvals/": "{approval}",
    "workflows/": "{workflow}",
}


def _routes(patterns, prefix=""):
    for pattern in patterns:
        route = prefix + str(pattern.pattern)
        if isinstance(pattern, URLPattern):
            for start, name in _NAMES.items():
                if route.startswith("api/" + start):
                    route = route.replace("<uuid:pk>", name)
            route = route.replace("<int:number>", "1").replace("<uuid:library>", "{library}")
            route = route.replace("<uuid:comment>", "{comment}").replace("<uuid:file>", "{file}")
            route = route.replace("<uuid:project>", "{project}")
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
    assert found == {(method, path.partition("?")[0]) for method, path in ENDPOINTS}


def _documents_of(user) -> dict:
    library = KnowledgeLibrary.objects.create(name="Mine", owner=user)
    document = Document.objects.create(library=library, title="Plan")
    pks = {}
    for number, name in ((1, "old_version"), (2, "version")):
        version = DocumentVersion.objects.create(
            document=document,
            number=number,
            file_name="plan.txt",
            file_path=f"originals/{document.pk}-{number}",
            size_bytes=4,
            sha256=str(number),
            status="ready",
        )
        files.original_path(version).parent.mkdir(parents=True, exist_ok=True)
        files.original_path(version).write_text("Plan")
        (files.parsed_dir(version) / "pages").mkdir(parents=True)
        (files.parsed_dir(version) / "pages" / "1.webp").write_bytes(b"picture")
        (files.parsed_dir(version) / "document.json").write_text('{"blocks": []}')
        pks[name] = version.pk
    IngestionJob.objects.create(version=version, status="failed")
    section = DocumentChunk.objects.create(version=version, position=0, text="Plan", end=4)
    part = DocumentChunk.objects.create(
        version=version, position=1, text="Plan", end=4, parent=section
    )
    return pks | {"library": library.pk, "document": document.pk, "chunk": part.pk}


def _artifacts_of(user) -> dict:
    made = {
        name: artifact_service.create(user, kind=kind, title="Mine")
        for name, kind in (("artifact", "document"), ("deck", "cards"), ("quiz", "quiz"))
    }
    document = made["artifact"]
    file = ArtifactFile.objects.create(
        artifact=document, role="image", name="a.png", media_type="image/png", size=4
    )
    job = StudioJob.objects.create(
        user=user, task="export", request={}, artifact=document, status="done"
    )
    StudioJob.objects.filter(pk=job.pk).update(result={"file": "a.docx"})
    for path in (store.path_of(file), store.export_path(job.pk)):
        store.write(path, io.BytesIO(b"file"))
    comment = ArtifactComment.objects.create(artifact=document, author=user, text="Mine")
    pks = {name: artifact.pk for name, artifact in made.items()}
    return pks | {"file": file.pk, "job": job.pk, "comment": comment.pk}


def _agents_of(user) -> dict:
    agent = Agent.objects.create(code=f"for-{user}", name="Mine", description="Mine")
    skill = Skill.objects.create(name="mine", owner=user)
    files = [{"path": "a.md", "size": 1, "kind": "text"}]
    about = {"number": 1, "origin": "imported", "status": "pending", "files": files}
    package = Package("mine", "Mine", "Mine", files={"a.md": b"a"})
    data = packages.write(package)
    version = SkillVersion.objects.create(
        skill=skill, instructions="Mine", sha256=packages.fingerprint(data), **about
    )
    skill_store.write(version, data)
    run = Run.objects.create(user=user, kind="agent", title="Mine", goal="Mine", agent=agent)
    step = Step.objects.create(run=run, number=1, tool="delete_artifact", status="asking")
    approval = Approval.objects.create(
        step=step, question="Mine?", digest="x", expires_at=timezone.now() + timedelta(days=1)
    )
    start = {"id": "start", "type": "input", "data": {"fields": []}}
    graph = {"nodes": [start], "edges": []}
    return {
        "agent": agent.pk,
        "skill": skill.pk,
        "skill_version": version.pk,
        "run": run.pk,
        "approval": approval.pk,
        "workflow": Workflow.objects.create(name="Mine", owner=user, graph=graph).pk,
    }


@pytest.fixture
def paths(make_user, model, file_store, monkeypatch):
    monkeypatch.setattr(search_queue, "ask", lambda *args, **kwargs: [])
    # These tests are about who may call what, so background work does not need to run.
    for task in (tasks.process, tasks.sync_document, tasks.sync_library, tasks.sync_project):
        monkeypatch.setattr(task, "delay", lambda *args: None)
    monkeypatch.setattr(artifact_tasks.run, "delay", lambda *args: None)
    monkeypatch.setattr(run_tasks.work, "delay", lambda *args: None)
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
        documents = _documents_of(user)
        project = Project.objects.create(name="Mine", owner=user)
        project.linked_libraries.add(documents["library"])
        owned.update(
            project=project.pk,
            memory=Memory.objects.create(scope="user", user=user, text="Mine").pk,
            note=Note.objects.create(author=user, title="Mine").pk,
            user=other.pk,
            provider=engine.pk,
            model=spare.pk,
            chat=chat.pk,
            message=answer.pk,
            group=UserGroup.objects.create(name=f"Group of {user}").pk,
            **documents,
            **_artifacts_of(user),
            **_agents_of(user),
        )
        return "/api/" + path.format(**owned)

    return build


@pytest.mark.parametrize(("method", "path"), ENDPOINTS, ids=lambda v: v.replace("/", "."))
def test_roles(method, path, paths, make_user, client_for):
    allowed = ENDPOINTS[method, path]
    for role in ALL:
        user = make_user(f"user-{role}", role)
        body = {"content": "Hi"} if path.endswith("/messages") else {}
        if path == "knowledge/search":
            body = {"query": "Hi"}
        response = client_for(user).generic(
            method, paths(path, user), data=_json(body), content_type="application/json"
        )
        if allowed is PUBLIC or role in allowed:
            assert response.status_code not in {401, 403, 404, 405, 500}, (role, response.content)
        else:
            assert response.status_code == 403, role


_PRIVATE = (
    "{(chat|message|library|document|version|chunk|project|memory|note|artifact|deck|quiz|job"
    "|skill|run|approval|workflow)}"
)


def _json(body):
    import json

    return json.dumps(body)


@pytest.mark.parametrize(
    ("method", "path"), [k for k, v in ENDPOINTS.items() if v is not PUBLIC], ids=str
)
def test_signed_out_is_refused(method, path, db, client):
    path = path.format(**dict.fromkeys(re.findall(r"{(\w+)}", path), uuid.uuid4()))
    assert client.generic(method, f"/api/{path}").status_code == 401


@pytest.mark.parametrize(
    ("method", "path"),
    [k for k in ENDPOINTS if re.search(_PRIVATE, k[1]) and not k[1].startswith("admin/")],
    ids=str,
)
@pytest.mark.parametrize("intruder_role", ["super_admin", "standard"])
def test_no_one_reaches_what_is_another_persons(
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
