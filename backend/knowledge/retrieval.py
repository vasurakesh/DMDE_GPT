"""Find the passages that may answer a question, among the documents that a person can read."""

from collections.abc import Iterable
from dataclasses import dataclass, field

import structlog
from django.db.models import F, Q

from access.grants import tags_for
from core.tokens import estimate_tokens
from models_registry.models import RegisteredModel
from projects.models import Project

from . import inference
from .models import Document, DocumentChunk, KnowledgeLibrary, RetrievalSettings
from .vectors import Scope, index_name, store

log = structlog.get_logger(__name__)
RRF_K = 60
WHOLE_DOCUMENTS = 5


@dataclass
class Sources:
    """What to search. Everything has to be asked for, so that an empty choice finds nothing."""

    libraries: list[str] = field(default_factory=list)
    documents: list[str] = field(default_factory=list)
    is_everything: bool = False


@dataclass
class Hit:
    part: DocumentChunk
    score: float | None  # From 0 to 1 when a reranker is set up.


@dataclass
class Passage:
    """What the model reads: a section, or the stretch of it around the hits."""

    document: Document
    section: DocumentChunk
    parts: list[DocumentChunk]
    start: int
    end: int

    @property
    def text(self) -> str:
        return self.section.text[self.start : self.end]

    @property
    def tokens(self) -> int:
        return estimate_tokens(self.text) + PASSAGE_OVERHEAD


PASSAGE_OVERHEAD = 60  # The title, the headings and the tags around a passage.


def choose(user, libraries=(), documents=(), projects=(), *, inside: Project | None = None):
    """Turn a person's choice into Sources. An empty choice means everything within reach.

    `inside` is the project that the question belongs to. Nothing outside of it is searched, apart
    from the person's own files when they were named.
    """
    chosen = bool(libraries or documents or projects)
    if inside is None:
        if not chosen:
            return Sources(is_everything=True)
        visible = Project.objects.visible_to(user).filter(pk__in=projects)
        of_projects = [pk for project in visible for pk in _library_ids(user, project)]
        return Sources(list(dict.fromkeys([*_ids(libraries), *of_projects])), _ids(documents))
    here = _library_ids(user, inside)
    if not chosen or projects:
        return Sources(here)
    return Sources(
        [pk for pk in _ids(libraries) if pk in here],
        _ids(documents_inside(user, inside).filter(pk__in=documents).values_list("pk", flat=True)),
    )


def _library_ids(user, project) -> list[str]:
    libraries = KnowledgeLibrary.objects.visible_to(user).of_project(project)
    return _ids(libraries.values_list("pk", flat=True))


def documents_inside(user, project):
    """What a question in a project may name: its documents, and the person's own files."""
    libraries = KnowledgeLibrary.objects.visible_to(user)
    personal = libraries.filter(owner=user, is_personal=True)
    return Document.objects.visible_to(user).filter(
        Q(library__in=libraries.of_project(project).values("pk"))
        | Q(library__in=personal.values("pk"))
    )


def readable_documents(user, sources: Sources):
    """The person's choice, less whatever they may not read, as it is at this moment."""
    documents = Document.objects.visible_to(user).filter(current_version__isnull=False)
    if sources.is_everything:
        return documents
    return documents.filter(Q(library__in=sources.libraries) | Q(pk__in=sources.documents))


def search(user, queries: list[str], sources: Sources, *, limit: int | None = None) -> list[Hit]:
    """Hybrid search for each query, merged, checked against PostgreSQL and then reranked.

    The first query is the question itself, and the one that the reranker judges by.
    """
    if not (sources.is_everything or sources.libraries or sources.documents):
        return []
    options = RetrievalSettings.load()
    model = options.search_model
    if model is None or not model.is_active:
        raise inference.InferenceError("Document search has not been set up yet.")
    scope = Scope(
        principals=tags_for(user),
        libraries=None if sources.is_everything else _ids(sources.libraries),
        documents=None if sources.is_everything else _ids(sources.documents),
    )
    ranks: dict[str, float] = {}
    for query in queries:
        vector = inference.embed_query(model, query, user_id=user.pk)
        found = store().search(index_name(model), vector, query, scope, options.candidates)
        for place, chunk in enumerate(found):
            ranks[chunk] = ranks.get(chunk, 0) + 1 / (RRF_K + place)
    best = sorted(ranks, key=lambda chunk: -ranks[chunk])[: options.candidates]
    parts = _load(user, sources, best)
    return _rerank(user, queries[0], parts, options)[: limit or options.passages]


