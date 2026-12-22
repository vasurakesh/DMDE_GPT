"""Libraries, documents and searches, with a real PostgreSQL and a real Qdrant."""

import json
import threading
import time
import uuid
from pathlib import Path

import pytest
from django.core.management import call_command
from django.utils import timezone

from accounts.models import UserGroup
from audit.models import AuditLog
from core import valkey
from knowledge import files, ingest, parser_client, retrieval, scanner, tasks
from knowledge.access_tags import document_acl
from knowledge.models import (
    Document,
    DocumentChunk,
    DocumentVersion,
    IngestionJob,
    KnowledgeLibrary,
    RetrievalSettings,
)
from knowledge.vectors import Scope, index_name, store
from models_registry.models import RegisteredModel

from .conftest import make_model

LEAVE = """# Leave
Employees receive twenty five vacation days each year.
# Travel
Hotels are booked through the travel desk.
\f# Expenses
Receipts must be handed in within thirty days."""


@pytest.fixture
def ana(make_user):
    return make_user("ana")


@pytest.fixture
def ben(make_user):
    return make_user("ben")


@pytest.fixture
def library(ana, client_for):
    response = client_for(ana).post("/api/knowledge/libraries", {"name": "Policies"})
    assert response.status_code == 201
    return response.json()["id"]


@pytest.fixture
def commit(django_capture_on_commit_callbacks):
    def call(function, *args, expect=200, **kwargs):
        with django_capture_on_commit_callbacks(execute=True):
            response = function(*args, **kwargs)
        assert response.status_code == expect, response.content
        return response

    return call


def grant(principal="everyone", level="view", **who):
    return {"principal": principal, "level": level} | {k: str(v.pk) for k, v in who.items()}


def found(user, query, **sources):
    return [
        hit.part.text for hit in retrieval.search(user, [query], retrieval.choose(user, **sources))
    ]


def share(commit, client, library, *grants):
    commit(client.put, f"/api/knowledge/libraries/{library}/access", {"grants": grants})


# --- from upload to search


def test_an_upload_can_be_searched_and_opened_at_its_page(
    knowledge, ana, client_for, library, upload
):
    client = client_for(ana)
    document = upload(client, library, "handbook.txt", LEAVE)
    detail = client.get(f"/api/knowledge/documents/{document['id']}").json()
    assert detail["title"] == "handbook"
    assert detail["latest"]["status"] == "ready"
    assert detail["latest"]["page_count"] == 2
    assert detail["current_version"] == detail["versions"][0]["id"]

    [hit] = retrieval.search(ana, ["When must receipts be handed in?"], retrieval.choose(ana))
    assert hit.part.page == 2
    chunk = client.get(f"/api/knowledge/chunks/{hit.part.pk}").json()
    assert chunk["heading_path"] == ["Expenses"]
    assert chunk["text"] == "Receipts must be handed in within thirty days."
    assert chunk["boxes"] == [[0.1, 0.1, 0.9, 0.2]]
    assert found(ana, "zebra crossing colours") == []


def test_download_gives_the_same_bytes_and_is_audited(knowledge, ana, client_for, library, upload):
    client = client_for(ana)
    document = upload(client, library, "handbook.html", "<script>alert(1)</script>")
    response = client.get(f"/api/knowledge/versions/{document['latest']['id']}/file")
    assert b"".join(response.streaming_content) == b"<script>alert(1)</script>"
    assert response["Content-Disposition"].startswith("attachment")
    assert AuditLog.objects.filter(action="documents.download", actor_id=ana.pk).exists()


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("tool.exe", b"MZ", "not supported"),
        ("empty.txt", b"", "empty"),
        ("large.txt", b"x" * (1024 * 1024 + 1), "1 MB"),
    ],
)
def test_unsuitable_files_are_refused(
    knowledge, ana, client_for, library, settings, name, content, message
):
    from django.core.files.uploadedfile import SimpleUploadedFile

    settings.MAX_UPLOAD_MB = 1
    response = client_for(ana).post(
        f"/api/knowledge/libraries/{library}/documents",
        {"file": SimpleUploadedFile(name, content)},
        format="multipart",
    )
    assert response.status_code == 400
    assert message in json.dumps(response.json())
    assert not Document.objects.exists()
    assert files.used_bytes() == 0


