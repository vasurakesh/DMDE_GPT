"""Artifacts: saving, versions, who may do what, and the work with models and files."""

import copy
import json
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from artifacts import content as contents
from artifacts import converter, jobs, parts, service, slides, store
from artifacts import tasks as studio
from artifacts.models import Artifact, ArtifactFile, ArtifactVersion, StudioJob
from audit.models import AuditLog
from knowledge.models import Document
from knowledge.parser_client import ParseFailed
from models_registry.models import ModelUsage
from projects.models import ProjectActivity

from .test_knowledge import ana, ben, commit, grant, library
from .test_projects import join, make_project

__all__ = ["ana", "ben", "commit", "grant", "join", "library", "make_project"]
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


def doc(*lines):
    paragraphs = [{"type": "paragraph", "content": [{"type": "text", "text": t}]} for t in lines]
    return contents.empty("document") | {"doc": {"type": "doc", "content": paragraphs}}


def text_of(content):
    return [node["content"][0]["text"] for node in content["doc"]["content"]]


@pytest.fixture
def made(client_for, file_store):
    def make(user, kind="document", expect=201, **fields):
        body = {"kind": kind, "title": "Plan"} | fields
        response = client_for(user).post("/api/artifacts", body, format="json")
        assert response.status_code == expect, response.content
        return response.json()

    return make


def save(client, artifact, content, expect=200):
    body = {"content": content, "revision": artifact["revision"]}
    response = client.put(f"/api/artifacts/{artifact['id']}/content", body, format="json")
    assert response.status_code == expect, response.content
    artifact["revision"] = response.json().get("revision", artifact["revision"])
    return response.json()


@pytest.mark.parametrize("kind", Artifact.Kind.values)
def test_each_kind_is_created_changed_closed_and_opened_again(kind, ana, client_for, made):
    client, artifact = client_for(ana), made(ana, kind)
    before = client.get(f"/api/artifacts/{artifact['id']}").json()["content"]
    changed = before | {"remark": "kept"}
    save(client, artifact, changed)
    after = client.get(f"/api/artifacts/{artifact['id']}").json()
    assert after["content"] == changed
    assert after["can_edit"] is True
    versions = client.get(f"/api/artifacts/{artifact['id']}/versions").json()
    assert [v["number"] for v in versions] == [2, 1]
    restored = client.post(
        f"/api/artifacts/{artifact['id']}/versions/1/restore", {"revision": after["revision"]}
    ).json()
    assert restored["content"] == before
    newest = client.get(f"/api/artifacts/{artifact['id']}/versions").json()[0]
    assert (newest["number"], newest["reason"], newest["restored_from"]) == (3, "restored", 1)


def test_saves_within_ten_minutes_are_one_version(ana, client_for, made):
    client, artifact = client_for(ana), made(ana)
    url = f"/api/artifacts/{artifact['id']}/versions"
    for text in ("a", "ab", "abc"):
        save(client, artifact, doc(text))
    assert [v["number"] for v in client.get(url).json()] == [2, 1]
    assert client.post(url, {"name": "For the board"}).status_code == 201
    save(client, artifact, doc("abcd"))
    versions = client.get(url).json()
    assert [(v["number"], v["name"]) for v in versions] == [(3, ""), (2, "For the board"), (1, "")]
    ArtifactVersion.objects.filter(number=3).update(created_at=timezone.now() - timedelta(hours=1))
    save(client, artifact, doc("abcde"))
    save(client, artifact, doc("abcde"))  # Nothing changed.
    assert [v["number"] for v in client.get(url).json()] == [4, 3, 2, 1]
    assert text_of(client.get(f"{url}/3").json()["content"]) == ["abcd"]


def test_old_versions_make_room_but_named_ones_stay(ana, client_for, made, monkeypatch):
    monkeypatch.setattr(service, "MAX_VERSIONS", 3)
    client, artifact = client_for(ana), made(ana)
    url = f"/api/artifacts/{artifact['id']}/versions"
    save(client, artifact, doc("named"))
    client.post(url, {"name": "Keep"})
    for number in range(4):
        ArtifactVersion.objects.update(created_at=timezone.now() - timedelta(hours=1))
        save(client, artifact, doc(str(number)))
    assert [v["number"] for v in client.get(url).json()] == [6, 2, 1]


