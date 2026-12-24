"""What an agent can do. Nothing here is called directly: broker.py decides whether it may run.

Each tool works through the same functions as the pages, with the rights of the person whose run
it is. A tool says how much it changes:

    READ     looks at something, or runs in the sandbox where it can reach nothing
    CREATE   adds something that only this person sees. In a project others see it, so it asks
    CHANGE   changes or deletes what was there before. It always asks
"""

import ast
import csv
import io
import math
import operator
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum

from django.conf import settings
from django.db.models import Q

from access.models import AccessGrant
from artifacts import converter, generate, parts
from artifacts import material as materials
from artifacts import service as artifact_service
from artifacts.models import Artifact
from artifacts.plain import text_of
from artifacts.writer import TEXT, choice, rows, shape
from core.acting import ActingFor
from knowledge import retrieval
from memory import service as notes
from skills import service as skill_service
from skills import store as skill_store
from skills.models import Skill, SkillExecution

from . import evidence, sandbox
from .models import Agent, Run

Level = AccessGrant.Level
Kind = Artifact.Kind


class Effect(Enum):
    READ = "read"
    CREATE = "create"
    CHANGE = "change"


class ToolError(Exception):
    """The model reads this, and can try something else."""


@dataclass
class Result:
    text: str
    data: dict = field(default_factory=dict)


