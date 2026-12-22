"""Projects, their members and their notebooks. Nothing may pass from one project to another."""

import pytest
from django.utils import timezone

from accounts.models import UserGroup
from audit.models import AuditLog
from chat.models import Conversation
from knowledge import retrieval, tasks
from knowledge.access_tags import document_acl
from knowledge.models import Document, KnowledgeLibrary
from projects.models import Project, ProjectActivity

from .test_knowledge import ana, ben, commit, found, grant

__all__ = ["ana", "ben", "commit"]


@pytest.fixture
def make_project(client_for):
    def make(owner, name="Bridge", **fields):
        response = client_for(owner).post("/api/projects", {"name": name} | fields)
        assert response.status_code == 201, response.content
        return response.json()["id"]

    return make


@pytest.fixture
def join(client_for, commit):
    def add(owner, project, *grants):
        path = f"/api/projects/{project}/members"
        return commit(client_for(owner).put, path, {"grants": list(grants)}).json()

    return add


def files_of(project):
    return KnowledgeLibrary.objects.get(project=project).pk


def test_a_project_is_closed_until_someone_is_added(
    ana, ben, knowledge, client_for, make_project, join
):
    project = make_project(ana)
    assert client_for(ben).get("/api/projects").json()["results"] == []
    assert client_for(ben).get(f"/api/projects/{project}").status_code == 404
    join(ana, project, grant("user", user=ben))
    [row] = client_for(ben).get("/api/projects").json()["results"]
    assert (row["level"], row["owner_name"], row["is_shared"]) == ("view", "ana", True)
    join(ana, project)
    assert client_for(ben).get(f"/api/projects/{project}").status_code == 404
    entry = AuditLog.objects.filter(action="projects.members").earliest("seq")
    assert entry.detail["grants"] == [{"principal": "user", "name": "ben", "level": "view"}]


@pytest.mark.parametrize(
    ("level", "expected"), [("view", (403, 403, 403)), ("edit", (201, 403, 403)), ("manage", None)]
)
def test_what_each_level_may_do(
    level, expected, ana, ben, knowledge, client_for, make_project, join, commit
):
    project = make_project(ana)
    join(ana, project, grant("user", level, user=ben))
    client, url = client_for(ben), f"/api/projects/{project}"
    results = (
        client.post("/api/knowledge/libraries", {"name": "More", "project": project}).status_code,
        client.post(f"{url}/instructions", {"text": "Be brief."}).status_code,
        client.patch(url, {"name": "Other"}).status_code,
    )
    assert results == (expected or (201, 201, 200))
    # Everyone sees who the members are, and only managers change them.
    assert client.get(f"{url}/members").json()["grants"][0]["name"] == "ben"
    assert client.put(f"{url}/members", {"grants": []}).status_code == (
        200 if level == "manage" else 403
    )


def test_files_of_a_project_follow_its_members(
    ana, ben, knowledge, client_for, make_project, join, upload, commit, make_user
):
    project = make_project(ana)
    document = upload(client_for(ana), files_of(project), "load.txt", "The bridge carries zebras.")
    assert found(ben, "bridge zebras") == []
    group = UserGroup.objects.create(name="Engineers")
    group.members.add(ben)
    join(ana, project, grant("group", group=group))
    assert found(ben, "bridge zebras") == ["The bridge carries zebras."]
    assert f"group:{group.pk}" in document_acl(Document.objects.get())
    group.members.clear()
    assert found(ben, "bridge zebras") == []
    # Sharing goes through the project alone.
    url = f"/api/knowledge/libraries/{files_of(project)}/access"
    commit(client_for(ana).put, url, {"grants": [grant()]}, expect=409)
    # A grant on one document opens nothing to a person outside the project.
    url = f"/api/knowledge/documents/{document['id']}"
    body = {"is_restricted": True, "grants": [grant("user", user=ben)]}
    commit(client_for(ana).put, f"{url}/access", body)
    assert client_for(ben).get(url).status_code == 404
    assert found(ben, "bridge zebras") == []


