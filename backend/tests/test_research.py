"""Research, analyses of whole documents, and workflows."""

import pytest

from agents import workflows
from agents.models import Approval, Run
from artifacts import converter
from artifacts.models import Artifact
from audit.models import AuditLog
from knowledge.models import Document, KnowledgeLibrary, RetrievalSettings

from .test_agents import FINISH, act, decide, work, work_with
from .test_artifacts import doc
from .test_knowledge import LEAVE, ana, ben, commit, grant, library
from .test_projects import join, make_project

__all__ = ["ana", "ben", "commit", "join", "library", "make_project", "work"]

OTHER = """# Leave
Employees receive thirty vacation days each year."""


@pytest.fixture(autouse=True)
def setup(monkeypatch, agents, model, knowledge):
    texts = []

    def to_document(text):
        texts.append(text)
        return doc(*text.split("\n"))

    monkeypatch.setattr(converter, "to_document", to_document)
    RetrievalSettings.objects.update_or_create(pk=1, defaults={"expand_queries": False})
    return texts


@pytest.fixture
def documents(ana, client_for, library, upload):
    client = client_for(ana)
    return [upload(client, library, f"{n}.txt", t)["id"] for n, t in (("a", LEAVE), ("b", OTHER))]


@pytest.fixture
def post(client_for, commit):
    def send(user, path, body, expect=201):
        return commit(client_for(user).post, f"/api/{path}", body, expect=expect).json()

    return send


def finished(run_id):
    run = Run.objects.get(pk=run_id)
    assert (run.status, run.error) == ("done", "")
    return run


PLAN = {"questions": ["How many vacation days each year?", "Who books hotels for travel?"]}
FOUND = [
    "Hotels are booked through the travel desk [{hotel}].",
    "Employees receive twenty five vacation days each year [1].",
]
SECTIONS = [f"Employees receive twenty five vacation days each year [1]. {n}" for n in range(7)]


def test_a_research_from_the_question_to_the_report(ana, documents, post, client_for, work, setup):
    asked = {"question": "What are the rules for leave?", "depth": "quick"}
    run = post(ana, "research", asked)
    work_with(work, PLAN)
    shown = client_for(ana).get(f"/api/runs/{run['id']}").json()
    assert (shown["status"], shown["waiting_for"]) == ("waiting", "plan")
    assert shown["questions"] == PLAN["questions"]
    path = f"/api/runs/{run['id']}/plan"
    questions = [*PLAN["questions"], "What about the moon base?"]
    assert client_for(ana).post(path, {"questions": questions}).status_code == 200
    assert client_for(ana).post(path, {"questions": questions}).status_code == 409
    nothing = "I could not verify this from the selected sources."
    gaps = {
        "contradictions": ["25 or 30 days [1][2]", "no place"],
        "gaps": ["Pay"],
        "questions": [],
    }
    work_with(
        work,
        nothing,  # The newest part is worked on first here.
        "Hotels are booked through the travel desk [1].",
        "Employees receive twenty five vacation days each year [1].",
        gaps,
        {"title": "Rules for leave"},
        *SECTIONS,
    )
    done = finished(run["id"])
    assert done.artifact.title == "Rules for leave"
    report = setup[-1]
    for heading in (
        "Executive summary",
        "Background",
        "Key findings",
        "Evidence",
        "Comparisons",
        "Identified gaps",
        "Conclusions",
        "Recommendations",
        "References",
    ):
        assert f"\n## {heading}\n" in report, heading
    assert "- Pay" in report
    assert "The sources do not answer: What about the moon base?" in report
    shown = client_for(ana).get(f"/api/runs/{run['id']}").json()
    assert shown["contradictions"] == ["25 or 30 days [1][2]"]
    levels = {part["title"]: part["confidence"] for part in shown["parts"]}
    assert levels["What about the moon base?"] == "none"
    assert levels["How many vacation days each year?"] in {"medium", "high"}
    made = post(ana, f"runs/{run['id']}/notebook", {"name": "Leave sources"})
    assert made["documents"] >= 1
    copies = Document.objects.filter(library=made["library"], current_version__isnull=False)
    assert copies.count() == made["documents"]