def test_two_people_cannot_overwrite_each_other(ana, client_for, made):
    client, artifact = client_for(ana), made(ana)
    other = dict(artifact)
    save(client, artifact, doc("mine"))
    save(client, other, doc("theirs"), expect=409)


@pytest.mark.parametrize(
    ("kind", "content"),
    [
        ("document", {}),
        ("document", "text"),
        ("cards", {"cards": [{"front": "", "back": "b"}]}),
        ("cards", {"cards": ["x"]}),
        ("quiz", {"questions": [{"text": "a", "options": ["1"], "answer": 0}]}),
        ("quiz", {"questions": [{"text": "a", "options": ["1", "2"], "answer": 2}]}),
        ("quiz", {"questions": [{"text": "a", "options": ["1", "2"], "answer": True}]}),
    ],
)
def test_content_of_the_wrong_shape_is_refused(kind, content, ana, made):
    made(ana, kind, content=content, expect=400)


def test_signs_that_the_database_cannot_store_are_left_out(ana, client_for, file_store):
    raw = json.dumps({"kind": "document", "title": "A", "content": doc("a\x00b\ud800c")})
    client = client_for(ana)
    response = client.post("/api/artifacts", raw, content_type="application/json")
    assert text_of(response.json()["content"]) == ["abc"]
    for broken in ("[" * 100_000, '{"kind": NaN}', "{"):
        response = client.post("/api/artifacts", broken, content_type="application/json")
        assert response.status_code == 400


def test_a_very_large_content_is_refused(ana, made, settings):
    settings.MAX_ARTIFACT_MB = 1
    made(ana, content=doc("a" * 1_100_000), expect=400)


def test_members_of_a_project_see_and_change_it_by_their_level(
    ana, ben, client_for, made, make_project, join
):
    project = make_project(ana)
    artifact = made(ana, project=project)
    url = f"/api/artifacts/{artifact['id']}"
    reader = client_for(ben)
    assert reader.get(url).status_code == 404
    join(ana, project, grant("user", "view", user=ben))
    assert reader.get(url).json()["can_edit"] is False
    assert reader.get(f"/api/artifacts?project={project}").json()["count"] == 1
    save(reader, dict(artifact), doc("x"), expect=403)
    for method, path, body in (
        ("patch", "", {"title": "x"}),
        ("delete", "", None),
        ("post", "/versions", {"name": "x"}),
        ("post", "/versions/1/restore", {"revision": 1}),
        ("post", "/comments", {"text": "x"}),
        ("post", "/assist", {"action": "custom", "instruction": "x"}),
    ):
        response = getattr(reader, method)(url + path, body, format="json")
        assert response.status_code == 403, (method, path)
    # A reader's copy is their own.
    copied = reader.post(f"{url}/copy").json()
    assert (copied["project"], copied["owner_name"]) == (None, "ben")
    join(ana, project, grant("user", "edit", user=ben))
    save(reader, artifact, doc("from Ben"))
    assert reader.patch(url, {"project": None}, format="json").status_code == 403
    actions = ProjectActivity.objects.filter(project=project).values_list("action", flat=True)
    assert {"artifact_added", "artifact_changed"} <= set(actions)
    client_for(ana).put(f"/api/projects/{project}/members", {"grants": []}, format="json")
    assert reader.get(url).status_code == 404


def test_pictures_are_checked_by_what_they_are(ana, client_for, made):
    client, artifact = client_for(ana), made(ana)
    url = f"/api/artifacts/{artifact['id']}/files"
    script = SimpleUploadedFile("a.png", b"<svg onload='alert(1)'>", content_type="image/png")
    assert client.post(url, {"file": script}, format="multipart").status_code == 400
    picture = SimpleUploadedFile("a.html", PNG, content_type="text/html")
    file = client.post(url, {"file": picture}, format="multipart").json()
    shown = client.get(f"{url}/{file['id']}")
    assert shown["Content-Type"] == "image/png"
    assert b"".join(shown.streaming_content) == PNG