def test_the_owner_of_a_notebook_has_no_rights_beside_the_project(
    ana, ben, knowledge, client_for, make_project, join, upload
):
    project = make_project(ana)
    join(ana, project, grant("user", "edit", user=ben))
    client = client_for(ben)
    body = {"name": "Ben's", "project": project}
    notebook = client.post("/api/knowledge/libraries", body).json()
    upload(client, notebook["id"], "load.txt", "The bridge carries zebras.")
    join(ana, project)
    assert client.get(f"/api/knowledge/libraries/{notebook['id']}").status_code == 404
    assert found(ben, "bridge zebras") == []
    assert found(ana, "bridge zebras") != []


def test_a_question_in_a_project_searches_only_that_project(
    ana, knowledge, client_for, make_project, upload
):
    one, two, empty = (make_project(ana, name) for name in ("One", "Two", "Empty"))
    client = client_for(ana)
    library = client.post("/api/knowledge/libraries", {"name": "General"}).json()["id"]
    upload(client, files_of(one), "one.txt", "The budget of zebras is ten.")
    upload(client, files_of(two), "two.txt", "The budget of zebras is twenty.")
    general = upload(client, library, "general.txt", "The budget of zebras is thirty.")
    inside = {name: Project.objects.get(pk=pk) for name, pk in (("one", one), ("empty", empty))}

    def search(**choice):
        hits = retrieval.search(ana, ["zebras budget"], retrieval.choose(ana, **choice))
        return sorted(hit.part.text.split()[-1] for hit in hits)

    assert search(inside=inside["one"]) == ["ten."]
    assert search(inside=inside["empty"]) == []
    # Naming something outside of the project does not widen it.
    assert search(inside=inside["one"], libraries=[library]) == []
    assert search(inside=inside["one"], documents=[general["id"]]) == []
    assert search(inside=inside["one"], projects=[two]) == ["ten."]
    # Outside of projects a person can search all of it, or choose a project.
    assert search() == ["ten.", "thirty.", "twenty."]
    assert search(projects=[two]) == ["twenty."]
    # A connected library belongs to the project's sources.
    assert client.put(f"/api/projects/{one}/libraries/{library}").status_code == 204
    assert search(inside=inside["one"]) == ["ten.", "thirty."]
    assert client.delete(f"/api/projects/{one}/libraries/{library}").status_code == 204
    assert search(inside=inside["one"]) == ["ten."]


def test_connecting_a_library_opens_it_to_nobody(
    ana, ben, knowledge, client_for, make_project, join, upload
):
    project = make_project(ana)
    join(ana, project, grant("user", "edit", user=ben))
    library = client_for(ana).post("/api/knowledge/libraries", {"name": "Secret"}).json()["id"]
    upload(client_for(ana), library, "secret.txt", "The secret zebras.")
    link = f"/api/projects/{project}/libraries/{library}"
    assert client_for(ben).put(link).status_code == 404
    assert client_for(ana).put(link).status_code == 204
    inside = Project.objects.get()
    sources = retrieval.choose(ben, inside=inside)
    assert retrieval.search(ben, ["secret zebras"], sources) == []
    detail = client_for(ben).get(f"/api/projects/{project}").json()
    assert (detail["closed_libraries"], detail["ready_documents"]) == (1, 0)
    assert client_for(ana).get(f"/api/projects/{project}").json()["ready_documents"] == 1
    listed = client_for(ben).get(f"/api/knowledge/libraries?project={project}").json()
    assert [row["name"] for row in listed] == ["Project files"]
    titles = {
        user: [
            row["title"]
            for row in client_for(user)
            .get(f"/api/knowledge/documents?project={project}")
            .json()["results"]
        ]
        for user in (ana, ben)
    }
    assert titles == {ana: ["secret"], ben: []}
    history = client_for(ben).get(f"/api/projects/{project}/activity").content.decode()
    assert "Secret" not in history