def test_a_damaged_file_fails_with_a_reason_and_can_be_retried(
    knowledge, ana, client_for, library, upload, commit
):
    client = client_for(ana)
    document = upload(client, library, "broken.txt", "BROKEN")
    latest = client.get(f"/api/knowledge/documents/{document['id']}").json()["latest"]
    assert (latest["status"], latest["job"]["status"]) == ("failed", "failed")
    assert "damaged" in latest["job"]["error"]
    files.original_path(DocumentVersion.objects.get()).write_text("Repaired by hand")
    commit(client.post, f"/api/knowledge/versions/{latest['id']}/retry", expect=202)
    assert DocumentVersion.objects.get().status == "ready"
    commit(client.post, f"/api/knowledge/versions/{latest['id']}/retry", expect=409)


def test_malware_is_refused_and_erased(
    knowledge, ana, client_for, library, upload, settings, monkeypatch
):
    settings.CLAMAV_HOST = "clamav"
    monkeypatch.setattr(scanner, "find_malware", lambda path: "Eicar-Test-Signature")
    upload(client_for(ana), library, "virus.txt", "bad")
    version = DocumentVersion.objects.select_related("job").get()
    assert "Eicar" in version.job.error
    assert not files.original_path(version).exists()


def test_a_job_waits_for_an_engine_that_is_down(knowledge, ana, client_for, library, upload):
    knowledge.down = True
    upload(client_for(ana), library, "handbook.txt", LEAVE)
    job = IngestionJob.objects.get()
    assert (job.status, job.step, job.attempts) == ("queued", "index", 1)
    knowledge.down = False
    assert ingest.run(job.pk) is None
    job.refresh_from_db()
    assert (job.status, job.version.status) == ("done", "ready")


def test_a_job_without_an_embedding_model_waits_without_failing(
    knowledge, ana, client_for, library, upload
):
    RegisteredModel.objects.filter(role="embedding").update(is_active=False, is_default=False)
    upload(client_for(ana), library, "handbook.txt", LEAVE)
    job = IngestionJob.objects.get()
    for _ in range(10):
        assert ingest.run(job.pk) == 60
    job.refresh_from_db()
    assert job.status == "queued"
    assert "embedding model" in job.error


def test_jobs_of_a_lost_worker_are_queued_again(knowledge, ana, client_for, library, upload):
    upload(client_for(ana), library, "handbook.txt", LEAVE)
    job = IngestionJob.objects.get()
    IngestionJob.objects.update(status="running", heartbeat_at=timezone.now())
    assert ingest.requeue_lost() == []
    assert ingest.run(job.pk) is None  # Taken, so a second worker leaves it alone.
    IngestionJob.objects.update(heartbeat_at=timezone.now() - 2 * ingest.LOST_AFTER)
    assert ingest.requeue_lost() == [job.pk]


# --- who may read what


def test_a_library_is_private_until_shared_and_again_after_it(
    knowledge, ana, ben, client_for, library, upload, commit
):
    owner, reader = client_for(ana), client_for(ben)
    document = upload(owner, library, "handbook.txt", LEAVE)
    url = f"/api/knowledge/documents/{document['id']}"
    assert found(ben, "vacation") == []
    assert reader.get(url).status_code == 404

    share(commit, owner, library, grant("user", user=ben))
    [text] = found(ben, "vacation")
    chunk = DocumentChunk.objects.get(text=text, parent__isnull=False)
    assert reader.get(f"/api/knowledge/chunks/{chunk.pk}").status_code == 200
    # Reading does not allow changing.
    assert reader.patch(url, {"title": "Mine now"}).status_code == 403
    assert reader.delete(url).status_code == 403
    assert reader.get(f"/api/knowledge/libraries/{library}/access").status_code == 403

    share(commit, owner, library)
    assert found(ben, "vacation") == []
    assert reader.get(f"/api/knowledge/chunks/{chunk.pk}").status_code == 404
    assert reader.get("/api/knowledge/documents").json()["results"] == []


def test_a_restricted_document_is_closed_inside_a_shared_library(
    knowledge, ana, ben, make_user, client_for, library, upload, commit
):
    owner = client_for(ana)
    share(commit, owner, library, grant())
    upload(owner, library, "handbook.txt", LEAVE)
    secret = upload(owner, library, "salaries.txt", "The codeword for salaries is Bluefinch.")
    url = f"/api/knowledge/documents/{secret['id']}/access"
    carla = make_user("carla")
    commit(owner.put, url, {"is_restricted": True, "grants": [grant("user", user=carla)]})

    assert found(carla, "codeword salaries") != []
    assert found(ben, "codeword salaries") == []
    # Naming it as a source does not open it either.
    assert found(ben, "codeword salaries", documents=[secret["id"]]) == []
    listed = client_for(ben).get(f"/api/knowledge/libraries/{library}/documents").json()
    assert [d["title"] for d in listed["results"]] == ["handbook"]
    assert client_for(ben).get(f"/api/knowledge/libraries/{library}").json()["document_count"] == 1
    commit(owner.put, url, {"is_restricted": True, "grants": []})
    assert found(carla, "codeword salaries") == []