def test_a_copy_has_pictures_of_its_own(ana, client_for, made):
    client, artifact = client_for(ana), made(ana)
    url = f"/api/artifacts/{artifact['id']}"
    upload = {"file": SimpleUploadedFile("a.png", PNG)}
    file = client.post(f"{url}/files", upload, format="multipart").json()["id"]
    content = contents.empty("document")
    content["doc"]["content"].append({"type": "image", "attrs": {"asset": file}})
    save(client, artifact, content)
    copied = client.post(f"{url}/copy").json()["id"]
    asset = Artifact.objects.get(pk=copied).content["doc"]["content"][1]["attrs"]["asset"]
    assert asset != file
    client.delete(url)
    later = timezone.now() + timedelta(days=1)
    jobs.purge(later, later)
    assert client.get(url).status_code == 404
    assert not store.artifact_dir(artifact["id"]).exists()
    # The copy is young enough to stay, because its row is there.
    assert client.get(f"/api/artifacts/{copied}/files/{asset}").status_code == 200


def test_comments_have_replies_and_can_be_resolved(ana, ben, client_for, made, make_project, join):
    project = make_project(ana)
    join(ana, project, grant("user", "edit", user=ben))
    artifact = made(ana, project=project)
    url = f"/api/artifacts/{artifact['id']}/comments"
    anchor = "0191d5a0-0000-7000-8000-000000000001"
    first = client_for(ana).post(url, {"text": "Why?", "anchor": anchor, "quote": "43"}).json()
    client_for(ben).post(url, {"text": "Because.", "parent": first["id"]})
    thread = client_for(ana).get(url).json()[0]
    assert [r["text"] for r in thread["replies"]] == ["Because."]
    assert (thread["anchor"], thread["is_mine"]) == (anchor, True)
    assert client_for(ben).patch(f"{url}/{first['id']}", {"text": "x"}).status_code == 403
    assert client_for(ben).patch(f"{url}/{first['id']}", {"resolved": True}).status_code == 200
    assert client_for(ben).delete(f"{url}/{first['id']}").status_code == 403
    assert client_for(ana).delete(f"{url}/{first['id']}").status_code == 204


# --- work in the background


@pytest.fixture
def work(client_for, engine, file_store, monkeypatch, django_capture_on_commit_callbacks):
    """Send a request that becomes a job, and give the job after the worker is done with it."""
    monkeypatch.setattr(studio.run, "delay", jobs.run)

    def to_document(markdown):
        blocks = [{"type": "paragraph", "content": [{"type": "text", "text": markdown}]}]
        return {"doc": {"type": "doc", "content": blocks}}

    monkeypatch.setattr(converter, "to_document", to_document)
    monkeypatch.setattr("artifacts.generate.to_document", to_document)

    def send(user, path, body, expect="done", form="json"):
        client = client_for(user)
        with django_capture_on_commit_callbacks(execute=True):
            response = client.post(f"/api/artifacts{path}", body, format=form)
        assert response.status_code == 202, response.content
        job = client.get(f"/api/studio/jobs/{response.json()['id']}").json()
        assert job["status"] == expect, job
        return job

    return send


def opened(client, job):
    return client.get(f"/api/artifacts/{job['result']['artifact']}").json()


def test_a_document_is_written_from_a_request(ana, client_for, work, engine, model):
    engine.answers = ["```markdown\n# The **bridge**\n\nIt is red.\n```"]
    body = {"kind": "document", "prompt": "About the bridge", "options": {"style": "memo"}}
    artifact = opened(client_for(ana), work(ana, "/generate", body))
    assert artifact["title"] == "The bridge"
    assert text_of(artifact["content"])[0].startswith("# The **bridge**")
    assert client_for(ana).get(f"/api/artifacts/{artifact['id']}/versions").json()[0]["by_ai"]
    assert "a memo" in engine.calls[-1][1]["messages"][0]["content"]
    assert ModelUsage.objects.get().tokens_out == 7
    assert AuditLog.objects.filter(action="artifacts.create", detail__by_ai=True).exists()


def test_a_long_document_is_written_in_sections(ana, client_for, work, engine, model):
    sections = [{"heading": h, "about": h} for h in ("One", "Two", "Three")]
    engine.answers = [
        {"title": "Long", "sections": sections},
        "## One\nFirst.",
        "Second.",
        "Third.",
    ]
    body = {"kind": "document", "prompt": "Bridge", "options": {"length": "long"}}
    text = text_of(opened(client_for(ana), work(ana, "/generate", body))["content"])[0]
    assert text == "# Long\n\n## One\n\nFirst.\n\n## Two\n\nSecond.\n\n## Three\n\nThird."


