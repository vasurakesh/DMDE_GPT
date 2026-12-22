"""Memories and notes: who sees them, and what answers are told."""

import pytest
from django.utils import timezone

from audit.models import AuditLog
from chat import background
from chat.models import Citation, Conversation, Message
from memory.models import Memory, Note
from memory.tasks import purge_deleted_notes
from projects.models import Project, ProjectInstruction

from .test_knowledge import LEAVE, ana, ben, commit, grant, library
from .test_projects import join, make_project

__all__ = ["ana", "ben", "commit", "join", "library", "make_project"]


@pytest.fixture
def remember(client_for):
    def add(user, text, expect=201, **fields):
        body = {"scope": "user", "text": text} | fields
        response = client_for(user).post("/api/memories", body)
        assert response.status_code == expect, response.content
        return response.json()

    return add


def told(chat, question="Hi", tokens=8000):
    chat.refresh_from_db()
    return background.gather(chat, question, tokens)


def test_the_same_question_is_told_different_things_in_two_projects(
    ana, client_for, make_project, remember, model
):
    client, chats = client_for(ana), {}
    for name, unit in (("Bridge", "metres"), ("Tunnel", "feet")):
        project = make_project(ana, name, description=f"About the {name}.")
        client.post(f"/api/projects/{project}/instructions", {"text": f"Always use {unit}."})
        remember(ana, f"The {name} opens in June.", scope="project", project=project)
        chats[name] = Conversation.objects.create(user=ana, project_id=project)
    remember(ana, "I am an engineer.")
    bridge, tunnel = told(chats["Bridge"]).text, told(chats["Tunnel"]).text
    assert all(t in bridge for t in ("Always use metres.", "The Bridge opens", "About the Bridge"))
    assert not any(t in bridge for t in ("feet", "Tunnel"))
    assert not any(t in tunnel for t in ("metres", "Bridge"))
    assert "I am an engineer." in bridge
    assert "I am an engineer." in tunnel
    outside = told(Conversation.objects.create(user=ana)).text
    assert "I am an engineer." in outside
    assert not any(t in outside for t in ("Bridge", "Tunnel", "metres", "feet"))


def test_each_switch_turns_memory_off(ana, make_user, client_for, make_project, remember):
    boss = make_user("boss", "admin")
    project = make_project(ana)
    everyone = remember(boss, "The company is closed on Friday.", scope="organization")
    shared = remember(ana, "The bridge is red.", scope="project", project=project)
    own = remember(ana, "I like tables.", kind="preference")
    chat = Conversation.objects.create(user=ana, project_id=project)
    client = client_for(ana)

    def known():
        return {str(memory.pk) for memory in told(chat).memories}

    assert known() == {everyone["id"], shared["id"], own["id"]}
    assert "- Preference: I like tables." in told(chat).text
    client.patch(f"/api/memories/{own['id']}", {"is_enabled": False})
    assert known() == {everyone["id"], shared["id"]}
    client.patch(f"/api/memories/{own['id']}", {"is_enabled": True})
    client.put("/api/me/preferences", {"use_memory": False})
    assert known() == {everyone["id"], shared["id"]}
    client.patch(f"/api/projects/{project}", {"use_memory": False})
    assert known() == {everyone["id"]}
    assert told(Conversation.objects.create(user=boss)).memories[0].text == everyone["text"]


def test_a_temporary_chat_neither_uses_nor_leaves_memories(ana, client_for, remember):
    remember(ana, "I am an engineer.")
    chat = Conversation.objects.create(user=ana, is_temporary=True)
    assert told(chat).memories == []
    message = Message.objects.create(conversation=chat, role="assistant", content="Hello")
    remember(ana, "Something else", expect=409, message=str(message.pk))
    note = {"title": "Kept", "body": "Hello", "message": str(message.pk)}
    assert client_for(ana).post("/api/notes", note).status_code == 409