def _ids(values: Iterable) -> list[str]:
    return [str(value) for value in values]


def _load(user, sources, chunk_ids) -> list[DocumentChunk]:
    """The text of record. This second check decides, whatever the search index said."""
    rows = DocumentChunk.objects.filter(
        pk__in=chunk_ids,
        version__document__in=readable_documents(user, sources),
        version__document__current_version=F("version"),
    ).select_related("version__document__library", "parent")
    by_id = {str(row.pk): row for row in rows}
    return [by_id[pk] for pk in chunk_ids if pk in by_id]


def _rerank(user, question, parts, options) -> list[Hit]:
    model = inference.default_model(RegisteredModel.Role.RERANKING)
    if model is None or not parts:
        return [Hit(part, None) for part in parts]
    try:
        scores = inference.rerank(model, question, [in_context(p) for p in parts], user_id=user.pk)
    except inference.InferenceError as error:
        # The order of the hybrid search is still good, so an answer is better than an error.
        log.warning("rerank_failed", error=str(error))
        return [Hit(part, None) for part in parts]
    hits = [Hit(part, score) for part, score in zip(parts, scores, strict=True)]
    hits.sort(key=lambda hit: -hit.score)
    return [hit for hit in hits if hit.score >= options.minimum_score]


def in_context(part: DocumentChunk) -> str:
    return "\n".join([" > ".join([part.version.document.title, *part.heading_path]), part.text])


# --- from hits to what the model reads


def passages_from(hits: list[Hit], budget: int) -> list[Passage]:
    """The sections around the hits, best first. When space is short, only what surrounds a hit."""
    chosen: dict[str, list[DocumentChunk]] = {}
    for hit in hits:
        chosen.setdefault(hit.part.parent_id, []).append(hit.part)
    neighbours = _parts_of(chosen)
    passages, left = [], budget
    share = budget // max(1, len(chosen))
    for section_id, parts in chosen.items():
        section = parts[0].parent
        passage = _window(parts, section, neighbours[section_id], max(share, left - share))
        if passage.tokens > left:
            passage = _window(parts, section, neighbours[section_id], left)
        if passage.tokens > left:
            continue
        left -= passage.tokens
        passages.append(passage)
    return passages


def _parts_of(section_ids) -> dict:
    grouped: dict = {pk: [] for pk in section_ids}
    rows = DocumentChunk.objects.filter(parent__in=list(section_ids)).order_by("position")
    for row in rows:
        grouped[row.parent_id].append(row)
    return grouped


def _window(hits, section, parts, budget: int) -> Passage:
    """Start with the best hit and add the parts next to it while they fit."""
    order = [part.pk for part in parts]
    wanted = {order.index(hit.pk) for hit in hits}
    first = last = order.index(hits[0].pk)

    def make(low, high):
        return Passage(
            hits[0].version.document,
            section,
            parts[low : high + 1],
            parts[low].start,
            parts[high].end,
        )

    while first > 0 or last < len(parts) - 1:
        before, after = first > 0, last < len(parts) - 1
        # Grow toward the other hits first.
        up = before and (not after or any(i < first for i in wanted))
        low, high = (first - 1, last) if up else (first, last + 1)
        if make(low, high).tokens > budget:
            break
        first, last = low, high
    return make(first, last)


def sections_of(document) -> list[Passage]:
    """All of a document, section by section."""
    sections = document.current_version.chunks.filter(parent=None).order_by("position")
    parts = _parts_of([section.pk for section in sections])
    return [
        Passage(document, section, parts[section.pk], section.start, section.end)
        for section in sections
        if parts[section.pk]
    ]


def pieces(passage: Passage, budget: int) -> list[Passage]:
    """The passage, cut between its parts where it is longer than the budget."""
    if passage.tokens <= budget:
        return [passage]
    made, inside = [], []
    for part in passage.parts:
        longer = [*inside, part]
        size = estimate_tokens(passage.section.text[longer[0].start : part.end])
        if inside and size + PASSAGE_OVERHEAD > budget:
            made.append(inside)
            longer = [part]
        inside = longer
    made.append(inside)
    return [
        Passage(passage.document, passage.section, some, some[0].start, some[-1].end)
        for some in made
    ]


