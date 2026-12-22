"""Excel and CSV files from the spreadsheet editor, whose format is that of Univer."""

import csv
import json
import re
from pathlib import Path

import xlsxwriter
from openpyxl.formula.translate import Translator
from openpyxl.utils import get_column_letter

from .common import clean, number, rgb

_HORIZONTAL = {1: "left", 2: "center", 3: "right", 4: "justify"}
_VERTICAL = {1: "top", 2: "vcenter", 3: "bottom"}
# Univer's names for lines, as numbers of XlsxWriter.
_LINES = {1: 1, 2: 7, 3: 4, 4: 3, 5: 9, 6: 11, 7: 6, 8: 2, 9: 8, 10: 10, 11: 12, 12: 13, 13: 5}
_CHARTS = {
    "bar": {"type": "column"},
    "horizontal": {"type": "bar"},
    "stacked": {"type": "column", "subtype": "stacked"},
    "line": {"type": "line"},
    "area": {"type": "area"},
    "pie": {"type": "pie"},
    "doughnut": {"type": "doughnut"},
    "scatter": {"type": "scatter"},
}
SERIES = ["#0f766e", "#d97706", "#4f46e5", "#be185d", "#65a30d", "#0369a1", "#7c3aed", "#b45309"]


def write(content: dict, path: Path, *, title: str, assets: Path):
    options = {"strings_to_formulas": False, "strings_to_urls": False, "strings_to_numbers": False}
    with xlsxwriter.Workbook(path, options) as book:
        book.set_properties({"title": clean(title), "author": clean(content.get("author"))})
        _Writer(book, content).write()