@dataclass
class Use:
    """One use of a tool: for which run, and with a writer in case it needs the model."""

    run: Run
    writer: object
    step: object = None

    @property
    def user(self):
        return self.run.user

    @property
    def tokens(self) -> int:
        """The most that one answer of a tool may take of what the model can read."""
        return min(settings.SOURCE_TOKENS, max(400, self.run.model.context_tokens // 5))

    def shorten(self, text: str) -> str:
        most = self.tokens * 3
        if len(text) <= most:
            return text
        return f"{text[:most]}\n(shortened: {len(text) - most} more characters)"


@dataclass(frozen=True)
class Tool:
    name: str
    title: str  # What the person reads.
    description: str  # What the model reads.
    schema: dict
    run: Callable[[Use, dict], Result]
    effect: Effect = Effect.READ
    needs: tuple[str, ...] = ()
    # Completes the arguments before anybody is asked, such as with the state that is changed.
    prepare: Callable[[Use, dict], dict] | None = None
    # The question for the person, and what would be written.
    ask: Callable[[Use, dict], tuple[str, str]] | None = None


TOOLS: dict[str, Tool] = {}


def tool(name, title, description, schema, **about):
    def add(run):
        TOOLS[name] = Tool(name, title, description, schema, run, **about)
        return run

    return add


ID = {"type": "string", "maxLength": 40}
LINE = {"type": "string", "maxLength": 200}


# --- documents


def sources_of(run) -> retrieval.Sources:
    return retrieval.choose(run.user, **(run.sources or {}), inside=run.project)


def _with_evidence(use, passages) -> Result:
    numbers = evidence.keep(use.run, passages)
    documents = {str(p.document.pk): p.document.title for p in passages}
    return Result(
        evidence.shown(passages, numbers),
        {
            "documents": [{"id": pk, "title": title} for pk, title in documents.items()],
            "numbers": numbers,
        },
    )


@tool(
    "search_documents",
    "Search documents",
    "Find passages about something in the user's documents. Ask for one thing at a time, in a "
    "full sentence.",
    shape(query={"type": "string", "maxLength": 400}),
    needs=("knowledge.read",),
)
def _search(use, asked) -> Result:
    hits = retrieval.search(use.user, [asked["query"]], sources_of(use.run))
    passages = retrieval.passages_from(hits, use.tokens)
    if not passages:
        return Result("Nothing was found. Try other words, or say that it is not there.")
    return _with_evidence(use, passages)


@tool(
    "list_documents",
    "List documents",
    "See which documents there are. Give a part of a title, or an empty text for all of them.",
    shape(title=LINE),
    needs=("knowledge.read",),
)
def _list_documents(use, asked) -> Result:
    found = retrieval.readable_documents(use.user, sources_of(use.run))
    if words := asked["title"].strip():
        found = found.filter(title__icontains=words)
    count, found = found.count(), list(found.select_related("library")[:40])
    lines = [f"- {d.pk}: {_line(d.title)} (library {_line(d.library.name)})" for d in found]
    more = f"\nThere are {count - len(found)} more." if count > len(found) else ""
    return Result(("\n".join(lines) + more) or "There are no such documents.", {"count": count})


@tool(
    "read_document",
    "Read a document",
    "Read a document from its beginning. Give its id from list_documents and the part to read, "
    "starting with 1.",
    shape(document=ID, part={"type": "integer", "minimum": 1, "maximum": 500}),
    needs=("knowledge.read",),
)
def _read_document(use, asked) -> Result:
    found = retrieval.readable_documents(use.user, sources_of(use.run))
    document = found.filter(pk=_uuid(asked["document"])).first()
    if document is None:
        raise ToolError("There is no such document. Use an id from list_documents.")
    pages, page, left = [], [], use.tokens
    for passage in retrieval.sections_of(document):
        if page and passage.tokens > left:
            pages.append(page)
            page, left = [], use.tokens
        page.append(passage)
        left -= passage.tokens
    pages += [page] if page else []
    if asked["part"] > len(pages):
        raise ToolError(f"This document has only {len(pages)} parts.")
    result = _with_evidence(use, pages[asked["part"] - 1])
    result.text += f"\n\n(part {asked['part']} of {len(pages)})"
    return result


def _uuid(text: str):
    try:
        return uuid.UUID(text.strip())
    except ValueError as error:
        raise ToolError("This is not an id. Ids look like 0199a3f2-….") from error


def _is_uuid(text: str) -> bool:
    try:
        uuid.UUID(text)
    except ValueError:
        return False
    return True


def _line(text: str) -> str:
    return " ".join(str(text).split())


# --- artifacts


def _artifact(use, pk, level=Level.VIEW) -> Artifact:
    found = Artifact.objects.visible_to(use.user, level).filter(_place(use.run), pk=_uuid(pk))
    artifact = found.first()
    if artifact is None:
        raise ToolError("There is no such artifact, or it cannot be changed. Use find_artifacts.")
    return artifact


def _place(run):
    """In a project nothing of another project, and outside of projects only one's own."""
    mine = Q(project=None, owner=run.user)
    return mine | Q(project=run.project) if run.project_id else mine


@tool(
    "find_artifacts",
    "Look for artifacts",
    "Find what the user made before: documents, presentations, spreadsheets and more. Give a "
    "part of the title, or an empty text for the newest ones.",
    shape(title=LINE),
    needs=("artifacts.read",),
)
def _find_artifacts(use, asked) -> Result:
    found = Artifact.objects.visible_to(use.user).filter(_place(use.run)).defer("content")
    if words := asked["title"].strip():
        found = found.filter(title__icontains=words)
    lines = [f"- {a.pk}: {_line(a.title)} ({a.get_kind_display()})" for a in found[:30]]
    return Result("\n".join(lines) or "There are no such artifacts.")


@tool(
    "read_artifact",
    "Read an artifact",
    "Read the text of an artifact. Give its id from find_artifacts.",
    shape(artifact=ID),
    needs=("artifacts.read",),
)
def _read_artifact(use, asked) -> Result:
    artifact = _artifact(use, asked["artifact"])
    text = text_of(artifact.kind, artifact.content) or "(empty)"
    return Result(f"{artifact.title}\n\n{use.shorten(text)}", _shown(artifact))


def _shown(artifact) -> dict:
    about = {"id": str(artifact.pk), "title": artifact.title, "kind": artifact.kind}
    return {"artifact": about}


@tool(
    "write_document",
    "Write a document",
    "Save a text as a document that the user can edit and download as a Word file. Write the "
    "complete text in Markdown. Keep the numbers of the passages that you used, like [1].",
    shape(title=LINE, text=TEXT),
    effect=Effect.CREATE,
    needs=("artifacts.use",),
    ask=lambda use, asked: (
        f"Add the document “{_line(asked['title'])}” to the project “{use.run.project.name}”?",
        asked["text"],
    ),
)
def _write_document(use, asked) -> Result:
    text = materials.with_sources(*evidence.check(use.run, asked["text"]))
    if not text.strip():
        raise ToolError("The text is empty.")
    content = converter.to_document(text)
    return _created(use, Kind.DOCUMENT, asked["title"], content)


def _created(use, kind, title, content) -> Result:
    artifact = artifact_service.create(
        use.user,
        kind=kind,
        title=_line(title) or "Untitled",
        content=content,
        project=use.run.project,
        by_ai=True,
    )
    text = f"Saved as “{artifact.title}”, id {artifact.pk}. The user sees a link to it."
    return Result(text, _shown(artifact))


_MADE = {
    "document": "document",
    "presentation": "slides",
    "spreadsheet": "sheet",
    "diagram": "whiteboard",
    "dashboard": "dashboard",
    "flashcards": "cards",
    "quiz": "quiz",
}


@tool(
    "make_artifact",
    "Make an artifact",
    "Let a writer make something that the user can edit: a long document, a presentation, a "
    "spreadsheet, a diagram, a dashboard, flashcards or a quiz. Describe in full what has to be "
    "in it. The writer knows the passages that you have found, but not this conversation.",
    shape(kind=choice(*_MADE), request={"type": "string", "maxLength": 8000}),
    effect=Effect.CREATE,
    needs=("artifacts.use",),
    ask=lambda use, asked: (
        f"Make a {asked['kind']} and add it to the project “{use.run.project.name}”?",
        asked["request"],
    ),
)
def _make_artifact(use, asked) -> Result:
    kind = _MADE[asked["kind"]]
    passages, left = [], int(use.run.model.context_tokens * 0.5)
    for passage in evidence.passages_of(use.run).values():
        left -= passage.tokens
        if left > 0:
            passages.append(passage)
    material = materials.Material(passages, use.user)
    title, content = generate.make(use.writer, kind, asked["request"], {}, material)
    return _created(use, kind, title, content)


def _with_revision(use, asked) -> dict:
    """The approval counts for the document as it is now."""
    artifact = _artifact(use, asked["artifact"], Level.EDIT)
    return asked | {"revision": artifact.revision, "title": artifact.title}


def _unchanged(use, asked) -> Artifact:
    artifact = _artifact(use, asked["artifact"], Level.EDIT)
    if artifact.revision != asked["revision"]:
        raise ToolError(
            "Somebody changed this in the meantime, so nothing was done. Read it again."
        )
    return artifact


@tool(
    "change_document",
    "Change a document",
    "Change a document of the user. “append” adds the text at the end, “replace” puts it in "
    "place of everything. The user is asked first.",
    shape(artifact=ID, how=choice("append", "replace"), text=TEXT),
    effect=Effect.CHANGE,
    needs=("artifacts.use",),
    prepare=_with_revision,
    ask=lambda use, asked: (
        f"Add this at the end of “{asked['title']}”?"
        if asked["how"] == "append"
        else f"Replace everything in “{asked['title']}” with this? The version before stays in "
        "its history.",
        asked["text"],
    ),
)
def _change_document(use, asked) -> Result:
    artifact = _unchanged(use, asked)
    if artifact.kind != Kind.DOCUMENT:
        raise ToolError("Only documents can be changed. For anything else, make a new artifact.")
    new = converter.to_document(asked["text"])["doc"]
    content = dict(artifact.content)
    if asked["how"] == "append":
        old = content["doc"]
        new = old | {"content": [*(old.get("content") or []), *(new.get("content") or [])]}
    content["doc"] = new
    saved = artifact_service.save(
        ActingFor(use.user), artifact, content=content, revision=asked["revision"], by_ai=True
    )
    return Result(f"“{saved.title}” was changed.", _shown(saved))


@tool(
    "delete_artifact",
    "Delete an artifact",
    "Delete an artifact of the user. The user is asked first.",
    shape(artifact=ID),
    effect=Effect.CHANGE,
    needs=("artifacts.use",),
    prepare=_with_revision,
    ask=lambda use, asked: (f"Delete “{asked['title']}”?", ""),
)
def _delete_artifact(use, asked) -> Result:
    artifact = _unchanged(use, asked)
    artifact_service.delete(ActingFor(use.user), artifact)
    return Result(f"“{artifact.title}” was deleted.")


@tool(
    "save_note",
    "Save a note",
    "Keep a short text as a note of the user.",
    shape(title=LINE, text={"type": "string", "maxLength": 20_000}),
    effect=Effect.CREATE,
    needs=("chat.use",),
    ask=lambda use, asked: (
        f"Add the note “{_line(asked['title'])}” to the project “{use.run.project.name}”?",
        asked["text"],
    ),
)
def _save_note(use, asked) -> Result:
    note = notes.add_note(
        ActingFor(use.user),
        title=_line(asked["title"]) or "Note",
        body=asked["text"],
        project=use.run.project,
    )
    return Result(f"The note “{note.title}” was saved.", {"note": str(note.pk)})


# --- figures

_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}
_FUNCTIONS = {
    "sqrt": math.sqrt,
    "log": math.log,
    "log10": math.log10,
    "exp": math.exp,
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sum": lambda *values: sum(values),
}


def calculate(expression: str) -> float:
    """Arithmetic and a few functions. It is never run as code."""

    def value(node):
        if isinstance(node, ast.Constant) and type(node.value) in {int, float}:
            return node.value
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPERATORS:
            return _OPERATORS[type(node.op)](value(node.operand))
        if isinstance(node, ast.BinOp):
            left, right = value(node.left), value(node.right)
            if isinstance(node.op, ast.Pow):
                if abs(right) > 1000 or abs(left) > 1e100:
                    raise ToolError("This number would be too large.")
                return float(left) ** right
            if type(node.op) in _OPERATORS:
                return _OPERATORS[type(node.op)](left, right)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            if function := _FUNCTIONS.get(node.func.id):
                return function(*(value(argument) for argument in node.args))
        raise ToolError("Only numbers, + - * / % **, brackets and sqrt, log, round, min, max.")

    try:
        result = value(ast.parse(expression.replace("^", "**"), mode="eval").body)
    except ToolError:
        raise
    except (SyntaxError, ValueError, ArithmeticError, TypeError, RecursionError) as error:
        raise ToolError(f"This cannot be calculated: {error}.") from error
    if isinstance(result, complex):
        raise ToolError("The result is not a real number.")
    return result


@tool(
    "calculate",
    "Calculate",
    "Calculate exactly. Give an expression with numbers, such as (1200 - 950) / 950 * 100.",
    shape(expression={"type": "string", "maxLength": 500}),
)
def _calculate(use, asked) -> Result:
    result = calculate(asked["expression"])
    return Result(f"{asked['expression']} = {result:.15g}")


@tool(
    "analyze_table",
    "Work with a table",
    "Add up, count or average a column of a spreadsheet, for each value of another column or "
    "for all rows. Give the id from find_artifacts. Leave column and group empty to see which "
    "columns there are.",
    shape(artifact=ID, column=LINE, measure=choice(*parts.MEASURES), group=LINE),
    needs=("artifacts.read",),
)
def _analyze_table(use, asked) -> Result:
    artifact = _artifact(use, asked["artifact"])
    if artifact.kind != Kind.SHEET:
        raise ToolError("This is not a spreadsheet.")
    try:
        names, table = materials.table_of(artifact.content)
    except materials.MaterialError as error:
        raise ToolError(str(error)) from error
    if not asked["column"]:
        return Result(materials.summary(names, table), _shown(artifact))
    for name in filter(None, [asked["column"], asked["group"]]):
        if name not in names:
            raise ToolError(f"There is no column “{name}”. There are: {', '.join(names)}.")
    data = parts.data_table(artifact.title, names, table)
    about = {"value": asked["column"], "measure": asked["measure"]}
    what = f"{asked['measure']} of {asked['column']}"
    if not asked["group"]:
        total = parts.measured(data["rows"], data, about)
        return Result(f"{what}: {_figure(total)}", _shown(artifact))
    groups: dict = {}
    for row in data["rows"]:
        groups.setdefault(row[names.index(asked["group"])], []).append(row)
    lines = [f"| {asked['group']} | {what} |", "| --- | --- |"]
    figures = [(name, parts.measured(rows, data, about)) for name, rows in groups.items()]
    figures.sort(key=lambda item: -(item[1] or 0))
    lines += [f"| {_line(name)} | {_figure(figure)} |" for name, figure in figures[:100]]
    return Result("\n".join(lines), _shown(artifact))


def _figure(value) -> str:
    return "no figures" if value is None else f"{value:.12g}"


# --- skills


def offered_skills(run) -> list[tuple[Skill, object]]:
    """Those that this person may use, with the version that they would get."""
    if "skills.use" not in run.user.permission_codes:
        return []
    found = Skill.objects.visible_to(run.user).select_related("approved").distinct()
    pairs = [(skill, skill.version_for(run.user)) for skill in found]
    return [(skill, version) for skill, version in pairs if version is not None]


@tool(
    "use_skill",
    "Use a skill",
    "Read the instructions of a skill, and follow them from then on.",
    shape(name={"type": "string", "maxLength": 64}),
    needs=("skills.use",),
)
def _use_skill(use, asked) -> Result:
    found = {skill.name: version for skill, version in offered_skills(use.run)}
    version = found.get(asked["name"].strip().lstrip("/"))
    if version is None:
        raise ToolError("There is no such skill.")
    skill_store.read_bytes(version)  # Refuses a package that was changed after its review.
    skill_service.note_use(version, use.user, use.run.pk)
    use.run.state = use.run.state | {"skill": str(version.pk)}
    Run.objects.filter(pk=use.run.pk).update(state=use.run.state)
    files = "\n".join(f"- {f['path']} ({f['kind']})" for f in version.files)
    text = version.instructions + (f"\n\nFiles of this skill:\n{files}" if files else "")
    return Result(text, {"skill": asked["name"]})


def _skill_in_use(use):
    from .broker import active_skill

    version = active_skill(use.run)
    if version is None:
        raise ToolError("No skill is in use.")
    return version


@tool(
    "read_skill_file",
    "Read a file of the skill",
    "Read a file that belongs to the skill in use, by its path.",
    shape(path={"type": "string", "maxLength": 300}),
    needs=("skills.use",),
)
def _read_skill_file(use, asked) -> Result:
    from .broker import readable_files

    version = _skill_in_use(use)
    path = asked["path"].strip()
    files = readable_files(version)
    if path in version.scripts and path not in files:
        raise ToolError("This is a script. Do not read it, run it with run_script.")
    if path not in files:
        raise ToolError("The skill has no such text. Its files: " + (", ".join(files) or "none"))
    return Result(use.shorten(skill_store.read(version).files[path].decode(errors="replace")))


@tool(
    "run_script",
    "Run a script of the skill",
    "Run a script that belongs to the skill in use, in a sandbox without a network. “path” is the "
    "script, “arguments” are its options and mostly empty. “input” is the complete text to work "
    "on, copied word for word. “artifacts” is mostly empty: ids of spreadsheets or documents, "
    "which the script finds as files named 1.csv, 2.md and so on.",
    shape(
        path={"type": "string", "maxLength": 300},
        arguments=rows({"type": "string", "maxLength": 2000}, least=0, most=20),
        input={"type": "string", "maxLength": 200_000},
        artifacts=rows(ID, least=0, most=5),
    ),
    needs=("skills.use",),
)
def _run_script(use, asked) -> Result:
    version = _skill_in_use(use)
    path = asked["path"].strip()
    if path not in version.scripts:
        raise ToolError("The skill has no such script: " + (", ".join(version.scripts) or "none"))
    # Small models put the text itself here. The script can still run, and they are told.
    ids = [pk for pk in asked["artifacts"] if _is_uuid(pk)]
    files = {}
    for number, pk in enumerate(ids, 1):
        artifact = _artifact(use, pk)
        name, data = _as_file(artifact)
        files[f"{number}.{name}"] = data
    package = skill_store.read(version).files
    done = sandbox.run(package, path, asked["arguments"], asked["input"], files)
    outcome = SkillExecution.Outcome
    skill_service.note_use(
        version,
        use.user,
        use.run.pk,
        script=path,
        exit_code=done.exit_code,
        duration_ms=done.duration_ms,
        outcome=outcome.STOPPED
        if done.stopped
        else outcome.DONE
        if done.exit_code == 0
        else outcome.FAILED,
    )
    text = use.shorten(done.output) or "(It wrote nothing.)"
    if len(ids) < len(asked["artifacts"]):
        text += "\n(What you gave as “artifacts” was no id, so the script did not get it.)"
    data = {"exit_code": done.exit_code, "duration_ms": done.duration_ms}
    if done.stopped:
        raise ToolError(f"The script was stopped: {done.stopped}\n{text}")
    if done.exit_code != 0:
        raise ToolError(f"The script failed with code {done.exit_code}.\n{text}")
    return Result(text, data)


def _as_file(artifact) -> tuple[str, bytes]:
    if artifact.kind != Kind.SHEET:
        return "md", text_of(artifact.kind, artifact.content).encode()
    try:
        names, table = materials.table_of(artifact.content, most=50_000)
    except materials.MaterialError as error:
        raise ToolError(str(error)) from error
    made = io.StringIO()
    csv.writer(made).writerows([names, *table])
    return "csv", made.getvalue().encode()


# --- other agents


@tool(
    "subtasks",
    "Hand out parts of the work",
    "Give parts of the work that do not depend on each other to other agents, which do them at "
    "the same time. They know nothing but the task that you write, so write it out in full.",
    shape(tasks=rows(shape(agent=TEXT, title=LINE, task=TEXT), least=1, most=4)),
)
def _subtasks(use, asked) -> Result:
    from . import engine

    agents = {agent.code: agent for agent in Agent.objects.filter(is_enabled=True)}
    if use.run.parent_id and use.run.parent.kind == Run.Kind.AGENT:
        raise ToolError("Do this yourself: a subtask cannot be handed on.")
    handed = engine.hand_out(
        use.run,
        [
            {
                "parent_key": f"{use.step.number}.{number}",
                "kind": Run.Kind.AGENT,
                "agent": agents.get(task["agent"]) or agents.get("general") or use.run.agent,
                "title": task["title"],
                "goal": task["task"],
            }
            for number, task in enumerate(asked["tasks"], 1)
        ],
    )
    engine.wait_for(handed)
    texts = []
    for part in handed:
        said = part.result if part.status == Run.Status.DONE else f"This failed: {part.error}"
        texts.append(f"## {part.title}\n\n{said or 'It was cancelled.'}")
    return Result(use.shorten("\n\n".join(texts)), {"parts": [str(p.pk) for p in handed]})