def test_only_plain_libraries_can_be_connected(ana, knowledge, client_for, make_project):
    one, two = make_project(ana, "One"), make_project(ana, "Two")
    link = f"/api/projects/{one}/libraries/{files_of(two)}"
    assert client_for(ana).put(link).status_code == 409


def test_chats_stay_inside_their_project(ana, ben, knowledge, client_for, make_project, join):
    one, two = make_project(ana, "One"), make_project(ana, "Two")
    join(ana, one, grant("user", user=ben))
    client = client_for(ben)
    assert client.post("/api/conversations", {"project": two}).status_code == 400
    chat = client.post("/api/conversations", {"project": one}).json()
    assert chat["project_name"] == "One"
    both = {"project": one, "is_temporary": True}
    assert client.post("/api/conversations", both).status_code == 400
    # Other members do not see it, not even the owner of the project.
    url = f"/api/conversations/{chat['id']}"
    assert client_for(ana).get(url).status_code == 404
    assert client.get(f"/api/conversations?project={one}").json()["count"] == 1
    # Who leaves the project loses the chats in it, and finds them again after coming back.
    join(ana, one)
    assert client.get(url).status_code == 404
    assert client.get("/api/conversations").json()["count"] == 0
    join(ana, one, grant("user", user=ben))
    assert client.get(url).status_code == 200


def test_a_chat_moves_into_a_project_but_not_out(ana, client_for, make_project, model):
    one, two = make_project(ana, "One"), make_project(ana, "Two")
    client = client_for(ana)
    chat = Conversation.objects.create(user=ana, title="Loads")
    url = f"/api/conversations/{chat.pk}"
    assert client.patch(url, {"project": one}).json()["project"] == one
    assert client.patch(url, {"project": two}).status_code == 409
    assert client.patch(url, {"project": None}).status_code == 409
    assert client.patch(url, {"title": "New", "project": one}).json()["title"] == "New"


def test_sources_outside_the_project_are_refused(
    ana, knowledge, client_for, make_project, upload, model
):
    one, two = make_project(ana, "One"), make_project(ana, "Two")
    client = client_for(ana)
    chat = client.post("/api/conversations", {"project": one}).json()["id"]
    other = upload(client, files_of(two), "two.txt", "Two.")

    def ask(**sources):
        body = {"content": "Hi", "sources": sources}
        return client.post(f"/api/conversations/{chat}/messages", body)

    for sources in ({"documents": [other["id"]]}, {"projects": [two]}):
        refused = ask(**sources)
        assert refused.status_code == 400
        assert refused.json()["detail"] == "A chosen source is not part of this project."
    assert ask(libraries=[str(files_of(one))]).status_code == 201


def test_the_model_of_the_project_is_the_default(ana, client_for, make_project, model):
    from models_registry.models import RegisteredModel

    special = RegisteredModel.objects.create(
        provider=model.provider, engine_name="b", display_name="Special", is_active=True
    )
    project = make_project(ana, default_model=str(special.pk), reasoning_level="deep")
    client = client_for(ana)
    chat = client.post("/api/conversations", {"project": project}).json()["id"]
    answer = client.post(f"/api/conversations/{chat}/messages", {"content": "Hi"}).json()["answer"]
    assert answer["model_name"] == "Special"
    RegisteredModel.objects.filter(pk=special.pk).update(is_active=False)
    chat = client.post("/api/conversations", {"project": project}).json()["id"]
    answer = client.post(f"/api/conversations/{chat}/messages", {"content": "Hi"}).json()["answer"]
    assert answer["model_name"] == "Tiny"