def test_internal_and_imported_material_stay_apart(
    ana, documents, post, client_for, work, make_user
):
    admin = make_user("root", "admin")
    library = KnowledgeLibrary.objects.get(name="Policies")
    path = f"/api/admin/libraries/{library.pk}"
    assert client_for(admin).patch(path, {"is_imported": True}).status_code == 200
    assert AuditLog.objects.filter(action="libraries.set_imported").exists()
    run = post(ana, "research", {"question": "Leave?", "mode": "internal"})
    work()
    assert "None of the chosen documents" in Run.objects.get(pk=run["id"]).error
    run = post(ana, "research", {"question": "Leave?", "mode": "imported"})
    work_with(work, PLAN)
    assert Run.objects.get(pk=run["id"]).waiting_for == "plan"


def test_a_research_finds_nothing_of_others(ana, ben, documents, post, work):
    run = post(ben, "research", {"question": "Vacation?"})
    work()
    assert Run.objects.get(pk=run["id"]).status == "failed"
    body = {"question": "Vacation?"}
    body["sources"] = {"libraries": [], "documents": documents, "projects": []}
    post(ben, "research", body, expect=400)


def test_a_document_that_was_closed_drops_out_of_the_report(
    ana, ben, documents, library, commit, client_for, post, work, setup
):
    path = f"/api/knowledge/libraries/{library}/access"
    commit(client_for(ana).put, path, {"grants": [grant()]})
    run = post(ben, "research", {"question": "Vacation?", "depth": "quick", "review_plan": False})
    work_with(work, {"questions": ["How many vacation days each year?", "Who books hotels?"]})
    commit(client_for(ana).put, path, {"grants": []})
    report = Run.objects.get(pk=run["id"])
    assert "[1]" not in (report.result or "")
    assert not Artifact.objects.filter(owner=ben).exists()


# --- analyses


def analyze(post, user, kind, documents, **more):
    return post(user, "analyses", {"analysis": kind, "documents": documents} | more)


def test_every_section_is_read_and_each_row_has_a_place(ana, documents, post, work, setup):
    run = analyze(post, ana, "timeline", documents)
    rows = [
        {"date": "2026-05", "event": "Receipts handed in within thirty days", "passage": 3},
        {"date": "2026-01", "event": "Employees receive vacation days", "passage": 1},
        {"date": "2026-01", "event": "", "passage": 1},
    ]
    other = [{"date": "2025", "event": "Employees receive thirty vacation days", "passage": 99}]
    work_with(work, {"rows": rows}, {"rows": other}, "Three events [1].")
    done = finished(run["id"])
    lines = [line for line in setup[-1].splitlines() if line.startswith("| 20")]
    assert [line.split(" | ")[0] for line in lines] == ["| 2025", "| 2026-01", "| 2026-05"]
    assert "## Sources" in setup[-1]
    assert done.artifact.title == "Timeline: a, b"


def test_contradictions_name_both_places(ana, documents, post, work, setup):
    run = analyze(post, ana, "contradictions", documents)
    first = {"point": "Vacation", "statement": "Employees receive twenty five days", "passage": 1}
    second = {"point": "Vacation", "statement": "Employees receive thirty days", "passage": 4}
    pairs = [
        {"first": 1, "second": 2, "difference": "25 or 30 days"},
        {"first": 1, "second": 9, "difference": "made up"},
    ]
    work_with(work, {"rows": [first]}, {"rows": [second]}, {"pairs": pairs})
    finished(run["id"])
    assert "| 25 or 30 days | Employees receive twenty five days" in setup[-1]
    assert "made up" not in setup[-1]


def test_requirements_without_a_place_do_not_count_as_met(ana, documents, post, work, setup):
    post(ana, "analyses", {"analysis": "requirements", "documents": documents[:1]}, expect=400)
    run = analyze(post, ana, "requirements", documents)
    wanted = [
        {"requirement": "Employees receive vacation days each year", "passage": 1},
        {"requirement": "Vacation days are thirty", "passage": 1},
    ]
    work_with(
        work,
        {"rows": wanted},
        {"state": "met", "why": "They do", "passage": 4},
        {"state": "met", "why": "Surely", "passage": 77},
    )
    finished(run["id"])
    assert "2 requirements: 1 met, 1 not found." in setup[-1]


