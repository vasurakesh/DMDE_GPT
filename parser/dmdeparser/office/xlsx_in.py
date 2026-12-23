"""Excel and CSV files for the spreadsheet editor."""

import csv
import datetime
import io
import json
from pathlib import Path

import openpyxl
from openpyxl.styles.numbers import BUILTIN_FORMATS
from openpyxl.utils.datetime import to_excel
from openpyxl.worksheet.formula import ArrayFormula

from ..blocks import ParseError
from ..markup import read_text
from .common import clean

MAX_CELLS = 300_000
_HORIZONTAL = {"left": 1, "center": 2, "right": 3, "justify": 4}
_VERTICAL = {"top": 1, "center": 2, "bottom": 3}
_LINES = {
    "thin": 1,
    "hair": 2,
    "dotted": 3,
    "dashed": 4,
    "dashDot": 5,
    "dashDotDot": 6,
    "double": 7,
    "medium": 8,
    "mediumDashed": 9,
    "mediumDashDot": 10,
    "mediumDashDotDot": 11,
    "slantDashDot": 12,
    "thick": 13,
}


def read(path: Path, assets: Path) -> dict:
    try:
        with path.open("rb") as file:
            book = openpyxl.load_workbook(file, keep_links=False)
        with path.open("rb") as file:
            # A second time for the results of the formulas, as they were last saved.
            results = openpyxl.load_workbook(file, data_only=True, keep_links=False)
    except Exception as error:
        raise ParseError("This spreadsheet is damaged or protected with a password.") from error
    reader = _Reader()
    sheets, filters = {}, {}
    for index, sheet in enumerate(book.worksheets, 1):
        pk = f"sheet-{index}"
        sheets[pk] = reader.sheet(sheet, results[sheet.title], pk)
        if sheet.auto_filter.ref:
            left, top, right, bottom = openpyxl.utils.range_boundaries(sheet.auto_filter.ref)
            filters[pk] = {"ref": _area(top, left, bottom, right), "filterColumns": []}
    resources = []
    if filters:
        resources = [{"name": "SHEET_FILTER_PLUGIN", "data": json.dumps(filters)}]
    return {"workbook": _workbook(sheets, reader.styles, resources), "charts": []}


