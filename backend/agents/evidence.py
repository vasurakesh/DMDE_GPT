"""The passages that a run has read, and the citations that point to them."""

from django.db import transaction

from knowledge import grounding, inference
from knowledge.models import Document, DocumentChunk
from knowledge.retrieval import Passage

from .models import Evidence, Run


def keep(run, passages: list[Passage]) -> list[int]:
    """Give each passage a number. All parts of a run count together, so no number means two."""
    numbers = []
    with transaction.atomic():
        root = Run.objects.select_for_update().get(pk=run.root_id)
        last = root.evidence.order_by("-number").values_list("number", flat=True).first() or 0
        for passage in passages:
            row, is_new = Evidence.objects.get_or_create(
                run=root,
                section=passage.section,
                start=passage.start,
                end=passage.end,
                defaults={"number": last + 1, "document": passage.document},
            )
            last += is_new
            numbers.append(row.number)
    return numbers


def shown(passages: list[Passage], numbers: list[int]) -> str:
    """Passages as the model reads them."""
    pairs = zip(numbers, passages, strict=True)
    return "\n\n".join(grounding.as_passage(number, passage) for number, passage in pairs)


def passages_of(run, numbers=None) -> dict[int, Passage]:
    """Rights are read again: a passage that was closed in the meantime is not there any more."""
    rows = Evidence.objects.filter(run=run.root_id).select_related("section")
    if numbers is not None:
        rows = rows.filter(number__in=numbers)
    documents = Document.objects.visible_to(run.user).filter(pk__in=rows.values("document"))
    open_now = {d.pk: d for d in documents}
    rows = [row for row in rows if row.document_id in open_now]
    parts: dict = {row.section_id: [] for row in rows}
    for part in DocumentChunk.objects.filter(parent__in=list(parts)).order_by("position"):
        parts[part.parent_id].append(part)
    found = {}
    for row in rows:
        inside = [p for p in parts[row.section_id] if p.start >= row.start and p.end <= row.end]
        if inside:
            document = open_now[row.document_id]
            found[row.number] = Passage(document, row.section, inside, row.start, row.end)
    return found


def check(run, text: str):
    """Check every citation against its passage. Gives the text with new numbers, and drafts."""
    passages = passages_of(run)
    order = sorted(passages)
    places = {number: place for place, number in enumerate(order, 1)}

    # A number that does not exist gets one that is certainly unknown, and is then removed.
    text = grounding.renumber(text, lambda number: places.get(number, 999))
    listed = [passages[number] for number in order]
    return grounding.check_citations(text, listed[:998], inference.reranker(run.user))