def test_instructions_keep_their_versions(ana, client_for, make_project):
    project = make_project(ana)
    client, url = client_for(ana), f"/api/projects/{project}"
    assert client.post(f"{url}/instructions", {"text": "Use metres."}).json()["number"] == 1
    assert client.post(f"{url}/instructions", {"text": "Use metres."}).status_code == 409
    assert client.post(f"{url}/instructions", {"text": ""}).json()["number"] == 2
    history = client.get(f"{url}/instructions").json()["results"]
    assert [(row["number"], row["text"]) for row in history] == [(2, ""), (1, "Use metres.")]
    assert client.get(url).json()["instructions"] == ""


def test_leaving(ana, ben, client_for, make_project, join, commit, knowledge):
    project = make_project(ana)
    join(ana, project, grant("user", user=ben))
    commit(client_for(ana).post, f"/api/projects/{project}/leave", expect=409)
    commit(client_for(ben).post, f"/api/projects/{project}/leave", expect=204)
    assert client_for(ben).get(f"/api/projects/{project}").status_code == 404
    group = UserGroup.objects.create(name="All")
    group.members.add(ben)
    join(ana, project, grant("group", group=group))
    commit(client_for(ben).post, f"/api/projects/{project}/leave", expect=409)


def test_history_names_no_restricted_document(
    ana, knowledge, client_for, make_project, upload, commit
):
    project = make_project(ana)
    client = client_for(ana)
    first = upload(client, files_of(project), "plan.txt", "Plan.")
    commit(client.patch, f"/api/projects/{project}", {"description": "New"})
    url = f"/api/knowledge/documents/{first['id']}"
    commit(client.put, f"{url}/access", {"is_restricted": True, "grants": []})
    commit(client.delete, url, expect=204)
    rows = client.get(f"/api/projects/{project}/activity").json()["results"]
    assert [(row["action"], row["subject"]) for row in rows] == [
        ("file_deleted", ""),
        ("changed", ""),
        ("file_added", "plan"),
        ("created", ""),
    ]


def test_a_deleted_project_takes_everything_with_it(
    ana, ben, knowledge, client_for, make_project, join, upload, commit, settings
):
    project = make_project(ana)
    join(ana, project, grant("user", "edit", user=ben))
    document = upload(client_for(ben), files_of(project), "load.txt", "The bridge has zebras.")
    client_for(ben).post("/api/conversations", {"project": project})
    commit(client_for(ben).delete, f"/api/projects/{project}", expect=403)
    commit(client_for(ana).delete, f"/api/projects/{project}", expect=204)
    for person in (ana, ben):
        assert found(person, "bridge zebras") == []
        url = f"/api/knowledge/documents/{document['id']}"
        assert client_for(person).get(url).status_code == 404
    assert client_for(ben).get("/api/conversations").json()["count"] == 0
    settings.DELETED_DOCUMENT_DAYS = 30
    tasks.purge_deleted()
    assert Project.objects.count() == 1
    Project.objects.update(deleted_at=timezone.now() - timezone.timedelta(days=31))
    tasks.purge_deleted()
    for table in (Project, KnowledgeLibrary, Document, Conversation, ProjectActivity):
        assert table.objects.count() == 0


def test_an_administrator_gives_a_project_a_new_owner_but_cannot_look_inside(
    ana, ben, knowledge, client_for, make_user, make_project, upload, commit
):
    project = make_project(ana)
    upload(client_for(ana), files_of(project), "load.txt", "The bridge has zebras.")
    admin = client_for(make_user("boss", "admin"))
    [row] = admin.get("/api/admin/projects").json()["results"]
    assert (row["name"], row["owner_name"]) == ("Bridge", "ana")
    assert admin.get(f"/api/projects/{project}").status_code == 404
    assert admin.get("/api/admin/libraries").json()["results"] == []
    commit(admin.patch, f"/api/admin/projects/{project}", {"owner": str(ben.pk)})
    assert found(ben, "bridge zebras") != []
    assert found(ana, "bridge zebras") == []
