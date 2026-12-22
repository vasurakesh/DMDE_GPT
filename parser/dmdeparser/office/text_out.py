"""Markdown and plain text from the document editor."""

from .common import clean


def write(content: dict, target: str, title: str) -> str:
    blocks = [_block(node, target == "md") for node in content["doc"].get("content") or []]
    text = "\n\n".join(block for block in blocks if block.strip())
    return clean(text) + "\n"


def _is_deleted(node) -> bool:
    return any(mark["type"] == "deletion" for mark in node.get("marks") or [])


def _block(node: dict, markdown: bool) -> str:
    if _is_deleted(node):
        return ""
    kind, attrs = node.get("type"), node.get("attrs") or {}
    children = node.get("content") or []
    if kind == "heading":
        return (
            "#" * int(attrs.get("level") or 1) * markdown
            + " " * markdown
            + _inline(children, markdown)
        )
    if kind == "paragraph":
        return _inline(children, markdown)
    if kind in {"bulletList", "orderedList"}:
        return _list(node, markdown)
    if kind == "blockquote":
        inner = "\n\n".join(_block(child, markdown) for child in children)
        return "\n".join(f"> {line}".rstrip() for line in inner.split("\n")) if markdown else inner
    if kind == "codeBlock":
        text = "".join(child.get("text", "") for child in children)
        return f"```{attrs.get('language') or ''}\n{text}\n```" if markdown else text
    if kind == "table":
        return _table(children, markdown)
    if kind == "horizontalRule":
        return "---"
    if kind == "image":
        # The picture itself has no place in a text file.
        return f"[{attrs.get('alt') or 'Picture'}]"
    return ""


def _list(node: dict, markdown: bool) -> str:
    lines = []
    start = int((node.get("attrs") or {}).get("start") or 1)
    for number, item in enumerate(node.get("content") or [], start):
        if _is_deleted(item):
            continue
        mark = f"{number}. " if node["type"] == "orderedList" else "- "
        inner = "\n".join(_block(child, markdown) for child in item.get("content") or [])
        first, *rest = inner.split("\n")
        lines += [mark + first, *(" " * len(mark) + line if line else "" for line in rest)]
    return "\n".join(lines)


def _table(rows: list, markdown: bool) -> str:
    table = [
        [
            " ".join(_block(b, markdown) for b in cell.get("content") or []).replace("\n", " ")
            for cell in row.get("content") or []
        ]
        for row in rows
    ]
    if not markdown:
        return "\n".join("\t".join(row) for row in table)
    width = max((len(row) for row in table), default=0)
    lines = [
        "| " + " | ".join(c.replace("|", "\\|") for c in row + [""] * (width - len(row))) + " |"
        for row in table
    ]
    lines.insert(1, "|" + " --- |" * width)
    return "\n".join(lines)


def _inline(nodes: list, markdown: bool) -> str:
    parts = []
    for node in nodes:
        if _is_deleted(node):
            continue
        if node.get("type") == "hardBreak":
            parts.append("  \n" if markdown else "\n")
        elif node.get("type") == "text":
            text = node.get("text", "")
            parts.append(_marked(text, node.get("marks") or []) if markdown else text)
    return "".join(parts)


def _marked(text: str, marks: list) -> str:
    names = {mark["type"]: mark.get("attrs") or {} for mark in marks}
    inner = text.strip()
    if not inner:
        return text
    before, after = text[: len(text) - len(text.lstrip())], text[len(text.rstrip()) :]
    if "code" in names:
        inner = f"`{inner}`"
    for name, sign in (("bold", "**"), ("italic", "*"), ("strike", "~~")):
        if name in names:
            inner = f"{sign}{inner}{sign}"
    if href := names.get("link", {}).get("href"):
        inner = f"[{inner}]({href})"
    return before + inner + after