def test_a_document_from_sources_lists_them(ana, client_for, work, knowledge, upload, model):
    client = client_for(ana)
    mine = client.post("/api/knowledge/libraries", {"name": "Bridge"}).json()["id"]
    source = upload(client, mine, "bridge.txt", "# Costs\nThe bridge costs 41 million euros.")
    knowledge.answers = ["# Costs\n\nThe bridge costs 41 million euros [1]. It is blue [7]."]
    sources = {"documents": [source["id"]]}
    body = {"kind": "document", "prompt": "What does it cost?", "sources": sources}
    text = text_of(opened(client, work(ana, "/generate", body))["content"])[0]
    assert "41 million euros [1]. It is blue." in text
    assert text.endswith("## Sources\n\n1. bridge, Costs, page 1")


def test_sources_that_were_closed_in_the_meantime_are_not_read(
    ana, client_for, work, knowledge, upload, model
):
    client = client_for(ana)
    mine = client.post("/api/knowledge/libraries", {"name": "Bridge"}).json()["id"]
    source = upload(client, mine, "bridge.txt", "The bridge costs 41 million euros.")
    job = StudioJob.objects.create(
        user=ana,
        task="create",
        request={
            "kind": "document",
            "prompt": "Bridge",
            "options": {},
            "sources": {"libraries": [], "projects": [], "documents": [source["id"]]},
        },
    )
    Document.objects.update(deleted_at=timezone.now())
    jobs.run(job.pk)
    job.refresh_from_db()
    assert (job.status, "no longer have access" in job.error) == ("failed", True)
    assert not Artifact.objects.exists()


def test_slides_are_planned_and_then_written(ana, client_for, work, engine, model):
    chart = {
        "type": "line",
        "title": "Cost",
        "categories": ["2025", "2026"],
        "series": [{"name": "Plan", "values": [3, 4, 5]}],
    }
    plan = [("Bridge", "content"), ("Costs", "chart"), ("Nothing", "chart")]
    engine.answers = [
        {"title": "Bridge", "slides": [{"title": t, "layout": k, "about": t} for t, k in plan]},
        {"title": "Bridge", "body": ["Repair"], "notes": "Hello."},
        {"title": "Costs", "body": ["- Rising"], "chart": chart, "notes": ""},
        {"title": "Nothing", "body": ["x"], "chart": {}, "notes": ""},
    ]
    body = {"kind": "slides", "prompt": "Bridge", "options": {"count": 3, "theme": "night"}}
    content = opened(client_for(ana), work(ana, "/generate", body))["content"]
    assert content["theme"]["id"] == "night"
    assert [s["layout"] for s in content["slides"]] == ["title", "chart", "content"]
    elements = {e["type"]: e for e in content["slides"][1]["elements"] if e["slot"] != "title"}
    assert elements["text"]["text"] == "Rising"
    assert elements["chart"]["chart"]["series"][0]["values"] == [3, 4]
    schemas = [body["json_schema"] for _, body in engine.calls]
    assert "chart" in schemas[2]["properties"]


def test_text_that_is_too_long_for_its_box_gets_smaller():
    lines = ["A long point that goes on for more than one line of the slide " * 3] * 6
    body = slides.build({"layout": "content", "title": "T", "body": lines})["elements"][1]
    assert 14 <= body["size"] < 26


def test_a_spreadsheet_and_a_dashboard_with_its_figures(ana, client_for, work, engine, model):
    client = client_for(ana)
    rows = [["Part", "Cost"], ["Deck", 10], ["Pier", 30], ["Sum", "=SUM(B2:B3)"]]
    engine.answers = [{"title": "Costs", "sheets": [{"name": "Costs", "rows": rows}]}]
    sheet = opened(client, work(ana, "/generate", {"kind": "sheet", "prompt": "Costs"}))
    cells = sheet["content"]["workbook"]["sheets"]["sheet-1"]["cellData"]
    assert cells["3"]["1"] == {"f": "=SUM(B2:B3)"}
    widgets = [
        {"type": "stat", "title": "All", "value": "Cost", "measure": "sum"},
        {"type": "chart", "title": "By part", "chart": "bar", "group": "Part", "value": "Cost"},
    ]
    filled = [{"chart": "bar", "group": "Part", "measure": "sum"} | w for w in widgets]
    engine.answers = [{"title": "Costs", "widgets": filled, "filters": ["Part"]}]
    body = {"kind": "dashboard", "prompt": "Costs", "options": {"sheet": sheet["id"]}}
    content = opened(client, work(ana, "/generate", body))["content"]
    assert content["data"][0]["rows"][:2] == [["Deck", 10], ["Pier", 30]]
    assert content["filters"][0]["column"] == "Part"
    # The model is told figures that were computed, not only the rows.
    assert "sum 40" in engine.calls[-1][1]["messages"][1]["content"]
    exported = parts.dashboard_as_sheet(content, "Costs")
    figures = exported["workbook"]["sheets"]["sheet-1"]["cellData"]["1"]
    assert figures["1"]["v"] == 40
    assert exported["charts"][0]["sheet"] == "sheet-2"


