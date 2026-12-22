"""PowerPoint files for the slide editor: texts, pictures, tables, charts and simple shapes.

Animations, SmartArt and drawings are left out. DMDEGPT keeps the original file for that reason.
"""

import re
import uuid
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.enum.dml import MSO_FILL, MSO_THEME_COLOR
from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE, PP_PLACEHOLDER
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.opc.constants import RELATIONSHIP_TYPE
from pptx.oxml.ns import qn

from ..blocks import ParseError
from .common import Pictures, clean
from .pptx_out import HEIGHT, WIDTH

_TITLES = {PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE}
_SMALL = {PP_PLACEHOLDER.DATE, PP_PLACEHOLDER.FOOTER, PP_PLACEHOLDER.SLIDE_NUMBER}
_PLAIN = {PP_PLACEHOLDER.SUBTITLE}
_ALIGN = {PP_ALIGN.CENTER: "center", PP_ALIGN.RIGHT: "right"}
_ANCHOR = {MSO_ANCHOR.MIDDLE: "middle", MSO_ANCHOR.BOTTOM: "bottom"}
_SHAPES = {
    MSO_SHAPE.ROUNDED_RECTANGLE: "roundRect",
    MSO_SHAPE.OVAL: "ellipse",
    MSO_SHAPE.RIGHT_ARROW: "arrow",
}
_CHARTS = (
    ("PIE", "pie"),
    ("DOUGHNUT", "doughnut"),
    ("LINE", "line"),
    ("AREA", "area"),
    ("BAR", "horizontal"),
    ("COLUMN_STACKED", "stacked"),
    ("COLUMN", "bar"),
)
# The names that the slide editor has too. Other colours of a theme get their value.
_NAMED = {"bg1": "background", "tx1": "text", "accent1": "accent"}
_OFFICE = {"lt1": "#ffffff", "dk1": "#000000", "lt2": "#e8e8e8", "dk2": "#0e2841"} | {
    f"accent{n}": color
    for n, color in enumerate(
        ("#156082", "#e97132", "#196b24", "#0f9ed5", "#a02b93", "#4ea72e"), start=1
    )
}
MAX_SLIDES = 500


def read(path: Path, assets: Path) -> dict:
    try:
        deck = Presentation(str(path))
    except Exception as error:
        raise ParseError("This presentation is damaged or protected with a password.") from error
    if len(deck.slides) > MAX_SLIDES:
        raise ParseError(f"This presentation has more than {MAX_SLIDES} slides.")
    pictures = Pictures(assets)
    # Slides of another shape are made to fit, and put in the middle.
    scale = min(WIDTH / deck.slide_width, HEIGHT / deck.slide_height)
    move = (WIDTH - deck.slide_width * scale) / 2, (HEIGHT - deck.slide_height * scale) / 2
    slides = [_slide(slide, pictures, (scale, scale, *move)) for slide in deck.slides]
    theme, colors = _theme(deck)
    for slide in slides:
        for about in (slide, *slide["elements"]):
            for key in {"background", "color", "fill"} & about.keys():
                about[key] = _NAMED.get(about[key]) or colors.get(about[key]) or about[key]
    return {"theme": theme, "slides": slides}


