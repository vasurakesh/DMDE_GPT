"""Questions about documents, from the browser's request to the stored citations."""

import json

import pytest
from asgiref.sync import sync_to_async
from django.db import connection

from chat.context import TUTOR_RULES
from chat.models import Citation, Conversation, Message
from knowledge import search_queue
from knowledge.grounding import NOT_FOUND
from knowledge.models import Document, DocumentChunk

from .test_chat_worker import DONE, Gateway, run_worker, stop_worker, text, wait_until
from .test_knowledge import LEAVE, ana, ben, library

__all__ = ["ana", "ben", "library", "run_worker"]
pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture(autouse=True)
def allow_cleanup(transactional_db):
    yield
    with connection.cursor() as cursor:
        cursor.execute("ALTER TABLE audit_auditlog DISABLE TRIGGER audit_append_only")


@pytest.fixture
def handbook(knowledge, ana, client_for, library, upload):
    return upload(client_for(ana), library, "handbook.txt", LEAVE)


@pytest.fixture
def ask(client_for, model):
    @sync_to_async
    def send(user, content, sources, expect=201, chat=None, **extra):
        chat = chat or Conversation.objects.create(user=user)
        parent = chat.messages.order_by("-created_at").first()
        response = client_for(user).post(
            f"/api/conversations/{chat.pk}/messages",
            {
                "content": content,
                "sources": sources,
                "parent": str(parent.pk) if parent else None,
            }
            | extra,
        )
        assert response.status_code == expect, response.content
        return Message.objects.get(pk=response.json()["answer"]["id"]) if expect == 201 else None

    return send


@sync_to_async
def read(client_for, user, message):
    rows = client_for(user).get(f"/api/conversations/{message.conversation_id}/messages").json()
    return next(row for row in rows if row["id"] == str(message.pk))


EVERYTHING = {"libraries": [], "documents": []}


async def test_an_answer_cites_the_page_it_came_from(
    handbook, ana, ask, run_worker, client_for, knowledge
):
    gateway = Gateway(text("Receipts must be handed in within thirty days [1][7]."), DONE)
    started = await run_worker(gateway)
    answer = await ask(ana, "When must receipts be handed in?", EVERYTHING)
    await wait_until(answer, "complete")
    await stop_worker(started)
    row = await read(client_for, ana, answer)
    assert row["content"] == "Receipts must be handed in within thirty days [1]."
    assert row["grounding"] == "cited"
    [citation] = row["citations"]
    assert (citation["title"], citation["page"], citation["is_available"]) == ("handbook", 2, True)
    sent = gateway.requests[0]["messages"]
    assert "Use only what the passages say" in sent[0]["content"]
    assert '<passage number="1" from="handbook / Expenses, page 2">' in sent[-1]["content"]
    # The question is stored as it was asked, without the passages.
    assert (await Message.objects.aget(role="user")).content == "When must receipts be handed in?"


async def test_nothing_found_is_said_without_asking_the_model(handbook, ana, ask, run_worker):
    gateway = Gateway(text("Something invented"), DONE)
    started = await run_worker(gateway)
    answer = await ask(ana, "Which zebras live underwater?", EVERYTHING)
    await wait_until(answer, "complete")
    await stop_worker(started)
    assert (answer.content, answer.grounding) == (NOT_FOUND, "not_found")
    assert gateway.requests == []


async def test_a_chosen_document_is_read_completely(handbook, ana, ask, run_worker):
    gateway = Gateway(text("A summary."), DONE)
    started = await run_worker(gateway)
    answer = await ask(ana, "Summarize this", {"libraries": [], "documents": [handbook["id"]]})
    await wait_until(answer, "complete")
    await stop_worker(started)
    sent = gateway.requests[0]["messages"][-1]["content"]
    assert all(words in sent for words in ("vacation days", "travel desk", "thirty days"))
    assert (answer.grounding, answer.sources_partial) == ("uncited", False)


