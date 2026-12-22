"""Themes and layouts of presentations. The editor asks for them, so they exist only here.

A slide measures 1280 by 720 units. Colours are either the name of one in the theme or a hex value.
"""

import copy
import uuid

# Two orders of the same eight hues, checked to stay apart for people with colour blindness.
_ON_LIGHT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
_ON_DARK = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"]


def _theme(pk, name, background, surface, text, muted, accent, font, *, is_dark=False) -> dict:
    return {
        "id": pk,
        "name": name,
        "background": background,
        "surface": surface,
        "text": text,
        "muted": muted,
        "accent": accent,
        "onAccent": "#0b1220" if is_dark else "#ffffff",
        "series": _ON_DARK if is_dark else _ON_LIGHT,
        "font": font,
    }


THEMES = [
    _theme("clear", "Clear", "#ffffff", "#eef2f7", "#172033", "#5b6678", "#1d5fb8", "Calibri"),
    _theme("harbour", "Harbour", "#ffffff", "#e6f2f0", "#14261f", "#55685f", "#0f766e", "Arial"),
    _theme("paper", "Paper", "#fbf8f2", "#f0e9dc", "#2b2320", "#6d5f57", "#9c4221", "Cambria"),
    _theme("plum", "Plum", "#ffffff", "#f3eef9", "#241a33", "#665a78", "#6b3fa0", "Calibri"),
    _theme(
        "night",
        "Night",
        "#111827",
        "#1f2937",
        "#f3f4f6",
        "#a5afbd",
        "#7cb3f5",
        "Calibri",
        is_dark=True,
    ),
]

_TITLE = {
    "slot": "title",
    "type": "text",
    "role": "title",
    "x": 72,
    "y": 48,
    "w": 1136,
    "h": 96,
    "size": 40,
    "bold": True,
    "color": "text",
    "valign": "middle",
}


def _body(slot, x, y, w, h, **look) -> dict:
    about = {"type": "text", "role": "body", "size": 26, "bullets": True, "color": "text"}
    return {"slot": slot, "x": x, "y": y, "w": w, "h": h} | about | look


def _box(slot, kind, x, y, w, h) -> dict:
    return {"slot": slot, "type": kind, "x": x, "y": y, "w": w, "h": h}


LAYOUTS = [
    {
        "id": "title",
        "name": "Title",
        "background": "accent",
        "boxes": [
            _TITLE | {"x": 112, "y": 220, "w": 1056, "h": 150, "size": 60, "color": "onAccent"},
            _body("body", 112, 384, 1056, 110, size=28, bullets=False, color="onAccent"),
        ],
    },
    {
        "id": "section",
        "name": "Section",
        "background": "surface",
        "boxes": [
            _TITLE | {"x": 112, "y": 260, "w": 1056, "h": 110, "size": 52, "color": "accent"},
            _body("body", 112, 380, 1056, 110, size=26, bullets=False, color="muted"),
        ],
    },
    {
        "id": "content",
        "name": "Title and text",
        "boxes": [_TITLE, _body("body", 72, 172, 1136, 476)],
    },
    {
        "id": "two",
        "name": "Two columns",
        "boxes": [
            _TITLE,
            _body("body", 72, 172, 548, 476, size=24),
            _body("second", 660, 172, 548, 476, size=24),
        ],
    },
    {
        "id": "chart",
        "name": "Text and chart",
        "boxes": [
            _TITLE,
            _body("body", 72, 172, 420, 476, size=24),
            _box("chart", "chart", 520, 172, 688, 476),
        ],
    },
    {
        "id": "table",
        "name": "Table",
        "boxes": [
            _TITLE,
            _box("table", "table", 72, 172, 1136, 380),
            _body("body", 72, 576, 1136, 80, size=20, bullets=False, color="muted"),
        ],
    },
    {
        "id": "image",
        "name": "Text and image",
        "boxes": [
            _TITLE,
            _body("body", 72, 172, 548, 476, size=24),
            _box("image", "image", 660, 172, 548, 476),
        ],
    },
    {
        "id": "quote",
        "name": "Quote",
        "boxes": [
            _body(
                "body",
                160,
                200,
                960,
                240,
                size=38,
                bullets=False,
                italic=True,
                align="center",
                valign="middle",
            ),
            _body(
                "second", 160, 460, 960, 60, size=24, bullets=False, align="center", color="muted"
            ),
        ],
    },
    {"id": "blank", "name": "Blank", "boxes": []},
]
_BY_ID = {layout["id"]: layout for layout in LAYOUTS}


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def theme(pk: str) -> dict:
    return copy.deepcopy(next((t for t in THEMES if t["id"] == pk), THEMES[0]))