def test_memories_that_do_not_fit_are_chosen_by_the_question(ana, remember):
    for number in range(30):
        remember(ana, f"Fact {number} about something long enough to fill the space here.")
    remember(ana, "Our tax office is in Pune.")
    remember(ana, "The newest thing of all.")
    chat = Conversation.objects.create(user=ana)
    known = told(chat, "Where is the tax office?", tokens=2000)
    assert "Our tax office is in Pune." in known.text
    assert 1 < len(known.memories) < 32


def test_who_may_see_and_change_a_memory(
    ana, ben, make_user, client_for, make_project, join, remember, commit, knowledge
):
    project = make_project(ana)
    join(ana, project, grant("user", user=ben))
    shared = remember(ana, "The bridge is red.", scope="project", project=project)
    own = remember(ana, "I like tables.")
    client = client_for(ben)
    listed = client.get(f"/api/memories?scope=project&project={project}").json()
    assert [row["text"] for row in listed] == ["The bridge is red."]
    assert client.get("/api/memories").json() == []
    assert client.get(f"/api/memories/{own['id']}").status_code == 404
    assert client.patch(f"/api/memories/{shared['id']}", {"text": "Blue"}).status_code == 403
    assert client.delete(f"/api/memories/{shared['id']}").status_code == 403
    remember(ben, "Mine", expect=403, scope="project", project=project)
    remember(ben, "Mine", expect=403, scope="organization")
    remember(ben, "Mine", expect=400, scope="project")
    remember(ben, "Mine", expect=400, scope="user", project=project)
    join(ana, project)
    assert client.get(f"/api/memories/{shared['id']}").status_code == 404
    remember(ben, "Mine", expect=400, scope="project", project=project)
    outsider = client.get(f"/api/memories?scope=project&project={project}")
    assert outsider.status_code == 404


def test_the_same_thing_is_remembered_once_and_moves_nowhere(ana, client_for, remember):
    first = remember(ana, "I like tables.")
    remember(ana, "i like tables.", expect=400)
    url = f"/api/memories/{first['id']}"
    assert client_for(ana).patch(url, {"text": "I like lists."}).json()["text"] == "I like lists."
    assert client_for(ana).patch(url, {"scope": "organization"}).status_code == 400


def test_deleting_leaves_no_copy(ana, ben, client_for, remember, make_project):
    project = make_project(ana)
    secret = remember(ana, "The code is 1234.", scope="project", project=project)
    client = client_for(ana)
    assert client.delete(f"/api/memories/{secret['id']}").status_code == 204
    remember(ana, "The code is 1234.")
    remember(ben, "I stay.")
    assert client.delete("/api/memories").status_code == 204
    assert [m.text for m in Memory.objects.all()] == ["I stay."]
    assert "1234" not in client.get(f"/api/projects/{project}/activity").content.decode()
    assert not any("1234" in str(entry.detail) for entry in AuditLog.objects.all())


# --- notes


@pytest.fixture
def answer(ana, knowledge, client_for, library, upload):
    upload(client_for(ana), library, "handbook.txt", LEAVE)
    from knowledge.models import DocumentChunk

    chat = Conversation.objects.create(user=ana)
    message = Message.objects.create(conversation=chat, role="assistant", content="Thirty [1].")
    part = DocumentChunk.objects.filter(parent__isnull=False, text__contains="Receipts").get()
    Citation.objects.create(
        message=message,
        number=1,
        chunk=part,
        document=part.version.document,
        title="handbook",
        page=2,
        quote=part.text,
        score=1,
    )
    return message