def whole_documents(user, sources: Sources, budget: int) -> list[Passage] | None:
    """Every section of the chosen documents, if there are few and all of it fits the model.

    A model that reads everything can also summarize and compare, which a search cannot do.
    """
    if not sources.documents or sources.libraries:
        return None
    documents = list(
        readable_documents(user, sources).select_related("library")[: WHOLE_DOCUMENTS + 1]
    )
    if not documents or len(documents) > WHOLE_DOCUMENTS:
        return None
    passages = []
    for document in documents:
        for passage in sections_of(document):
            passages.append(passage)
            budget -= passage.tokens
            if budget < 0:
                return None
    return passages


def spread(user, sources: Sources, budget: int) -> list[Passage]:
    """Sections from all over long documents, for work on the whole of them, such as a quiz."""
    versions = readable_documents(user, sources).values("current_version")[:WHOLE_DOCUMENTS]
    sections = list(
        DocumentChunk.objects.filter(version__in=versions, parent=None)
        .select_related("version__document")
        .order_by("version", "position")
    )
    sizes = [estimate_tokens(section.text) + PASSAGE_OVERHEAD for section in sections]
    step = max(1.0, sum(sizes) / max(1, budget))
    wanted = [sections[int(n * step)] for n in range(int(len(sections) / step))]
    parts, passages = _parts_of([section.pk for section in wanted]), []
    for section in wanted:
        if not parts[section.pk]:
            continue
        passage = Passage(
            section.version.document, section, parts[section.pk], section.start, section.end
        )
        budget -= passage.tokens
        if budget < 0:
            break
        passages.append(passage)
    return passages


def balanced(user, question: str, sources: Sources, budget: int) -> list[Passage]:
    """Passages for a comparison of long documents: an equal share from each of them.

    Beside the question, each document is searched for the headings of the others.
    """
    documents = list(readable_documents(user, sources)[:WHOLE_DOCUMENTS])
    headings = {document.pk: _headings(document) for document in documents}
    passages = []
    for document in documents:
        others = [h for pk, names in headings.items() if pk != document.pk for h in names]
        queries = [question, *others[:6]]
        hits = search(user, queries, Sources(documents=[str(document.pk)]))
        passages += passages_from(hits, budget // len(documents))
    return passages


def _headings(document) -> list[str]:
    paths = (
        document.current_version.chunks.filter(parent=None)
        .order_by("position")
        .values_list("heading_path", flat=True)
    )
    return list(dict.fromkeys(path[-1] for path in paths if path))


# --- better queries


_PLAN = (
    "You prepare searches in a document library. Read the conversation and the last question. "
    "Reply with up to three search queries, one on each line, and nothing else. The first line is "
    "the last question written so that it can be understood without the conversation. The others "
    "use different words for the same thing. Use the language of the question."
)


def plan_queries(model, user, question: str, history: list[dict]) -> list[str]:
    """Rewrite a follow-up so that it stands alone, and add other wordings of it."""
    if not RetrievalSettings.load().expand_queries:
        return [question]
    recent = "\n".join(f"{m['role']}: {m['content'][:600]}" for m in history[-4:])
    messages = [
        {"role": "system", "content": _PLAN},
        {
            "role": "user",
            "content": f"Conversation:\n{recent or '(none)'}\n\nLast question:\n{question}",
        },
    ]
    try:
        text = inference.generate(model, messages, user_id=user.pk)
    except inference.InferenceError as error:
        log.warning("query_planning_failed", error=str(error))
        return [question]
    lines = [line.strip(' -*0123456789.)"\t') for line in text.splitlines()]
    planned = [line for line in lines if 3 <= len(line) <= 400][:3]
    # Without a conversation the question already stands alone, and nobody words it better.
    queries = planned if history and planned else [question, *planned]
    return list(dict.fromkeys(queries if question in queries else [*queries, question]))[:4]


def nothing_to_search(user, sources: Sources) -> bool:
    return not readable_documents(user, sources).exists()