async def test_rights_are_checked_when_the_answer_is_made(
    handbook, ana, ask, run_worker, client_for
):
    """The question was allowed, and the document was closed before the worker got to it."""
    answer = await ask(ana, "Vacation?", {"libraries": [], "documents": [handbook["id"]]})
    await Document.objects.aupdate(deleted_at="2026-01-01T00:00:00Z")
    gateway = Gateway(text("Secret"), DONE)
    started = await run_worker(gateway)
    await wait_until(answer, "complete")
    await stop_worker(started)
    assert answer.grounding == "not_found"
    assert gateway.requests == []


async def test_quotes_disappear_with_the_access(handbook, ana, ask, run_worker, client_for):
    started = await run_worker(Gateway(text("Receipts within thirty days [1]."), DONE))
    answer = await ask(ana, "When must receipts be handed in?", EVERYTHING)
    await wait_until(answer, "complete")
    await stop_worker(started)
    await Document.objects.aupdate(deleted_at="2026-01-01T00:00:00Z")
    [citation] = (await read(client_for, ana, answer))["citations"]
    assert (citation["is_available"], citation["quote"], citation["title"]) == (False, "", "")
    await Document.objects.all().adelete()
    assert await Citation.objects.filter(chunk=None).acount() == 1


async def test_others_documents_cannot_be_named_as_sources(handbook, ben, ask):
    sources = {"libraries": [], "documents": [handbook["id"]]}
    await ask(ben, "Vacation?", sources, expect=400)


async def test_a_follow_up_is_searched_as_a_whole_question(
    handbook, ana, ask, run_worker, knowledge
):
    knowledge.plan = "When must receipts be handed in?\n- deadline for receipts"
    gateway = Gateway(text("Receipts within thirty days [1]."), DONE)
    started = await run_worker(gateway)
    first = await ask(ana, "Tell me about receipts", EVERYTHING)
    await wait_until(first, "complete")
    chat = await Conversation.objects.aget()
    second = await ask(ana, "And by when?", EVERYTHING, chat=chat)
    await wait_until(second, "complete")
    await stop_worker(started)
    searched = [b["texts"][0] for path, b in knowledge.calls if path == "/v1/embed"]
    assert searched[-3:] == [
        "When must receipts be handed in?",
        "deadline for receipts",
        "And by when?",
    ]
    history = gateway.requests[-1]["messages"][2]
    assert history == {"role": "assistant", "content": "Receipts within thirty days."}


async def test_comparing_gives_every_document_its_share(
    handbook, ana, ask, run_worker, client_for, library, upload
):
    other = await sync_to_async(
        lambda: upload(
            client_for(ana), library, "old.txt", "# Leave\nEmployees receive ten vacation days."
        )
    )()
    sources = {"libraries": [], "documents": [handbook["id"], other["id"]]}
    gateway = Gateway(text("| Leave | twenty five [1] | ten [2] |"), DONE)
    started = await run_worker(gateway)
    answer = await ask(ana, "Compare the leave", sources, mode="compare")
    await wait_until(answer, "complete")
    await stop_worker(started)
    messages = gateway.requests[0]["messages"]
    assert "one row for each point" in " ".join(messages[0]["content"].split())
    assert 'from="handbook' in messages[-1]["content"]
    assert 'from="old' in messages[-1]["content"]
    one = {"libraries": [], "documents": [handbook["id"]]}
    await ask(ana, "Compare", one, expect=400, mode="compare")


async def test_a_failed_search_is_explained(handbook, ana, ask, run_worker, knowledge):
    knowledge.down = True
    started = await run_worker(Gateway())
    answer = await ask(ana, "Vacation?", EVERYTHING)
    await wait_until(answer, "failed")
    await stop_worker(started)
    assert answer.error == "The model is not running."


async def test_the_search_page_reaches_the_index_through_the_worker(
    handbook, ana, ben, run_worker, client_for
):
    started = await run_worker(Gateway())
    search = sync_to_async(
        lambda user: client_for(user).post("/api/knowledge/search", {"query": "vacation"}),
        thread_sensitive=False,
    )
    [hit] = (await search(ana)).json()
    assert "vacation days" in hit["chunk"]["text"]
    assert (await search(ben)).json() == []
    await stop_worker(started)