def build(draft: dict) -> dict:
    """A slide from what the model wrote: a layout, and content for the places in it."""
    layout = _BY_ID.get(draft.get("layout"), _BY_ID["content"])
    content = {
        "title": _line(draft.get("title")),
        "body": _lines(draft.get("body")),
        "second": _lines(draft.get("second")),
        "chart": _chart(draft.get("chart")),
        "table": _table(draft.get("table")),
    }
    if layout["id"] in {"chart", "table"} and not content[layout["id"]]:
        layout = _BY_ID["content"]  # The model promised one and did not write it.
    if layout["id"] == "two" and not content["second"]:
        layout = _BY_ID["content"]
    if layout["id"] == "quote" and not content["body"]:
        layout = _BY_ID["section"]
    elements = []
    for box in layout["boxes"]:
        value = content.get(box["slot"])
        if not value:
            continue
        element = {"id": new_id()} | {k: v for k, v in box.items()}
        if box["type"] == "text":
            element |= {"text": value, "size": _fitting(value, box)}
        elif box["type"] == "chart":
            element["chart"] = value
        else:
            element |= value
            element["h"] = min(box["h"], 52 * len(value["rows"]))
        elements.append(element)
    return {
        "id": new_id(),
        "layout": layout["id"],
        "background": layout.get("background"),
        "notes": str(draft.get("notes") or "").strip()[:5000],
        "elements": elements,
    }


def _line(value) -> str:
    return " ".join(str(value or "").split())[:200]


def _lines(value) -> str:
    lines = value if isinstance(value, list) else str(value or "").split("\n")
    texts = (str(line).strip().lstrip("-•*").strip() for line in lines)
    return "\n".join(text[:400] for text in texts if text)


def _fitting(text: str, box: dict) -> int:
    """A smaller size when the text would run out of its box. A letter is about half as wide."""
    size = box["size"]
    while size > 14:
        letters = max(1, int(box["w"] / (size * 0.52)))
        lines = sum(len(line) // letters + 1 for line in text.split("\n"))
        if lines * size * 1.3 <= box["h"]:
            break
        size -= 2
    return size


def _chart(value) -> dict | None:
    if not isinstance(value, dict):
        return None
    categories = [str(c)[:80] for c in value.get("categories") or []][:24]
    series = []
    for one in (value.get("series") or [])[:8]:
        values = [v if isinstance(v, (int, float)) else None for v in one.get("values") or []]
        values = (values + [None] * len(categories))[: len(categories)]
        if any(v is not None for v in values):
            series.append({"name": _line(one.get("name")), "values": values})
    if not categories or not series:
        return None
    kind = value.get("type")
    return {
        "type": kind if kind in CHART_TYPES else "bar",
        "title": _line(value.get("title")),
        "categories": categories,
        "series": series,
    }


CHART_TYPES = ["bar", "horizontal", "stacked", "line", "area", "pie", "doughnut"]


def _table(value) -> dict | None:
    rows = value.get("rows") if isinstance(value, dict) else value
    if not isinstance(rows, list):
        return None
    rows = [[_line(cell) for cell in row][:10] for row in rows if isinstance(row, list) and row]
    if len(rows) < 2:
        return None
    width = max(len(row) for row in rows)
    return {
        "rows": [row + [""] * (width - len(row)) for row in rows][:14],
        "header": True,
        "size": 20,
    }
