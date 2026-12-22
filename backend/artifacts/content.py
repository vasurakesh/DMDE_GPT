"""What the content of each kind of artifact looks like, as far as the server depends on it.

The editors know the details. A file is made from it in a container without a network, so a
broken document can only break its own export.

    document    {doc, page, suggestions}         doc is the tree of the text editor
    slides      {theme, slides}                  see slides.py
    sheet       {workbook, charts}               workbook is the data of the spreadsheet editor
    whiteboard  {elements, files} or {diagram}   a diagram has not been drawn yet
    dashboard   {data: [{id, name, columns, rows}], widgets, filters}
    app         {html}
    cards       {cards: [{id, front, back, source}]}
    quiz        {questions: [{id, text, options, answer, explanation, difficulty, source}]}
"""

import json
import re
import uuid

from django.conf import settings
from rest_framework.exceptions import ParseError, ValidationError
from rest_framework.parsers import JSONParser

from .models import Artifact
from .slides import build, new_id, theme

Kind = Artifact.Kind
DIFFICULTIES = ["easy", "medium", "hard"]
_SHAPES: dict[str, dict[str, type]] = {
    Kind.DOCUMENT: {"doc": dict},
    Kind.SLIDES: {"theme": dict, "slides": list},
    Kind.SHEET: {"workbook": dict},
    Kind.WHITEBOARD: {"elements": list},
    Kind.DASHBOARD: {"data": list, "widgets": list},
    Kind.APP: {"html": str},
    Kind.CARDS: {"cards": list},
    Kind.QUIZ: {"questions": list},
}
_CANNOT_STORE = re.compile("[\x00\ud800-\udfff]")


class ContentParser(JSONParser):
    """JSON up to the size of an artifact. PostgreSQL cannot store zero bytes or half characters."""

    def parse(self, stream, media_type=None, parser_context=None):
        limit = settings.MAX_ARTIFACT_MB * 1024 * 1024
        raw = stream.read(limit + 1)
        if len(raw) > limit:
            raise ParseError(f"This is larger than {settings.MAX_ARTIFACT_MB} MB.")
        try:
            data = json.loads(raw, parse_constant=_refuse)
            return clean(data) if re.search(rb"\\u(0000|[dD][89a-fA-F])", raw) else data
        except (ValueError, RecursionError) as error:
            raise ParseError("This is not valid JSON.") from error


def _refuse(name):
    raise ValueError(f"{name} is not JSON")


def clean(value):
    if isinstance(value, str):
        return _CANNOT_STORE.sub("", value)
    if isinstance(value, list):
        return [clean(item) for item in value]
    if isinstance(value, dict):
        return {clean(key): clean(item) for key, item in value.items()}
    return value


def empty(kind: str) -> dict:
    if kind == Kind.DOCUMENT:
        page = {"size": "A4", "landscape": False, "margin": 25, "numbers": False}
        return {
            "doc": {"type": "doc", "content": [{"type": "paragraph"}]},
            "page": page | {"header": "", "footer": ""},
            "suggestions": {},
        }
    if kind == Kind.SLIDES:
        return {"theme": theme(""), "slides": [build({"layout": "title", "title": "New deck"})]}
    if kind == Kind.SHEET:
        sheet = {"id": "sheet-1", "name": "Sheet 1", "cellData": {}}
        sheet |= {"rowCount": 200, "columnCount": 26}
        workbook = {"id": new_id(), "sheetOrder": ["sheet-1"], "sheets": {"sheet-1": sheet}}
        return {"workbook": workbook | {"styles": {}}, "charts": []}
    if kind == Kind.WHITEBOARD:
        return {"elements": [], "files": {}}
    if kind == Kind.DASHBOARD:
        return {"data": [], "widgets": [], "filters": []}
    if kind == Kind.APP:
        return {"html": ""}
    return {"cards": []} if kind == Kind.CARDS else {"questions": []}


def check(kind: str, content) -> dict:
    """The content, if it can be of this kind. Learning reads its two kinds, so they are strict."""
    if not isinstance(content, dict):
        raise ValidationError({"content": ["This is not the content of an artifact."]})
    for name, shape in _SHAPES[kind].items():
        if not isinstance(content.get(name), shape):
            raise ValidationError({"content": [f"“{name}” is missing."]})
    if kind == Kind.CARDS:
        return content | {"cards": _unique([_card(c) for c in content["cards"]])}
    if kind == Kind.QUIZ:
        return content | {"questions": _unique([_question(q) for q in content["questions"]])}
    return content


def _text(value, name, *, limit=4000, required=True) -> str:
    text = value.strip() if isinstance(value, str) else ""
    if required and not text:
        raise ValidationError({"content": [f"Every {name} needs some text."]})
    return text[:limit]


def _identity(row) -> dict:
    if not isinstance(row, dict):
        raise ValidationError({"content": ["This is not the content of an artifact."]})
    known = {"id": str(row.get("id") or new_id())[:40]}
    return known | ({"source": row["source"]} if _is_source(row.get("source")) else {})


def _is_source(value) -> bool:
    if not isinstance(value, dict):
        return False
    try:
        return bool(value.get("is_hidden") or uuid.UUID(str(value.get("document"))))
    except ValueError:
        return False


def _card(row) -> dict:
    return _identity(row) | {
        "front": _text(row.get("front"), "card"),
        "back": _text(row.get("back"), "card"),
    }


def _question(row) -> dict:
    known = _identity(row)
    options, answer = row.get("options"), row.get("answer")
    if not isinstance(options, list) or not 2 <= len(options) <= 8:
        raise ValidationError({"content": ["Every question needs two to eight answers."]})
    if type(answer) is not int or not 0 <= answer < len(options):
        raise ValidationError({"content": ["Every question needs one right answer."]})
    difficulty = row.get("difficulty")
    return known | {
        "text": _text(row.get("text"), "question"),
        "options": [_text(option, "answer", limit=1000) for option in options],
        "answer": answer,
        "explanation": _text(row.get("explanation"), "explanation", required=False),
        "difficulty": difficulty if difficulty in DIFFICULTIES else "medium",
    }


def _rows(content: dict) -> list[dict]:
    return content.get("cards") or content.get("questions") or []


def hide_sources(content: dict, may_read) -> dict:
    """Leave out quotes from documents that the person who asks cannot open.

    `may_read` takes the ids of documents and gives those that the person can read.
    """
    named = {row["source"].get("document") for row in _rows(content) if "source" in row}
    hidden = named - may_read(named) if named else set()
    for row in _rows(content):
        if "source" in row and row["source"].get("document") in hidden:
            row["source"] = {"is_hidden": True}
    return content


def keep_sources(content: dict, before: dict) -> dict:
    """Someone who could not see a source saves without it. It stays as it was."""
    known = {row["id"]: row.get("source") for row in _rows(before)}
    for row in _rows(content):
        if row.get("source", {}).get("is_hidden"):
            row.pop("source")
            if known.get(row["id"]):
                row["source"] = known[row["id"]]
    return content


def _unique(rows: list[dict]) -> list[dict]:
    """Progress is kept for each id, so two of the same would share it."""
    seen = set()
    for row in rows:
        if row["id"] in seen:
            row["id"] = new_id()
        seen.add(row["id"])
    return rows