def test_only_managers_may_restrict(knowledge, ana, ben, client_for, library, upload, commit):
    owner = client_for(ana)
    document = upload(owner, library, "handbook.txt", LEAVE)
    share(commit, owner, library, grant("user", "edit", user=ben))
    url = f"/api/knowledge/documents/{document['id']}/access"
    commit(client_for(ben).put, url, {"is_restricted": True, "grants": []}, expect=403)


def test_a_group_member_loses_access_when_leaving(
    knowledge, ana, ben, client_for, library, upload, commit
):
    group = UserGroup.objects.create(name="Finance")
    group.members.add(ben)
    owner = client_for(ana)
    upload(owner, library, "handbook.txt", LEAVE)
    share(commit, owner, library, grant("group", group=group))
    assert found(ben, "vacation") != []
    group.members.remove(ben)
    assert found(ben, "vacation") == []


def test_postgresql_decides_even_when_the_index_is_wrong(
    knowledge, ana, ben, client_for, library, upload
):
    document = upload(client_for(ana), library, "handbook.txt", LEAVE)
    model = RegisteredModel.objects.get(role="embedding")
    store().update_document(
        index_name(model), document["id"], ["everyone"], document["latest"]["id"]
    )
    scope = Scope(["everyone"])
    vector = [1.0] * 64
    assert store().search(index_name(model), vector, "vacation", scope, 5) != []
    assert found(ben, "vacation") == []


def test_a_search_must_say_who_is_asking():
    with pytest.raises(ValueError, match="who is asking"):
        Scope([])


def test_the_access_list_follows_the_owner(knowledge, ana, ben, client_for, library, make_user):
    admin = client_for(make_user("root", "admin"))
    response = admin.patch(f"/api/admin/libraries/{library}", {"owner": str(ben.pk)})
    assert response.status_code == 200
    assert "title" not in json.dumps(admin.get("/api/admin/libraries").json())
    document = Document(library=KnowledgeLibrary.objects.get())
    assert document_acl(document) == [f"user:{ben.pk}"]


def test_personal_files_cannot_be_shared(knowledge, ana, client_for, upload, commit):
    from django.core.files.uploadedfile import SimpleUploadedFile

    client = client_for(ana)
    file = SimpleUploadedFile("note.txt", b"A private note about zebras.")
    made = commit(
        client.post, "/api/knowledge/my-files", {"file": file}, format="multipart", expect=201
    )
    library = made.json()["library"]
    url = f"/api/knowledge/libraries/{library}"
    commit(client.put, f"{url}/access", {"grants": [grant()]}, expect=409)
    commit(client.delete, url, expect=409)
    assert found(ana, "private zebras") == ["A private note about zebras."]


# --- versions, deleting and re-indexing


def test_only_the_newest_version_is_searched_and_changes_are_shown(
    knowledge, ana, client_for, library, upload
):
    client = client_for(ana)
    document = upload(client, library, "handbook.txt", LEAVE)
    newer = LEAVE.replace("twenty five", "thirty") + "\nTaxis need a receipt."
    second = upload(client, library, "handbook.txt", newer, version_of=document["id"])
    assert second["number"] == 2
    assert found(ana, "vacation") == ["Employees receive thirty vacation days each year."]
    first = DocumentVersion.objects.get(number=1)
    changes = client.get(
        f"/api/knowledge/versions/{second['id']}/changes", {"since": str(first.pk)}
    ).json()
    assert [c["kind"] for c in changes] == ["changed", "added"]
    assert "twenty five" in changes[0]["old_text"]
    assert changes[1]["new_page"] == 2
    # The old version can still be read, for answers that cited it.
    old = DocumentChunk.objects.filter(version=first, parent__isnull=False).first()
    assert client.get(f"/api/knowledge/chunks/{old.pk}").status_code == 200


def test_a_failed_new_version_leaves_the_old_one_in_use(
    knowledge, ana, client_for, library, upload
):
    client = client_for(ana)
    document = upload(client, library, "handbook.txt", LEAVE)
    upload(client, library, "handbook.txt", "BROKEN", version_of=document["id"])
    assert found(ana, "vacation") != []