def test_a_restart_does_not_read_again(ana, documents, post, work, setup, knowledge):
    run = analyze(post, ana, "topics", documents)
    row = {"topic": "Leave", "about": "Days", "passage": 1}
    Run.objects.filter(pk=run["id"]).update(
        state={"rows": [row | {"document": "a"}], "read": 1}, status="queued"
    )
    before = len(knowledge.calls)
    work_with(work, {"rows": []}, "Leave [1].")
    finished(run["id"])
    written = [path for path, _ in knowledge.calls[before:] if path == "/v1/generate"]
    assert len(written) == 2


@pytest.mark.parametrize(
    ("kind", "answers"),
    [
        ("classification", [{"type": "policy", "subject": "Leave", "why": "It sets rules"}]),
        (
            "missing",
            [
                {"rows": [{"topic": "Leave", "passage": 1}]},
                {"rows": [{"missing": "Sick pay", "why": "Common", "importance": "high"}]},
            ],
        ),
        ("risks", [{"rows": []}]),
    ],
)
def test_other_analyses(kind, answers, ana, documents, post, work, setup):
    run = analyze(post, ana, kind, documents[:1])
    work_with(work, *answers)
    finished(run["id"])
    words = {"classification": "policy", "missing": "Sick pay", "risks": "Nothing of this kind"}
    assert words[kind] in setup[-1]


# --- workflows


def node(pk, kind, **data):
    return {"id": pk, "type": kind, "position": {"x": 0, "y": 0}, "data": data}


def arrow(source, target, branch=""):
    return {"source": source, "target": target, "branch": branch}


START = node("start", "input", fields=[{"name": "topic", "label": "Topic"}])


def graph_with(*nodes, edges):
    return {"nodes": [START, *nodes], "edges": edges}


GRAPH = graph_with(
    node("draft", "agent", title="Draft", task="Write about {{topic}}"),
    node("facts", "agent", title="Facts", task="Facts on {{topic}}"),
    node("check", "condition", title="Short?", text="{{draft}}", test="contains", value="bees"),
    node("sure", "approval", title="Sure?", question="Publish this?", show="{{draft}}"),
    node("no", "output", title="No", text="Nothing about {{topic}}"),
    node("end", "output", title="Text", text="{{draft}}\n{{facts}}", save=True),
    edges=[
        arrow("start", "draft"),
        arrow("start", "facts"),
        arrow("draft", "check"),
        arrow("check", "sure", "yes"),
        arrow("check", "no", "no"),
        arrow("sure", "end"),
        arrow("facts", "check"),
    ],
)


@pytest.fixture
def workflow(post, ana):
    return post(ana, "workflows", {"name": "Letter", "graph": GRAPH})


def test_a_workflow_runs_in_parallel_and_waits_for_approval(
    ana, workflow, post, client_for, work, setup
):
    run = post(ana, f"workflows/{workflow['id']}/runs", {"values": {"topic": "bees"}})
    work_with(
        work,
        {"agent": "general"},
        FINISH,
        "Bees make honey.",
        {"agent": "general"},
        FINISH,
        "About bees.",
    )
    row = Run.objects.get(pk=run["id"])
    assert (row.status, row.waiting_for) == ("waiting", "approval")
    assert {p.goal for p in row.parts.all()} == {"Write about bees", "Facts on bees"}
    shown = client_for(ana).get(f"/api/runs/{run['id']}").json()
    states = {name: about["status"] for name, about in shown["nodes"].items()}
    assert states == {
        "start": "done",
        "draft": "done",
        "facts": "done",
        "check": "done",
        "no": "skipped",
        "sure": "active",
    }
    assert Approval.objects.get().preview in {"About bees.", "Bees make honey."}
    decide(client_for(ana), row)
    work()
    done = finished(run["id"])
    assert set(done.result.split("\n")) == {"About bees.", "Bees make honey."}
    assert done.artifact.title == "Text"
    assert done.parts.count() == 2


def test_the_other_branch(ana, workflow, post, client_for, work):
    run = post(ana, f"workflows/{workflow['id']}/runs", {"values": {"topic": "ants"}})
    work_with(work, *[{"agent": "general"}, FINISH, "About ants."] * 2)
    done = finished(run["id"])
    assert (done.result, done.artifact) == ("Nothing about ants", None)