class _Writer:
    def __init__(self, book, content: dict):
        self.book, self.content = book, content
        self.workbook = content.get("workbook") or {}
        self.styles = self.workbook.get("styles") or {}
        self.formats: dict[str, object] = {}

    def write(self):
        names: dict[str, str] = {}
        for sheet in sheets_of(self.workbook):
            names[sheet["id"]] = _sheet_name(sheet.get("name"), set(names.values()))
        if not names:
            self.book.add_worksheet()
        filters = filters_of(self.workbook)
        for sheet in sheets_of(self.workbook):
            made = self.book.add_worksheet(names[sheet["id"]])
            self._sheet(made, sheet)
            if area := filters.get(sheet["id"]):
                made.autofilter(*_area(area))
            if sheet.get("hidden"):
                made.hide()
            charts = [c for c in self.content.get("charts") or [] if c.get("sheet") == sheet["id"]]
            for index, chart in enumerate(charts):
                self._chart(made, sheet, names[sheet["id"]], chart, index)

    def _sheet(self, made, sheet: dict):
        for column, about in _numbered(sheet.get("columnData")):
            hidden = {"hidden": True} if about.get("hd") else {}
            if about.get("w") or hidden:
                made.set_column_pixels(column, column, about.get("w") or 72, None, hidden)
        for row, about in _numbered(sheet.get("rowData")):
            hidden = {"hidden": True} if about.get("hd") else {}
            if about.get("h") or hidden:
                made.set_row_pixels(row, about.get("h") or 20, None, hidden)
        freeze = sheet.get("freeze") or {}
        if number(freeze.get("ySplit")) > 0 or number(freeze.get("xSplit")) > 0:
            made.freeze_panes(int(number(freeze.get("ySplit"))), int(number(freeze.get("xSplit"))))
        cells = sheet.get("cellData") or {}
        for area in sheet.get("mergeData") or []:
            top, left, bottom, right = _area(area)
            if (top, left) != (bottom, right):
                cell = (cells.get(str(top)) or {}).get(str(left)) or {}
                made.merge_range(top, left, bottom, right, "", self._format(cell.get("s")))
        formulas = formulas_of(cells)
        for row, line in _numbered(cells):
            for column, cell in _numbered(line):
                self._cell(made, row, column, cell, formulas.get((row, column)))

    def _cell(self, made, row, column, cell, formula):
        look, value = self._format(cell.get("s")), cell.get("v")
        if value is None and (text := rich_text(cell)):
            value = text
        if formula:
            made.write_formula(row, column, formula, look, value if value is not None else 0)
        elif value is None or value == "":
            made.write_blank(row, column, None, look)
        elif cell.get("t") == 3:
            made.write_boolean(row, column, value in {1, "1", "TRUE", "true"}, look)
        elif isinstance(value, (int, float)) and cell.get("t") not in {1, 4}:
            made.write_number(row, column, value, look)
        elif cell.get("t") == 2 and _is_number(value):
            made.write_number(row, column, float(value), look)
        else:
            made.write_string(row, column, clean(value)[:32767], look)

    def _format(self, style):
        if isinstance(style, str):
            style = self.styles.get(style)
        if not style:
            return None
        key = repr(style)
        if key not in self.formats:
            self.formats[key] = self.book.add_format(self._properties(style))
        return self.formats[key]

    def _properties(self, style: dict) -> dict:
        made: dict = {}
        if style.get("ff"):
            made["font_name"] = clean(style["ff"]).split(",")[0].strip("\"' ")
        if style.get("fs"):
            made["font_size"] = number(style["fs"], 11)
        made |= {name: True for key, name in (("bl", "bold"), ("it", "italic")) if style.get(key)}
        if (style.get("ul") or {}).get("s"):
            made["underline"] = 1
        if (style.get("st") or {}).get("s"):
            made["font_strikeout"] = True
        if color := rgb((style.get("cl") or {}).get("rgb")):
            made["font_color"] = f"#{color}"
        if color := rgb((style.get("bg") or {}).get("rgb")):
            made["bg_color"] = f"#{color}"
        if style.get("ht") in _HORIZONTAL:
            made["align"] = _HORIZONTAL[style["ht"]]
        if style.get("vt") in _VERTICAL:
            made["valign"] = _VERTICAL[style["vt"]]
        if style.get("tb") == 3:
            made["text_wrap"] = True
        if pattern := (style.get("n") or {}).get("pattern"):
            made["num_format"] = clean(pattern)
        for key, name in (("t", "top"), ("b", "bottom"), ("l", "left"), ("r", "right")):
            if line := (style.get("bd") or {}).get(key):
                made[name] = _LINES.get(line.get("s"), 1)
                made[f"{name}_color"] = f"#{rgb((line.get('cl') or {}).get('rgb'), '000000')}"
        return made

    def _chart(self, made, sheet, name, about, index):
        top, left, bottom, right = _area(about.get("range") or {})
        if right <= left or bottom <= top or about.get("type") not in _CHARTS:
            return
        chart = self.book.add_chart(_CHARTS[about["type"]])
        is_round = about["type"] in {"pie", "doughnut"}
        cells = [
            (column, cell)
            for row, line in _numbered(sheet.get("cellData"))
            if top < row <= bottom
            for column, cell in _numbered(line)
        ]
        # A column of words has nothing to draw. The page leaves it out as well.
        drawn = sorted({c for c, cell in cells if left < c <= right and _is_number(cell.get("v"))})
        drawn = drawn or list(range(left + 1, right + 1))
        if is_round:
            drawn = drawn[:1]
        for place, column in enumerate(drawn):
            series = {
                "name": [name, top, column],
                "categories": [name, top + 1, left, bottom, left],
                "values": [name, top + 1, column, bottom, column],
            }
            if is_round:
                count = bottom - top
                series["points"] = [
                    {"fill": {"color": SERIES[n % len(SERIES)]}} for n in range(count)
                ]
            else:
                color = SERIES[place % len(SERIES)]
                kind = "line" if about["type"] == "line" else "fill"
                series[kind] = {"color": color}
            chart.add_series(series)
        chart.set_title({"name": clean(about["title"])} if about.get("title") else {"none": True})
        if not is_round and len(drawn) == 1:
            chart.set_legend({"none": True})
        chart.set_size({"width": 560, "height": 320})
        columns = [c for _, line in _numbered(sheet.get("cellData")) for c, _ in _numbered(line)]
        made.insert_chart(1 + index * 17, max(columns, default=0) + 2, chart)