def test_a_kept_answer_keeps_its_citations(
    answer, ana, ben, client_for, make_project, join, commit
):
    project = make_project(ana)
    join(ana, project, grant("user", user=ben))
    body = {"title": "Receipts", "body": answer.content, "message": str(answer.pk)}
    assert client_for(ben).post("/api/notes", body).status_code == 404
    made = client_for(ana).post("/api/notes", body | {"project": project}).json()
    assert (made["is_answer"], made["citations"][0]["page"]) == (True, 2)
    # The conversation can go, and the note still names its sources.
    answer.conversation.delete()
    again = client_for(ana).get(f"/api/notes/{made['id']}").json()
    assert (again["body"], again["citations"][0]["title"]) == ("Thirty [1].", "handbook")
    # A member without access to the document reads the note, but not the passage.
    seen = client_for(ben).get(f"/api/notes/{made['id']}").json()
    assert (seen["citations"][0]["quote"], seen["can_edit"]) == ("", False)
    assert seen["citations"][0]["is_available"] is False


def test_notes_of_a_project_and_ones_own(ana, ben, client_for, make_project, join, knowledge):
    project = make_project(ana)
    join(ana, project, grant("user", "edit", user=ben))
    client = client_for(ben)
    own = client.post("/api/notes", {"title": "Own"}).json()
    shared = client.post("/api/notes", {"title": "Shared", "project": project}).json()

    def titles(user, query=""):
        rows = client_for(user).get(f"/api/notes{query}").json()["results"]
        return [row["title"] for row in rows]

    assert titles(ben) == ["Own"]
    assert titles(ana) == []
    assert titles(ana, f"?project={project}") == ["Shared"]
    assert titles(ana, f"?project={project}&search=nothing") == []
    assert client_for(ana).get(f"/api/notes/{own['id']}").status_code == 404
    join(ana, project)
    assert client.get(f"/api/notes/{shared['id']}").status_code == 404
    assert client.get(f"/api/notes?project={project}").status_code == 404


def test_two_people_cannot_overwrite_each_other(
    ana, ben, client_for, make_project, join, knowledge
):
    project = make_project(ana)
    join(ana, project, grant("user", "edit", user=ben))
    url = f"/api/notes/{Note.objects.create(author=ana, project_id=project, title='Plan').pk}"
    first = client_for(ana).patch(url, {"body": "Ana's", "revision": 1}).json()
    assert (first["revision"], first["changed_by_name"]) == (2, "ana")
    assert client_for(ben).patch(url, {"body": "Ben's", "revision": 1}).status_code == 409
    assert client_for(ben).patch(url, {"body": "Ben's"}).status_code == 400
    assert client_for(ben).patch(url, {"body": "Both", "revision": 2}).status_code == 200
    join(ana, project, grant("user", user=ben))
    assert client_for(ben).patch(url, {"body": "x", "revision": 3}).status_code == 403
    assert client_for(ben).delete(url).status_code == 403


def test_deleted_notes_are_erased_later(ana, client_for):
    note = Note.objects.create(author=ana, title="Old")
    assert client_for(ana).delete(f"/api/notes/{note.pk}").status_code == 204
    assert client_for(ana).get(f"/api/notes/{note.pk}").status_code == 404
    purge_deleted_notes()
    assert Note.objects.count() == 1
    Note.objects.update(deleted_at=timezone.now() - timezone.timedelta(days=400))
    purge_deleted_notes()
    assert Note.objects.count() == 0


def test_an_answer_shows_what_it_was_told(ana, client_for, remember, model):
    project = Project.objects.create(name="Bridge", owner=ana)
    version = ProjectInstruction.objects.create(project=project, number=3, text="Be brief.")
    chat = Conversation.objects.create(user=ana, project=project)
    memory = remember(ana, "I am an engineer.")
    message = Message.objects.create(conversation=chat, role="assistant", instruction=version)
    message.memories.set([memory["id"]])
    url = f"/api/conversations/{chat.pk}/messages"
    [row] = client_for(ana).get(url).json()
    assert row["instructions_version"] == 3
    assert [m["text"] for m in row["memories"]] == ["I am an engineer."]
    client_for(ana).delete("/api/memories")
    assert client_for(ana).get(url).json()[0]["memories"] == []