def test_deleted_documents_leave_the_search_at_once_and_the_disk_later(
    knowledge, ana, client_for, library, upload, commit, settings
):
    client = client_for(ana)
    document = upload(client, library, "handbook.txt", LEAVE)
    commit(client.delete, f"/api/knowledge/documents/{document['id']}", expect=204)
    assert found(ana, "vacation") == []
    model = RegisteredModel.objects.get(role="embedding")
    assert store().count(index_name(model)) == 0
    tasks.purge_deleted()
    assert files.used_bytes() > 0
    settings.DELETED_DOCUMENT_DAYS = 0
    tasks.purge_deleted()
    assert files.used_bytes() == 0
    assert not Document.objects.exists()


def test_a_new_embedding_model_takes_over_when_it_is_complete(
    knowledge, ana, client_for, library, upload
):
    upload(client_for(ana), library, "handbook.txt", LEAVE)
    old = RegisteredModel.objects.get(role="embedding")
    old.is_default = False
    old.save()
    new = make_model("embedding", "better")
    assert not ingest.reindex(seconds=-1)
    assert RetrievalSettings.load().search_model == old
    assert found(ana, "vacation") != []
    assert ingest.reindex(seconds=60)
    assert RetrievalSettings.load().search_model == new
    assert store().count(index_name(old)) == 0
    assert found(ana, "vacation") != []
    store().drop(index_name(new))


# --- the parser's folder


def _parser(root: Path, result: str):
    """The other side of the folder protocol."""
    end = time.monotonic() + 10
    while time.monotonic() < end:
        for ready in root.glob("*/ready"):
            folder = ready.parent
            ready.rename(folder / "taken")
            (folder / "output").mkdir()
            (folder / "output" / "document.json").write_text(
                json.dumps({"got": (folder / "input").read_text()})
            )
            (folder / "done").write_text(result)
            return
        time.sleep(0.02)


@pytest.mark.parametrize("result", ["ok", "error\nThis file has a password."])
def test_the_parser_folder(file_store, settings, tmp_path, result):
    source, jobs = tmp_path / "source", Path(settings.PARSER_JOBS_DIR)
    source.write_text("Text")
    jobs.mkdir()
    thread = threading.Thread(target=_parser, args=(jobs, result))
    thread.start()
    if result == "ok":
        parser_client.parse(source, "txt", tmp_path / "out")
        assert json.loads((tmp_path / "out" / "document.json").read_text()) == {"got": "Text"}
    else:
        with pytest.raises(parser_client.ParseFailed, match="password"):
            parser_client.parse(source, "txt", tmp_path / "out")
    thread.join()
    assert list(jobs.iterdir()) == []


# --- administration


def test_status_and_settings(knowledge, ana, make_user, client_for, library, upload):
    upload(client_for(ana), library, "handbook.txt", LEAVE)
    upload(client_for(ana), library, "broken.txt", "BROKEN")
    admin = client_for(make_user("root", "admin"))
    status = admin.get("/api/admin/knowledge").json()
    assert (status["documents"], status["vectors"], status["failed"]) == (2, 3, 1)
    assert status["failures"][0]["title"] == "broken"
    changed = admin.patch("/api/admin/knowledge/settings", {"passages": 3})
    assert changed.json()["passages"] == 3
    assert admin.patch("/api/admin/knowledge/settings", {"passages": 0}).status_code == 400


def test_groups(make_user, client_for, ana):
    admin = client_for(make_user("root", "admin"))
    made = admin.post("/api/admin/groups", {"name": "Finance", "member_ids": [str(ana.pk)]})
    assert made.status_code == 201
    assert [m["username"] for m in made.json()["members"]] == ["ana"]
    assert admin.post("/api/admin/groups", {"name": "finance"}).status_code == 400
    url = f"/api/admin/groups/{made.json()['id']}"
    assert admin.patch(url, {"member_ids": []}).json()["members"] == []
    assert admin.delete(url).status_code == 204
    assert AuditLog.objects.filter(action__startswith="groups.").count() == 3


def test_index_backup_and_restore(knowledge, ana, client_for, library, upload, tmp_path):
    upload(client_for(ana), library, "handbook.txt", LEAVE)
    model = RegisteredModel.objects.get(role="embedding")
    call_command("vectors_backup", tmp_path / "backup")
    store().drop(index_name(model))
    assert found(ana, "vacation") == []
    call_command("vectors_restore", tmp_path / "backup")
    assert found(ana, "vacation") != []
    # Without a copy the index is made again from PostgreSQL.
    call_command("vectors_restore")
    assert found(ana, "vacation") == []
    ingest.reindex(seconds=60)
    assert found(ana, "vacation") != []


def test_waiting_for_a_slow_search_outlasts_the_usual_time_limit():
    key = f"test:{uuid.uuid4().hex}"
    threading.Timer(5.5, lambda: valkey.client().rpush(key, "found")).start()
    assert valkey.wait_for(key, 10) == "found"