def test_a_no_ends_the_workflow_and_can_be_asked_again(ana, workflow, post, client_for, work):
    run = post(ana, f"workflows/{workflow['id']}/runs", {"values": {"topic": "bees"}})
    work_with(work, *[{"agent": "general"}, FINISH, "About bees."] * 2)
    row = Run.objects.get(pk=run["id"])
    decide(client_for(ana), row, approve=False)
    work()
    row.refresh_from_db()
    assert (row.status, row.error) == ("failed", "You did not approve the step “Sure?”.")
    assert not Artifact.objects.exists()
    assert client_for(ana).post(f"/api/runs/{run['id']}/retry").status_code == 200
    work()
    decide(client_for(ana), row)
    work()
    assert finished(run["id"]).parts.count() == 2  # Nothing was written a second time.


ONE = node("one", "agent", title="One", task="Do {{topic}}")
TWO = node("two", "agent", title="Two", task="Do {{one}}")


@pytest.mark.parametrize(
    ("graph", "words"),
    [
        ({"nodes": [], "edges": []}, "at least one step"),
        ({"nodes": [ONE], "edges": []}, "exactly one start"),
        (graph_with(ONE, edges=[]), "No arrow leads to “One”"),
        (graph_with(ONE, edges=[arrow("start", "gone")]), "leads nowhere"),
        (
            graph_with(ONE, TWO, edges=[arrow("one", "two"), arrow("two", "one")]),
            "in a circle",
        ),
        (graph_with(ONE, TWO, edges=[arrow("start", "one"), arrow("start", "two")]), "{{one}}"),
        (graph_with(node("A b", "agent", task="x"), edges=[]), "name of a step"),
        (graph_with(node("a", "shell", task="x"), edges=[]), "unknown kind"),
        (graph_with(node("a", "agent", task=" "), edges=[]), "no task"),
        (graph_with(node("a", "agent", task="x", agent="1"), edges=[]), "no such agent"),
        (graph_with(node("topic", "agent", task="x"), edges=[arrow("start", "topic")]), "field"),
    ],
)
def test_a_workflow_that_could_not_run_is_not_saved(graph, words, ana, post):
    answer = post(ana, "workflows", {"name": "Bad", "graph": graph}, expect=400)
    assert words in answer["detail"]


def test_workflows_belong_to_people_or_projects(
    ana, ben, workflow, post, client_for, make_project, join
):
    path = f"/api/workflows/{workflow['id']}"
    assert client_for(ben).get(path).status_code == 404
    project = make_project(ana)
    body = {"name": "Letter", "graph": GRAPH, "project": project}
    assert client_for(ana).put(path, body | {"revision": 9}).status_code == 409
    assert client_for(ana).put(path, body | {"revision": 1}).status_code == 200
    join(ana, project, grant("user", user=ben))
    assert client_for(ben).get(path).json()["can_edit"] is False
    assert client_for(ben).put(path, body | {"revision": 2}).status_code == 403
    assert client_for(ben).delete(path).status_code == 403
    # Its result would go into the project, where this person may only read.
    started = client_for(ben).post(f"{path}/runs", {"values": {"topic": "x"}})
    assert started.status_code == 403
    assert client_for(ana).delete(path).status_code == 204


def test_the_order_of_steps():
    edges = [arrow("a", "b"), arrow("b", "c"), arrow("a", "c")]
    assert workflows._order(["c", "b", "a"], edges) == ["a", "b", "c"]


def test_steps_of_a_skill_are_bound_by_it(ana, post, work, agents):
    from skills.models import Skill

    skill = Skill.objects.get(name="summarize-document")
    writer = node("one", "agent", title="One", task="Do it", skill=str(skill.pk))
    body = {"name": "Skills", "graph": graph_with(writer, edges=[arrow("start", "one")])}
    made = post(ana, "workflows", body)
    run = post(ana, f"workflows/{made['id']}/runs", {"values": {}})
    work_with(work, act("calculate", expression="1+1"), FINISH, "Short.")
    done = finished(run["id"])
    assert done.result == "Short."
    assert done.parts.get().steps.get().status == "refused"