def read_csv(path: Path) -> dict:
    text = read_text(path)
    try:
        dialect = csv.Sniffer().sniff(text[:20_000], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    cells: dict[str, dict] = {}
    count = 0
    for row, line in enumerate(csv.reader(io.StringIO(text), dialect)):
        for column, value in enumerate(line):
            if value != "":
                count += 1
                cells.setdefault(str(row), {})[str(column)] = _plain(value)
        if count > MAX_CELLS:
            raise ParseError(f"This table has more than {MAX_CELLS:,} cells.")
    sheet = {"id": "sheet-1", "name": "Sheet1", "cellData": cells, **_size(cells)}
    return {"workbook": _workbook({"sheet-1": sheet}, {}, []), "charts": []}


def _plain(value: str) -> dict:
    """A number only if writing it again gives the same text, so that 007 stays as it is."""
    text = value.strip()
    try:
        number = float(text)
        if number.is_integer() and "." not in text and "e" not in text.lower():
            number = int(text)
            if str(number) == text and abs(number) < 10**15:
                return {"v": number, "t": 2}
        elif "." in text and "e" not in text.lower() and not text.startswith(("0", "-0")):
            return {"v": number, "t": 2}
        elif text.startswith(("0.", "-0.")):
            return {"v": number, "t": 2}
    except (ValueError, OverflowError):
        pass
    return {"v": clean(value), "t": 1}


def _workbook(sheets: dict, styles: dict, resources: list) -> dict:
    return {
        "id": "workbook",
        "name": "",
        "appVersion": "1.6.3",
        "locale": "enUS",
        "styles": styles,
        "sheetOrder": list(sheets),
        "sheets": sheets,
        "resources": resources,
    }


def _size(cells: dict) -> dict:
    """Some empty room to go on writing in."""
    columns = [int(column) for line in cells.values() for column in line]
    return {
        "rowCount": max(200, max(map(int, cells), default=0) + 51),
        "columnCount": max(26, max(columns, default=0) + 6),
    }


def _area(top: int, left: int, bottom: int, right: int) -> dict:
    """openpyxl counts from 1, and the editor from 0."""
    return {
        "startRow": top - 1,
        "endRow": bottom - 1,
        "startColumn": left - 1,
        "endColumn": right - 1,
    }


class _Reader:
    def __init__(self):
        self.styles: dict[str, dict] = {}
        self.known: dict[str, str] = {}
        self.count = 0

    def sheet(self, sheet, results, pk: str) -> dict:
        cells: dict[str, dict] = {}
        for row in sheet.iter_rows():
            for cell in row:
                if cell.value is None and not cell.has_style:
                    continue
                self.count += 1
                if self.count > MAX_CELLS:
                    raise ParseError(f"This spreadsheet has more than {MAX_CELLS:,} cells.")
                made = self._cell(cell, results.cell(cell.row, cell.column).value)
                if made:
                    cells.setdefault(str(cell.row - 1), {})[str(cell.column - 1)] = made
        made = {
            "id": pk,
            "name": sheet.title,
            "cellData": cells,
            **_size(cells),
            "hidden": int(sheet.sheet_state != "visible"),
            "mergeData": [
                _area(m.min_row, m.min_col, m.max_row, m.max_col) for m in sheet.merged_cells.ranges
            ],
            "columnData": self._columns(sheet),
            "rowData": {
                str(number - 1): {"h": round(row.height / 0.75)} | ({"hd": 1} if row.hidden else {})
                for number, row in sheet.row_dimensions.items()
                if row.height
            },
        }
        if sheet.freeze_panes:
            row, column = openpyxl.utils.cell.coordinate_to_tuple(sheet.freeze_panes)
            made["freeze"] = {
                "xSplit": column - 1,
                "ySplit": row - 1,
                "startRow": row - 1 if row > 1 else -1,
                "startColumn": column - 1 if column > 1 else -1,
            }
        return made

    def _columns(self, sheet) -> dict:
        columns = {}
        for about in sheet.column_dimensions.values():
            if not about.width or not about.min:
                continue
            # One entry can stand for thousands of empty columns.
            for column in range(about.min, min(about.max, about.min + 200) + 1):
                columns[str(column - 1)] = {"w": round(about.width * 7)} | (
                    {"hd": 1} if about.hidden else {}
                )
        return columns

    def _cell(self, cell, result) -> dict:
        made: dict = {}
        value = cell.value
        if isinstance(value, ArrayFormula):
            value = value.text
        if cell.data_type == "f" and value:
            made["f"] = str(value)
            value = result
        if isinstance(value, bool):
            made |= {"v": int(value), "t": 3}
        elif isinstance(value, (int, float)):
            made |= {"v": value, "t": 2}
        elif isinstance(value, (datetime.datetime, datetime.date, datetime.time)):
            made |= {"v": to_excel(value), "t": 2}
        elif isinstance(value, datetime.timedelta):
            made |= {"v": value.total_seconds() / 86400, "t": 2}
        elif value is not None:
            made |= {"v": clean(value), "t": 1}
        if cell.has_style and (style := self._style(cell)):
            made["s"] = style
        return made

    def _style(self, cell) -> str | None:
        font, fill, place = cell.font, cell.fill, cell.alignment
        style: dict = {}
        if font.name and font.name != "Calibri":
            style["ff"] = font.name
        if font.sz and font.sz != 11:
            style["fs"] = font.sz
        style |= {key: 1 for key, on in (("bl", font.b), ("it", font.i)) if on}
        style |= {key: {"s": 1} for key, on in (("ul", font.u), ("st", font.strike)) if on}
        if color := _color(font.color):
            style["cl"] = {"rgb": color}
        if fill.fill_type == "solid" and (color := _color(fill.fgColor)):
            style["bg"] = {"rgb": color}
        if place.horizontal in _HORIZONTAL:
            style["ht"] = _HORIZONTAL[place.horizontal]
        if place.vertical in _VERTICAL and place.vertical != "bottom":
            style["vt"] = _VERTICAL[place.vertical]
        if place.wrap_text:
            style["tb"] = 3
        if cell.number_format and cell.number_format != BUILTIN_FORMATS[0]:
            style["n"] = {"pattern": cell.number_format}
        lines = {}
        for key, name in (("t", "top"), ("b", "bottom"), ("l", "left"), ("r", "right")):
            line = getattr(cell.border, name)
            if line is not None and line.style in _LINES:
                color = _color(line.color) or "#000000"
                lines[key] = {"s": _LINES[line.style], "cl": {"rgb": color}}
        if lines:
            style["bd"] = lines
        if not style:
            return None
        key = json.dumps(style, sort_keys=True)
        if key not in self.known:
            self.known[key] = f"s{len(self.known) + 1}"
            self.styles[self.known[key]] = style
        return self.known[key]


# Office's own colours for the numbers that a file uses instead of a colour.
_THEME = "FFFFFF 000000 E7E6E6 44546A 4472C4 ED7D31 A5A5A5 FFC000 5B9BD5 70AD47".split()


def _color(color) -> str | None:
    if color is None:
        return None
    if color.type == "rgb" and isinstance(color.rgb, str) and len(color.rgb) == 8:
        return f"#{color.rgb[2:].lower()}"
    if color.type == "theme" and color.theme < len(_THEME):
        base = _THEME[color.theme]
        if color.theme == 1 and not color.tint:
            return None
        parts = [int(base[i : i + 2], 16) for i in (0, 2, 4)]
        if color.tint and color.tint > 0:
            parts = [round(c + (255 - c) * color.tint) for c in parts]
        elif color.tint:
            parts = [round(c * (1 + color.tint)) for c in parts]
        return "#" + "".join(f"{c:02x}" for c in parts)
    if color.type == "indexed":
        table = openpyxl.styles.colors.COLOR_INDEX
        if color.indexed < len(table) and color.indexed != 64:
            return f"#{table[color.indexed][2:].lower()}"
    return None