@pytest.mark.parametrize(
    ("measure", "expected"), [("sum", 6), ("average", 3), ("count", 3), ("min", 2), ("max", 4)]
)
def test_measures(measure, expected):
    table = parts.data_table("T", ["A", "B"], [["x", 2], ["x", 4], ["y", "n/a"]])
    table["columns"][1]["type"] = "number"
    about = {"value": "B", "measure": measure}
    assert parts.measured(table["rows"], table, about) == expected


def test_data_that_looks_like_a_formula_stays_text():
    table = parts.data_table("T", ["A", "B"], [["=1+1", "1,200.5"], ["007", "3"]])
    assert table["rows"] == [["=1+1", 1200.5], ["007", 3.0]]
    book = parts.dashboard_as_sheet({"data": [table], "widgets": []}, "T")["workbook"]
    assert book["sheets"]["sheet-1"]["cellData"]["1"]["0"] == {"v": "=1+1", "t": 1}


def test_a_diagram_keeps_only_links_between_its_nodes(ana, client_for, work, engine, model):
    nodes = [{"id": n, "label": n, "shape": "box", "group": ""} for n in "ab"]
    links = [{"source": "a", "target": t, "label": ""} for t in "bca"]
    engine.answers = [{"title": "Flow", "nodes": nodes, "links": links}]
    body = {"kind": "whiteboard", "prompt": "Flow", "options": {"diagram": "process"}}
    graph = opened(client_for(ana), work(ana, "/generate", body))["content"]["diagram"]
    assert (len(graph["nodes"]), graph["style"]) == (2, "process")
    assert [link["target"] for link in graph["links"]] == ["b"]


def test_an_app_is_taken_out_of_the_answer(ana, client_for, work, engine, model):
    engine.answers = ["Here it is:\n```html\n<!DOCTYPE html><title>Timer</title>\n```\nEnjoy!"]
    artifact = opened(client_for(ana), work(ana, "/generate", {"kind": "app", "prompt": "Timer"}))
    assert artifact["title"] == "Timer"
    assert artifact["content"]["html"] == "<!DOCTYPE html><title>Timer</title>"


def test_quiz_questions_name_the_place_that_they_come_from(
    ana, ben, client_for, work, knowledge, upload, model, make_project, join
):
    client = client_for(ana)
    mine = client.post("/api/knowledge/libraries", {"name": "Bridge"}).json()["id"]
    source = upload(client, mine, "bridge.txt", "# Costs\nThe bridge costs 41 million euros.")
    question = {
        "text": "What does the bridge cost?",
        "right": "41 million euros",
        "wrong": ["12 million euros", "41 million euros", "90 million euros"],
        "explanation": "The bridge costs 41 million euros.",
        "difficulty": "easy",
        "source": 1,
    }
    knowledge.answers = [{"title": "Bridge", "questions": [question, question]}]
    sources = {"documents": [source["id"]]}
    body = {"kind": "quiz", "prompt": "Bridge", "sources": sources, "options": {"count": 2}}
    artifact = opened(client, work(ana, "/generate", body))
    (found,) = artifact["content"]["questions"]
    assert found["options"][found["answer"]] == "41 million euros"
    assert len(found["options"]) == 3
    assert (found["source"]["page"], found["source"]["is_weak"]) == (1, False)
    # Someone who cannot open the document sees the question, but not the quote.
    project = make_project(ana)
    join(ana, project, grant("user", "edit", user=ben))
    client.patch(f"/api/artifacts/{artifact['id']}", {"project": project}, format="json")
    other = client_for(ben)
    seen = other.get(f"/api/artifacts/{artifact['id']}").json()
    assert seen["content"]["questions"][0]["source"] == {"is_hidden": True}
    seen["content"]["questions"][0]["text"] = "How much?"
    save(other, seen, seen["content"])
    kept = client.get(f"/api/artifacts/{artifact['id']}").json()["content"]["questions"][0]
    assert (kept["text"], kept["source"]) == ("How much?", found["source"])