def _theme(deck) -> tuple[dict, dict]:
    """The colours and the font of a presentation, and the values of its named colours."""
    master = deck.slide_master
    values, font = dict(_OFFICE), "Calibri"
    try:
        blob = master.part.part_related_by(RELATIONSHIP_TYPE.THEME).blob
        root = etree.fromstring(blob, etree.XMLParser(resolve_entities=False, no_network=True))
        for one in root.find(f".//{qn('a:clrScheme')}"):
            found = one[0].get("lastClr") or one[0].get("val") or ""
            if re.fullmatch(r"[0-9A-Fa-f]{6}", found):
                values[etree.QName(one).localname] = f"#{found.lower()}"
        latin = root.find(f".//{qn('a:minorFont')}/{qn('a:latin')}")
        font = clean(latin.get("typeface")) or font
    except (KeyError, AttributeError, TypeError, IndexError, etree.XMLSyntaxError):
        pass  # The colours of Office stand in for a theme that cannot be read.
    places = master._element.find(qn("p:clrMap"))
    places = dict(places.attrib) if places is not None else {}
    usual = {"bg1": "lt1", "tx1": "dk1", "bg2": "lt2", "tx2": "dk2"}
    colors = values | {
        name: values.get(places.get(name, at), values[at]) for name, at in usual.items()
    }
    back, text, accent = colors["bg1"], colors["tx1"], colors["accent1"]
    theme = {
        "id": "file",
        "name": "From the file",
        "background": back,
        "surface": _mix(back, text, 0.07),
        "text": text,
        "muted": _mix(back, text, 0.65),
        "accent": accent,
        "onAccent": "#ffffff" if _light(accent) < 0.6 else "#0b1220",
        "series": [colors[f"accent{n}"] for n in range(1, 7)],
        "font": font,
    }
    return theme, colors


def _parts(color: str) -> list[int]:
    return [int(color[at : at + 2], 16) for at in (1, 3, 5)]


def _mix(first: str, second: str, share: float) -> str:
    pairs = zip(_parts(first), _parts(second), strict=True)
    return "#" + "".join(f"{round(a + (b - a) * share):02x}" for a, b in pairs)


def _light(color: str) -> float:
    red, green, blue = _parts(color)
    return (0.299 * red + 0.587 * green + 0.114 * blue) / 255


def _slide(slide, pictures, place) -> dict:
    made = {"id": uuid.uuid4().hex[:8], "layout": "free", "notes": "", "elements": []}
    fill = slide.background.fill
    if fill.type == MSO_FILL.SOLID and (color := _color(fill.fore_color)):
        made["background"] = color
    if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
        made["notes"] = clean(slide.notes_slide.notes_text_frame.text)
    made["elements"] = [e for shape in slide.shapes for e in _shape(shape, pictures, place)]
    return made


def _shape(shape, pictures, place) -> list[dict]:
    if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
        inner = _inside(shape, place)
        return [e for child in shape.shapes for e in _shape(child, pictures, inner)]
    if shape.left is None or shape.width is None:
        return []
    across, down, left, top = place
    element = {
        "id": uuid.uuid4().hex[:8],
        "x": round(shape.left * across + left, 1),
        "y": round(shape.top * down + top, 1),
        "w": round(max(4, shape.width * across), 1),
        "h": round(max(4, shape.height * down), 1),
    }
    kind = shape.placeholder_format.type if shape.is_placeholder else None
    if kind in _SMALL:
        return []
    if getattr(shape, "has_chart", False) and shape.has_chart:
        chart = _chart(shape.chart)
        return [element | {"type": "chart", "chart": chart}] if chart else []
    if getattr(shape, "has_table", False) and shape.has_table:
        rows = [[clean(cell.text) for cell in row.cells] for row in shape.table.rows]
        about = {"type": "table", "rows": rows, "header": shape.table.first_row, "size": 18}
        return [element | about]
    if hasattr(shape, "image"):
        try:
            name = pictures.add(shape.image.blob)
        except (ValueError, KeyError):  # The picture is only a link.
            name = None
        alt = shape._element.nvPicPr.cNvPr.get("descr") or ""
        return [element | {"type": "image", "asset": name, "alt": alt}] if name else []
    if shape.shape_type == MSO_SHAPE_TYPE.LINE:
        return [element | {"type": "shape", "shape": "line", "stroke": "accent"}]
    text = _text(shape, kind)
    if shape.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE:
        name = _SHAPES.get(shape.auto_shape_type, "rect")
        fill = _fill(shape)
        if fill:
            look = {"align": "center", "valign": "middle"} if not text else {}
            if fill == "accent" and text.get("color") == "text":
                text["color"] = "onAccent"  # What PowerPoint writes on its shapes.
            return [element | look | text | {"type": "shape", "shape": name, "fill": fill}]
    if not text:
        return []
    if fill := _fill(shape):
        text["fill"] = fill
    return [element | text | {"type": "text"}]


