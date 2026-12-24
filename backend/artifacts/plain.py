"""The words of an artifact, for a model to read."""

from .material import MaterialError, summary, table_of
from .models import Artifact

Kind = Artifact.Kind


def text_of(kind: str, content: dict) -> str:
    if kind == Kind.DOCUMENT:
        return _document(content["doc"]).strip()
    if kind == Kind.SHEET:
        try:
            return summary(*table_of(content), sample=40)
        except MaterialError:
            return ""
    if kind == Kind.CARDS:
        return "\n".join(f"- {c['front']}: {c['back']}" for c in content["cards"])
    if kind == Kind.QUIZ:
        lines = []
        for number, question in enumerate(content["questions"], 1):
            answer = question["options"][question["answer"]]
            lines.append(f"{number}. {question['text']} Answer: {answer}")
        return "\n".join(lines)
    if kind == Kind.APP:
        return content["html"]
    return "\n".join(dict.fromkeys(_strings(content)))


def _document(node) -> str:
    kind, inside = node.get("type"), node.get("content") or []
    if kind == "text":
        return node.get("text") or ""
    if kind == "hardBreak":
        return "\n"
    text = [_document(child) for child in inside]
    if kind == "tableRow":
        return "| " + " | ".join(" ".join(cell.split()) for cell in text) + " |\n"
    if kind == "heading":
        return "#" * int((node.get("attrs") or {}).get("level") or 1) + f" {''.join(text)}\n\n"
    if kind == "listItem":
        return "- " + "".join(text).strip() + "\n"
    if kind in {"paragraph", "codeBlock", "blockquote", "table", "bulletList", "orderedList"}:
        return "".join(text) + "\n"
    return "".join(text)


def _strings(value) -> list[str]:
    """What is written on slides, boards and dashboards, without ids, colors and pictures."""
    if isinstance(value, list):
        return [text for item in value for text in _strings(item)]
    if not isinstance(value, dict):
        return []
    found = []
    for key, item in value.items():
        if key in {"text", "title", "notes", "name", "label"} and isinstance(item, str):
            found += [item.strip()] if item.strip() else []
        elif key not in {"files", "theme"}:
            found += _strings(item)
    return found