def write_csv(content: dict, path: Path):
    """The first visible sheet, as the values that a person sees."""
    workbook = content.get("workbook") or {}
    sheet = next((s for s in sheets_of(workbook) if not s.get("hidden")), None)
    rows = values_of(sheet) if sheet else []
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        csv.writer(file).writerows(rows)


def values_of(sheet: dict) -> list[list]:
    cells = {
        (row, column): cell
        for row, line in _numbered(sheet.get("cellData"))
        for column, cell in _numbered(line)
        if cell.get("v") not in {None, ""} or rich_text(cell)
    }
    if not cells:
        return []
    height, width = max(r for r, _ in cells) + 1, max(c for _, c in cells) + 1
    rows = [[""] * width for _ in range(height)]
    for (row, column), cell in cells.items():
        value = cell.get("v") if cell.get("v") is not None else rich_text(cell)
        rows[row][column] = bool(value) if cell.get("t") == 3 else value
    return rows


def sheets_of(workbook: dict) -> list[dict]:
    sheets = workbook.get("sheets") or {}
    order = [pk for pk in workbook.get("sheetOrder") or [] if pk in sheets]
    return [sheets[pk] | {"id": pk} for pk in order]


def filters_of(workbook: dict) -> dict[str, dict]:
    for resource in workbook.get("resources") or []:
        if resource.get("name") == "SHEET_FILTER_PLUGIN" and resource.get("data"):
            data = json.loads(resource["data"])
            return {pk: about["ref"] for pk, about in data.items() if (about or {}).get("ref")}
    return {}


def formulas_of(cells: dict) -> dict[tuple[int, int], str]:
    """Univer writes a formula that was filled down once, and refers to it from the other cells."""
    found, origins = {}, {}
    everything = [
        (row, column, cell) for row, line in _numbered(cells) for column, cell in _numbered(line)
    ]
    for row, column, cell in everything:
        if formula := cell.get("f"):
            found[row, column] = str(formula)
            if cell.get("si"):
                origins[cell["si"]] = (row, column, str(formula))
    for row, column, cell in everything:
        if not cell.get("f") and cell.get("si") in origins:
            top, left, formula = origins[cell["si"]]
            start, end = _name(top, left), _name(row, column)
            found[row, column] = Translator(formula, start).translate_formula(end)
    return found


def rich_text(cell: dict) -> str:
    body = (cell.get("p") or {}).get("body") or {}
    return (body.get("dataStream") or "").replace("\r\n", "").replace("\r", "\n").rstrip("\n")


def _name(row: int, column: int) -> str:
    return f"{get_column_letter(column + 1)}{row + 1}"


def _numbered(items) -> list[tuple[int, dict]]:
    pairs = enumerate(items) if isinstance(items, list) else (items or {}).items()
    found = [(int(key), value) for key, value in pairs if value and str(key).isdigit()]
    return sorted(found, key=lambda pair: pair[0])


def _area(area: dict) -> tuple[int, int, int, int]:
    names = ("startRow", "startColumn", "endRow", "endColumn")
    top, left, bottom, right = (int(number(area.get(name))) for name in names)
    return top, left, max(top, bottom), max(left, right)


def _is_number(value) -> bool:
    try:
        float(value)
        return True
    except (TypeError, ValueError):
        return False


def _sheet_name(name, used: set[str]) -> str:
    base = re.sub(r"[\[\]:*?/\\]", " ", clean(name)).strip().strip("'")[:31] or "Sheet"
    made, count = base, 2
    while made.lower() in {n.lower() for n in used}:
        made = f"{base[:27]} {count}"
        count += 1
    return made
