from datetime import timedelta

import pytest
from django.utils import timezone

from audit.models import AuditLog
from chat import context, streams
from chat.models import Conversation, Message
from chat.reasoning import recommend_level
from chat.tasks import purge_expired_conversations
from core import valkey

pytestmark = pytest.mark.django_db


@pytest.fixture
def chat(make_user, client_for, model, django_capture_on_commit_callbacks):
    """A small driver for the API that also plays the part of a worker."""

    class Chat:
        def __init__(self):
            self.user = make_user()
            self.client = client_for(self.user)
            self.id = self.client.post("/api/conversations", {}, format="json").json()["id"]

        def ask(self, content="Hello", parent=None, **options):
            with django_capture_on_commit_callbacks(execute=True):
                return self.client.post(
                    f"/api/conversations/{self.id}/messages",
                    {"content": content, "parent": parent, **options},
                    format="json",
                )

        def answer(self, reply, text="Hi there"):
            pk = reply.json()["answer"]["id"]
            Message.objects.filter(pk=pk).update(status="complete", content=text)
            return pk

    return Chat()


def _queued():
    return [fields["message_id"] for _, fields in valkey.client().xrange(streams.JOBS)]


def test_ask_queues_an_answer(chat):
    reply = chat.ask("What is an air gap?")
    assert reply.status_code == 201
    body = reply.json()
    assert body["conversation"]["title"] == "What is an air gap?"
    assert body["conversation"]["current_message"] == body["answer"]["id"]
    assert body["answer"]["status"] == "pending"
    assert _queued() == [body["answer"]["id"]]
    entry = AuditLog.objects.get(action="chat.ask")
    assert "air gap" not in str(entry.detail)


def test_one_answer_at_a_time(chat):
    chat.ask()
    assert chat.ask().status_code == 409


def test_regenerate_and_edit_keep_the_old_versions(chat):
    first = chat.ask()
    first_id = chat.answer(first)
    again = chat.client.post(f"/api/messages/{first_id}/regenerate", {}, format="json")
    assert again.json()["parent"] == first.json()["question"]["id"]
    Message.objects.filter(pk=again.json()["id"]).update(status="complete")
    edited = chat.ask("Hello again", parent=None)
    assert edited.json()["question"]["parent"] is None
    assert len(chat.client.get(f"/api/conversations/{chat.id}/messages").json()) == 5
    # The other branch can be chosen again.
    url = f"/api/conversations/{chat.id}"
    reply = chat.client.patch(url, {"current_message": first_id}, format="json")
    assert reply.json()["current_message"] == first_id


def test_messages_of_another_chat_are_not_accepted(chat, make_user):
    other = Conversation.objects.create(user=make_user("bo"))
    foreign = Message.objects.create(conversation=other, role="assistant", content="Secret")
    assert chat.ask(parent=str(foreign.pk)).status_code == 400
    url = f"/api/conversations/{chat.id}"
    reply = chat.client.patch(url, {"current_message": str(foreign.pk)}, format="json")
    assert reply.status_code == 400


def test_no_model(chat, model):
    model.is_default = model.is_active = False
    model.save()
    assert "model" in chat.ask().json()["fields"]


def test_stop_sets_the_flag(chat):
    pk = chat.ask().json()["answer"]["id"]
    assert chat.client.post(f"/api/messages/{pk}/stop").status_code == 202
    assert valkey.client().exists(streams.cancel_key(pk))


def test_search_titles_and_text(chat):
    chat.answer(chat.ask("Budget 100% plan"), "Quarterly figures")
    chat.client.post("/api/conversations", {}, format="json")

    def found(text):
        reply = chat.client.get("/api/conversations", {"search": text})
        return [c["id"] for c in reply.json()["results"]]

    assert found("budget") == found("QUARTERLY") == found("100%") == [chat.id]
    assert found("nothing like this") == []


def test_pin_rename_delete(chat):
    url = f"/api/conversations/{chat.id}"
    reply = chat.client.patch(url, {"title": "Plan", "is_pinned": True}, format="json")
    assert (reply.json()["title"], reply.json()["is_pinned"]) == ("Plan", True)
    assert chat.client.delete(url).status_code == 204
    assert chat.client.get(url).status_code == 404
    assert Conversation.objects.filter(pk=chat.id).exists()


def test_temporary_chats(chat):
    reply = chat.client.post("/api/conversations", {"is_temporary": True}, format="json")
    pk = reply.json()["id"]
    listed = chat.client.get("/api/conversations").json()["results"]
    assert pk not in [c["id"] for c in listed]
    url = f"/api/conversations/{pk}"
    assert chat.client.patch(url, {"is_temporary": False}, format="json").status_code == 400
    Conversation.objects.filter(pk=pk).update(expires_at=timezone.now() - timedelta(seconds=1))
    assert chat.client.get(url).status_code == 404


def test_purge(chat, make_user):
    old, recent = timezone.now() - timedelta(days=31), timezone.now() - timedelta(days=1)
    user = make_user("bo")
    Conversation.objects.create(user=user, title="expired", expires_at=recent)
    Conversation.objects.create(user=user, title="long deleted", deleted_at=old)
    Conversation.objects.create(user=user, title="just deleted", deleted_at=recent)
    purge_expired_conversations()
    assert [c.title for c in user.conversations.all()] == ["just deleted"]


def test_export(chat):
    chat.answer(chat.ask("Question"), "Answer with `code`")
    reply = chat.client.get(f"/api/conversations/{chat.id}/export")
    assert "attachment" in reply["Content-Disposition"]
    assert reply.content.decode() == (
        "# Question\n\n## You\n\nQuestion\n\n## DMDEGPT (Tiny)\n\nAnswer with `code`\n"
    )


def test_context_keeps_the_newest_messages(chat):
    parent = None
    for number in range(6):
        reply = chat.ask(f"{number} " + "word " * 300, parent=parent)
        parent = chat.answer(reply, "ok " * 300)
    question = Message.objects.get(pk=chat.ask("Last", parent=parent).json()["question"]["id"])
    built = context.build(question, context_tokens=4096, reserve=512, background="Be brief.")
    assert built.trimmed
    assert built.messages[0]["role"] == "system"
    assert "Be brief." in built.messages[0]["content"]
    assert built.messages[1]["role"] == "user"
    assert built.messages[-1]["content"] == "Last"
    assert sum(context.estimate_tokens(m["content"]) for m in built.messages) <= 4096 - 512


def test_context_follows_one_branch(chat):
    first = chat.answer(chat.ask("Original"), "First answer")
    chat.answer(chat.ask("Other branch"), "Other answer")
    question = Message.objects.get(pk=chat.ask("Next", parent=first).json()["question"]["id"])
    built = context.build(question, context_tokens=4096, reserve=512, background="")
    assert [m["content"] for m in built.messages[1:]] == ["Original", "First answer", "Next"]


def test_too_long_question(chat):
    question = Message.objects.get(pk=chat.ask("word " * 5000).json()["question"]["id"])
    with pytest.raises(context.ContextTooLarge):
        context.build(question, context_tokens=4096, reserve=512, background="")


@pytest.mark.parametrize(
    ("text", "level"),
    [
        ("Hi", "fast"),
        ("Compare these two offers", "balanced"),
        ("Analyze the trade-offs and design a rollout", "deep"),
        (
            "Write a comprehensive, rigorous analysis. Compare and evaluate each option?\n"
            "- cost\n- risk\n- time\n" + "detail " * 160,
            "maximum",
        ),
    ],
)
def test_recommended_level(text, level):
    assert recommend_level(text) == level