def _inside(group, place):
    """How positions within a group translate into positions on the slide."""
    across, down, left, top = place
    transform = group._element.grpSpPr.find(qn("a:xfrm"))
    if transform is None or transform.find(qn("a:chExt")) is None:
        return place
    start, size = transform.find(qn("a:chOff")), transform.find(qn("a:chExt"))
    wide, high = int(size.get("cx")) or 1, int(size.get("cy")) or 1
    x, y = group.width / wide, group.height / high
    return (
        across * x,
        down * y,
        left + (group.left - int(start.get("x")) * x) * across,
        top + (group.top - int(start.get("y")) * y) * down,
    )


def _text(shape, kind) -> dict:
    if not shape.has_text_frame or not shape.text_frame.text.strip():
        return {}
    frame = shape.text_frame
    paragraphs = [p for p in frame.paragraphs if p.text.strip()]
    runs = [run for p in paragraphs for run in p.runs]
    first = runs[0] if runs else None
    size = next((run.font.size.pt for run in runs if run.font.size), None)
    is_title = kind in _TITLES
    is_body = kind is not None and not is_title and kind not in _PLAIN
    bullets = is_body or any(p._p.find(f".//{qn('a:buChar')}") is not None for p in paragraphs)
    if any(p._p.find(f".//{qn('a:buNone')}") is not None for p in paragraphs):
        bullets = False
    lines = ["\t" * p.level + clean(p.text).replace("\v", " ") for p in frame.paragraphs]
    found = {
        "role": "title" if is_title else "body" if is_body else "text",
        "text": "\n".join(lines).strip("\n"),
        "size": round((size or (32 if is_title else 18)) / 0.75, 1),
        "bold": bool(first and all(run.font.bold for run in runs)),
        "italic": bool(first and all(run.font.italic for run in runs)),
        "align": _ALIGN.get(paragraphs[0].alignment, "left"),
        "valign": _ANCHOR.get(frame.vertical_anchor, "top"),
        "bullets": bullets,
        "color": (_color(first.font.color) if first else None) or "text",
    }
    return found


def _fill(shape) -> str | None:
    try:
        if shape.fill.type == MSO_FILL.SOLID:
            return _color(shape.fill.fore_color) or "accent"
    except (TypeError, AttributeError, NotImplementedError):
        pass
    # A shape without a colour of its own takes that of the theme.
    style = shape._element.find(qn("p:style"))
    has_none = shape._element.spPr.find(qn("a:noFill")) is not None
    return "accent" if style is not None and not has_none else None


_SCHEME = {
    MSO_THEME_COLOR.BACKGROUND_1: "bg1",
    MSO_THEME_COLOR.BACKGROUND_2: "bg2",
    MSO_THEME_COLOR.TEXT_1: "tx1",
    MSO_THEME_COLOR.TEXT_2: "tx2",
    MSO_THEME_COLOR.LIGHT_1: "lt1",
    MSO_THEME_COLOR.LIGHT_2: "lt2",
    MSO_THEME_COLOR.DARK_1: "dk1",
    MSO_THEME_COLOR.DARK_2: "dk2",
} | {getattr(MSO_THEME_COLOR, f"ACCENT_{n}"): f"accent{n}" for n in range(1, 7)}


def _color(color) -> str | None:
    """A value, or the name of a colour of the theme."""
    if color is None or not color.type:
        return None
    try:
        return f"#{str(color.rgb).lower()}"
    except AttributeError:
        return _SCHEME.get(color.theme_color)


def _chart(chart) -> dict | None:
    name = chart.chart_type.name
    kind = next((ours for theirs, ours in _CHARTS if name.startswith(theirs)), None)
    if kind is None or not chart.plots:
        return None
    plot = chart.plots[0]
    title = ""
    if chart.has_title and chart.chart_title.has_text_frame:
        title = clean(chart.chart_title.text_frame.text)
    return {
        "type": kind,
        "title": title,
        "categories": [clean(category) for category in plot.categories],
        "series": [
            {"name": clean(one.name), "values": [v for v in one.values]} for one in plot.series
        ],
    }