def test_an_unusable_answer_is_tried_twice(ana, work, engine, model):
    engine.answers = ["no json", "none either"]
    job = work(ana, "/generate", {"kind": "cards", "prompt": "Bridge"}, expect="failed")
    assert "usable answer" in job["error"]
    assert len(engine.calls) == 2


def test_help_with_a_text_changes_nothing_by_itself(ana, client_for, work, engine, made, model):
    artifact = made(ana)
    engine.answers = ["Better text."]
    body = {"action": "rewrite", "text": "Bad text."}
    job = work(ana, f"/{artifact['id']}/assist", body)
    assert job["result"] == {"markdown": "Better text."}
    url = f"/api/artifacts/{artifact['id']}"
    assert client_for(ana).get(url).json()["revision"] == 1
    for wrong in ({"action": "formula", "instruction": "x"}, {"action": "rewrite"}):
        assert client_for(ana).post(f"{url}/assist", wrong, format="json").status_code == 400


def test_a_formula_knows_the_table(ana, work, engine, made, model):
    artifact = made(ana, "sheet")
    engine.answers = [{"formula": "SUM(B2:B3)", "explanation": "Adds them."}]
    options = {"rows": [["Part", "Cost"], ["Deck", 10], ["Pier", 30]], "area": "A1:B3"}
    body = {"action": "formula", "instruction": "Add the costs", "options": options}
    job = work(ana, f"/{artifact['id']}/assist", body)
    assert job["result"]["formula"] == "=SUM(B2:B3)"
    assert "- Cost: number, 2 values, sum 40" in engine.calls[-1][1]["messages"][1]["content"]
    body["options"] = {"rows": "x"}
    assert "Select the cells" in work(ana, f"/{artifact['id']}/assist", body, "failed")["error"]


def test_cancelling_is_at_once_and_the_result_is_dropped(ana, client_for, work, engine, made):
    job = StudioJob.objects.create(user=ana, task="create", request={})
    url = f"/api/studio/jobs/{job.pk}"
    assert client_for(ana).post(f"{url}/cancel").json()["status"] == "cancelled"
    jobs.run(job.pk)
    assert client_for(ana).get(url).json()["status"] == "cancelled"
    running = StudioJob.objects.create(user=ana, task="create", request={}, status="running")
    jobs.cancel(running)
    jobs._finish(running, status="done", result={"artifact": "x"})
    running.refresh_from_db()
    assert (running.status, running.result) == ("cancelled", None)


def test_a_person_can_have_five_requests_at_once(ana, client_for, made, model):
    for _ in range(jobs.MAX_ACTIVE):
        StudioJob.objects.create(user=ana, task="create", request={})
    body = {"kind": "document", "prompt": "x"}
    assert client_for(ana).post("/api/artifacts/generate", body).status_code == 409


def test_work_that_was_interrupted_says_so(ana):
    old = timezone.now() - timedelta(minutes=5)
    job = StudioJob.objects.create(
        user=ana, task="create", request={}, status="running", heartbeat_at=old
    )
    studio.fail_lost()
    job.refresh_from_db()
    assert (job.status, job.error) == ("failed", "This was interrupted. Try again.")


