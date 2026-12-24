"""What the pages for research, analyses and workflows start and change."""

from django.core.files import File
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from access.models import AccessGrant
from audit.service import record
from chat.models import Citation
from chat.reasoning import recommend_level
from chat.service import check_sources, choose_model
from core.exceptions import Conflict
from knowledge import files as document_files
from knowledge import service as knowledge
from knowledge.models import Document, KnowledgeLibrary
from projects.service import require

from . import analysis, engine, evidence, workflows
from .models import Run, Workflow

Level = AccessGrant.Level


def _shared(asked) -> dict:
    """What every kind of run has. A run in a project puts its result there."""
    return {
        "project": asked["project"],
        "model": choose_model(asked["model"], asked["project"]),
    }


def _level(asked, text: str) -> str:
    level = asked["reasoning_level"]
    return recommend_level(text) if level == "auto" else level


def _may_write(user, project):
    if "knowledge.read" not in user.permission_codes:
        raise PermissionDenied("Your account cannot use documents.")
    if "artifacts.use" not in user.permission_codes:
        raise PermissionDenied("Your account cannot make documents.")
    if project is not None:
        require(user, project, Level.EDIT)


def start_research(request, asked) -> Run:
    user, project = request.user, asked["project"]
    _may_write(user, project)
    return engine.start(
        user,
        request=request,
        kind=Run.Kind.RESEARCH,
        title=asked["question"],
        goal=asked["question"],
        sources=check_sources(user, asked["sources"], project),
        options={
            "mode": asked["mode"],
            "depth": asked["depth"],
            "review_plan": asked["review_plan"],
            "reasoning_level": _level(asked, asked["question"]),
        },
        **_shared(asked),
    )


def start_analysis(request, asked) -> Run:
    user, project = request.user, asked["project"]
    _may_write(user, project)
    documents = {"documents": asked["documents"], "libraries": [], "projects": []}
    sources = check_sources(user, documents, project)
    kind = analysis.ANALYSES[asked["analysis"]]
    if asked["analysis"] == "requirements" and len(asked["documents"]) < 2:
        text = "Choose the document with the requirements first, then those to check."
        raise ValidationError({"documents": [text]})
    return engine.start(
        user,
        request=request,
        kind=Run.Kind.ANALYSIS,
        title=kind.title,
        goal=asked["wish"] or kind.title,
        sources=sources,
        options={
            "analysis": asked["analysis"],
            "documents": sources["documents"],
            "has_wish": bool(asked["wish"].strip()),
            "reasoning_level": _level(asked, asked["wish"]),
        },
        **_shared(asked),
    )


def make_notebook(request, run, name: str) -> tuple[KnowledgeLibrary, int]:
    """A library with copies of the documents that the run has cited or read."""
    user = request.user
    if "knowledge.use" not in user.permission_codes:
        raise PermissionDenied("Your account cannot make libraries.")
    numbers = evidence.passages_of(run)
    wanted = {passage.document.pk for passage in numbers.values()}
    if run.message_id:
        cited = Citation.objects.filter(message=run.message_id).values_list("document", flat=True)
        wanted = {pk for pk in cited if pk} or wanted
    documents = list(
        Document.objects.visible_to(user)
        .filter(pk__in=wanted, current_version__isnull=False)
        .select_related("current_version")
    )
    if not documents:
        raise Conflict("There are no sources that you can still open.")
    if run.project is not None:
        require(user, run.project, Level.EDIT)
    with transaction.atomic():
        library = KnowledgeLibrary.objects.create(
            name=name,
            description=f"Sources of “{run.title[:200]}”",
            owner=user,
            project=run.project,
        )
        detail = {"name": name, "from_run": str(run.pk)}
        record("knowledge.create_library", request=request, target=library, detail=detail)
        for document in documents:
            version = document.current_version
            with document_files.original_path(version).open("rb") as source:
                copy = knowledge.add_document(
                    request, library, File(source, name=version.file_name), document.tags
                )
            Document.objects.filter(pk=copy.pk).update(title=document.title)
    return library, len(documents)


# --- workflows


@transaction.atomic
def save_workflow(request, workflow: Workflow | None, asked) -> Workflow:
    user, project = request.user, asked["project"]
    graph = workflows.check(user, asked["graph"])
    if project is not None:
        require(user, project, Level.EDIT)
    if workflow is None:
        workflow = Workflow(owner=user)
        action = "workflows.create"
    else:
        workflow = Workflow.objects.select_for_update(of=("self",)).get(pk=workflow.pk)
        _require_edit(user, workflow)
        if asked.get("revision") != workflow.revision:
            raise Conflict("Someone else changed this in the meantime. Open it again first.")
        if project != workflow.project and workflow.owner_id != user.pk:
            raise PermissionDenied("Only its owner can move this.")
        workflow.revision += 1
        action = "workflows.change"
    workflow.name, workflow.description = asked["name"], asked["description"]
    workflow.project, workflow.graph = project, graph
    workflow.save()
    detail = {"name": workflow.name, "revision": workflow.revision}
    record(action, request=request, target=workflow, detail=detail)
    return workflow


def _require_edit(user, workflow):
    if not Workflow.objects.visible_to(user, Level.EDIT).filter(pk=workflow.pk).exists():
        raise PermissionDenied("You can run this workflow, but not change it.")


@transaction.atomic
def delete_workflow(request, workflow):
    _require_edit(request.user, workflow)
    workflow.deleted_at = timezone.now()
    workflow.save(update_fields=["deleted_at", "updated_at"])
    record("workflows.delete", request=request, target=workflow, detail={"name": workflow.name})


def start_workflow(request, workflow, asked) -> Run:
    """The run keeps the graph as it is now. Later changes do not reach it."""
    user, project = request.user, workflow.project
    start = next(node for node in workflow.graph["nodes"] if node["type"] == "input")
    fields = [field["name"] for field in start["data"]["fields"]]
    if unknown := set(asked["values"]) - set(fields):
        raise ValidationError({"values": [f"There is no field “{unknown.pop()}”."]})
    values = {name: asked["values"].get(name, "") for name in fields}
    if any(n["type"] == "output" and n["data"]["save"] for n in workflow.graph["nodes"]):
        _may_write(user, project)
    # The skills and agents may have gone since the workflow was saved, or be closed to others.
    workflows.check(user, workflow.graph)
    return engine.start(
        user,
        request=request,
        kind=Run.Kind.WORKFLOW,
        title=workflow.name,
        goal=workflow.description or workflow.name,
        workflow=workflow,
        project=project,
        sources=check_sources(user, asked["sources"], project),
        model=choose_model(asked["model"], project),
        options={"graph": workflow.graph, "values": values},
    )