def test_a_search_result_is_read_with_the_persons_own_rights(
    handbook, ben, client_for, monkeypatch
):
    chunk = DocumentChunk.objects.filter(parent__isnull=False).first()
    leak = [{"chunk": str(chunk.pk), "score": 1}]
    monkeypatch.setattr(search_queue, "ask", lambda *args, **kwargs: json.loads(json.dumps(leak)))
    assert client_for(ben).post("/api/knowledge/search", {"query": "x"}).json() == []


async def test_the_export_lists_the_sources(handbook, ana, ask, run_worker, client_for):
    started = await run_worker(Gateway(text("Receipts within thirty days [1]."), DONE))
    answer = await ask(ana, "When must receipts be handed in?", EVERYTHING)
    await wait_until(answer, "complete")
    await stop_worker(started)
    url = f"/api/conversations/{answer.conversation_id}/export"
    export = await sync_to_async(lambda: client_for(ana).get(url).content.decode())()
    assert "1. handbook, Expenses, page 2" in export


async def test_the_same_question_in_two_projects(
    knowledge, ana, ask, run_worker, client_for, upload
):
    """The exit test of phase 3: each answer knows its own project, and nothing of the other."""
    chats = {}

    @sync_to_async
    def prepare(name, amount):
        client = client_for(ana)
        project = client.post("/api/projects", {"name": name}).json()["id"]
        client.post(f"/api/projects/{project}/instructions", {"text": f"Speak of {name}."})
        [notebook] = client.get(f"/api/knowledge/libraries?project={project}").json()
        upload(client, notebook["id"], f"{name}.txt", f"The zebra budget is {amount}.")
        chats[name] = Conversation.objects.create(user=ana, project_id=project)

    await prepare("Bridge", "eleven")
    await prepare("Tunnel", "seventy")
    gateway = Gateway(text("It is known [1]."), DONE)
    started = await run_worker(gateway)
    for name in chats:
        answer = await ask(ana, "What is the zebra budget?", EVERYTHING, chat=chats[name])
        await wait_until(answer, "complete")
        assert (await read(client_for, ana, answer))["instructions_version"] == 1
    await stop_worker(started)
    bridge, tunnel = (json.dumps(request["messages"]) for request in gateway.requests)
    assert "eleven" in bridge
    assert "Speak of Bridge." in bridge
    assert "seventy" in tunnel
    assert "Speak of Tunnel." in tunnel
    assert not any(word in bridge for word in ("Tunnel", "seventy"))
    assert not any(word in tunnel for word in ("Bridge", "eleven"))


async def test_a_question_is_not_answered_after_leaving_the_project(
    knowledge, ana, ben, ask, run_worker
):
    from projects.models import Project

    project = await Project.objects.acreate(name="Bridge", owner=ana)
    chat = await Conversation.objects.acreate(user=ana, project=project)
    answer = await ask(ana, "Hello", None, chat=chat)
    await Project.objects.aupdate(owner=ben)
    gateway = Gateway(text("Secret"), DONE)
    started = await run_worker(gateway)
    await wait_until(answer, "failed")
    await stop_worker(started)
    assert "no longer have access" in answer.error
    assert gateway.requests == []


async def test_the_tutor_teaches_with_and_without_documents(handbook, ana, ask, run_worker):
    gateway = Gateway(text("Thirty days [1]. What happens after that?"), DONE)
    started = await run_worker(gateway)
    for sources in (EVERYTHING, None):
        answer = await ask(ana, "When must receipts be handed in?", sources, mode="tutor")
        await wait_until(answer, "complete")
    await stop_worker(started)
    rules = [
        any(TUTOR_RULES in one["content"] for one in request["messages"])
        for request in gateway.requests
        if "schema" not in request or not request["schema"]
    ]
    assert rules[0]
    assert rules[-1]