def test_a_file_is_opened_with_its_pictures_and_comments(
    ana, client_for, work, monkeypatch, django_capture_on_commit_callbacks
):
    anchor = "0191d5a0-0000-7000-8000-000000000001"
    entries = [{"author": "Ben", "text": "Why?"}, {"author": "Ana", "text": "Because."}]

    def load(path, extension):
        assert (path.read_bytes(), extension) == (b"word", "docx")
        content = doc("Hello") | {"comments": [{"anchor": anchor, "entries": entries}]}
        picture = {"type": "image", "attrs": {"asset": "import-1"}}
        content["doc"]["content"] += [picture, copy.deepcopy(picture)]
        content["doc"]["content"][2]["attrs"]["asset"] = "import-2"
        return content, {"import-1": PNG, "import-2": b"<script>"}

    monkeypatch.setattr(converter, "load", load)
    client = client_for(ana)
    file = SimpleUploadedFile("Report.DOCX", b"word")
    job = work(ana, "/import", {"file": file}, form="multipart")
    artifact = opened(client, job)
    assert (artifact["title"], artifact["kind"]) == ("Report", "document")
    first, second = [n["attrs"]["asset"] for n in artifact["content"]["doc"]["content"][1:]]
    files = f"/api/artifacts/{artifact['id']}/files"
    assert client.get(f"{files}/{first}")["Content-Type"] == "image/png"
    assert second is None  # Not a picture.
    original = client.get(f"{files}/{artifact['original']}")
    assert original["Content-Disposition"] == 'attachment; filename="Report.DOCX"'
    thread = client.get(f"/api/artifacts/{artifact['id']}/comments").json()[0]
    assert (thread["author_name"], thread["replies"][0]["text"]) == ("Ben", "Because.")
    assert not store.names_in("imports")


def test_files_that_cannot_be_opened(ana, client_for, work, monkeypatch):
    def load(path, extension):
        raise ParseFailed("This file could not be read. It may be damaged.")

    monkeypatch.setattr(converter, "load", load)
    file = SimpleUploadedFile("a.docx", b"x")
    job = work(ana, "/import", {"file": file}, expect="failed", form="multipart")
    assert "damaged" in job["error"]
    wrong = {"file": SimpleUploadedFile("a.exe", b"x")}
    response = client_for(ana).post("/api/artifacts/import", wrong, format="multipart")
    assert response.status_code == 400


def test_a_file_is_made_and_downloaded_only_by_who_asked(
    ana, ben, client_for, work, made, monkeypatch
):
    sent = {}

    def export(content, *, to, files, **about):
        sent.update(about, content=content, files=list(files))
        store.write(to, SimpleUploadedFile("x", b"word"))

    monkeypatch.setattr(converter, "export", export)
    artifact = made(ana, content=doc("Hello"), title='Plan: "A/B"')
    job = work(ana, f"/{artifact['id']}/export", {"format": "docx"})
    assert (sent["kind"], sent["target"], sent["content"]["author"]) == ("document", "docx", "ana")
    response = client_for(ana).get(f"/api/studio/jobs/{job['id']}/file")
    assert b"".join(response.streaming_content) == b"word"
    assert "Plan_ _A_B_.docx" in response["Content-Disposition"]
    assert client_for(ben).get(f"/api/studio/jobs/{job['id']}/file").status_code == 404
    assert AuditLog.objects.filter(action="artifacts.export").count() == 1
    wrong = client_for(ana).post(f"/api/artifacts/{artifact['id']}/export", {"format": "pptx"})
    assert wrong.status_code == 400
    quiz = {"text": "2*3?", "options": ["5", "6"], "answer": 1, "explanation": "Multiply."}
    asked = made(ana, "quiz", content={"questions": [quiz]})
    work(ana, f"/{asked['id']}/export", {"format": "pdf"})
    assert sent["kind"] == "document"
    assert "2\\*3?" in text_of(sent["content"])[0]
    assert "1. B) 6" in text_of(sent["content"])[0]


def test_only_forgotten_files_are_purged(ana, client_for, made, file_store):
    artifact = Artifact.objects.get(pk=made(ana)["id"])
    service.add_file(artifact, SimpleUploadedFile("a", PNG), name="a", media_type="image/png")
    store.write(store.export_path("old"), SimpleUploadedFile("x", b"x"))
    studio.purge()
    assert store.names_in("exports") == ["old"]
    now = timezone.now()
    jobs.purge(now, now + timedelta(seconds=5))
    assert store.names_in("exports") == []
    assert ArtifactFile.objects.count() == len(store.names_in("artifacts")) == 1


def test_the_leaving_member_loses_the_artifacts(ana, ben, client_for, made, make_project, join):
    project = make_project(ana)
    join(ana, project, grant("user", "edit", user=ben))
    artifact = made(ben, project=project)
    client_for(ben).post(f"/api/projects/{project}/leave")
    assert client_for(ben).get(f"/api/artifacts/{artifact['id']}").status_code == 404
    assert client_for(ana).get(f"/api/artifacts/{artifact['id']}").status_code == 200
