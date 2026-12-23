"""Builds spreadsheets and dashboards out of plain tables."""

import re

from .content import new_id
from .converter import escaped
from .material import is_number
from .slides import CHART_TYPES

# Not codes such as 007, and not dates.
_NUMBER = re.compile(r"-?(0|[1-9]\d{0,2}(,\d{3})+|[1-9]\d{0,14})(\.\d{1,12})?")
MEASURES = ["sum", "average", "count", "min", "max"]
_HEADER = {"bl": 1, "bg": {"rgb": "#e6f2f0"}, "vt": 2}


def workbook(sheets: list[dict], *, formulas: bool = True) -> dict:
    """The spreadsheet editor's format, from lists of rows. Text that begins with = is a formula,
    unless it is data that somebody else may have written."""
    made, order = {}, []
    names: set[str] = set()
    for index, sheet in enumerate(sheets, 1):
        pk = f"sheet-{index}"
        name = "".join(c for c in str(sheet.get("name") or "") if c not in "[]:*?/\\")[:31].strip()
        name = name if name and name.lower() not in names else f"Sheet {index}"
        names.add(name.lower())
        cells, widths = {}, {}
        for r, row in enumerate(sheet["rows"]):
            line = {}
            for c, value in enumerate(row):
                if value in (None, ""):
                    continue
                line[str(c)] = _cell(value, formulas) | ({"s": "header"} if r == 0 else {})
                widths[c] = max(widths.get(c, 0), min(50, len(str(value))))
            if line:
                cells[str(r)] = line
        made[pk] = {
            "id": pk,
            "name": name,
            "cellData": cells,
            "rowCount": max(200, len(sheet["rows"]) + 50),
            "columnCount": max(26, max(map(len, sheet["rows"]), default=0) + 6),
            "columnData": {str(c): {"w": max(72, 8 * n + 18)} for c, n in widths.items()},
            "freeze": {"xSplit": 0, "ySplit": 1, "startRow": 1, "startColumn": -1},
        }
        order.append(pk)
    book = {"id": new_id(), "sheetOrder": order, "sheets": made, "styles": {"header": _HEADER}}
    return {"workbook": book, "charts": []}


def _cell(value, formulas: bool) -> dict:
    if isinstance(value, bool):
        return {"v": int(value), "t": 3}
    if is_number(value):
        return {"v": value, "t": 2}
    text = str(value)
    return (
        {"f": text} if formulas and len(text) > 1 and text.startswith("=") else {"v": text, "t": 1}
    )


def data_table(name: str, columns: list[str], rows: list[list]) -> dict:
    """The data of a dashboard. A column is one of numbers when nearly all of it is."""
    width = len(columns)
    rows = [[_plain(v) for v in row][:width] + [None] * (width - len(row)) for row in rows]
    kinds = []
    for index in range(width):
        values = [row[index] for row in rows if row[index] is not None]
        numbers = sum(is_number(value) for value in values)
        kinds.append("number" if numbers and numbers >= 0.8 * len(values) else "text")
    about = [{"name": n, "type": kind} for n, kind in zip(columns, kinds, strict=True)]
    return {"id": new_id(), "name": str(name)[:80] or "Data", "columns": about, "rows": rows}


def _plain(value):
    if value is None or is_number(value):
        return value
    if isinstance(value, bool):
        return "Yes" if value else "No"
    text = str(value).strip()
    if _NUMBER.fullmatch(text):
        return float(text.replace(",", ""))
    return text[:300] or None


def widget(about: dict, data: dict) -> dict:
    kind = about.get("type") if about.get("type") in {"stat", "chart", "table"} else "chart"
    known = {column["name"]: column["type"] for column in data["columns"]}
    value = about.get("value")
    measure = about.get("measure") if about.get("measure") in MEASURES else "sum"
    if known.get(value) != "number":
        measure = "count"  # Names cannot be added up.
    made = {
        "id": new_id(),
        "type": kind,
        "title": str(about.get("title") or "")[:120],
        "data": data["id"],
        "size": {"stat": "small", "table": "wide"}.get(kind, "medium"),
    }
    if kind == "table":
        return made | {"columns": list(known)}
    made |= {"value": value if value in known else next(iter(known)), "measure": measure}
    if kind == "chart":
        chart, group = about.get("chart"), about.get("group")
        made["chart"] = chart if chart in CHART_TYPES else "bar"
        made["group"] = group if group in known else next(iter(known))
    return made


def dashboard_as_sheet(content: dict, title: str) -> dict:
    """For Excel: the data on one sheet, and the figures of each chart with a chart on another."""
    tables = {table["id"]: table for table in content["data"]}
    sheets, charts, numbers = [], [], []
    for at, about in enumerate(content["widgets"]):
        table = tables.get(about.get("data"))
        if table is None or about["type"] not in {"stat", "chart"}:
            continue
        if about["type"] == "stat":
            numbers.append([about["title"], measured(table["rows"], table, about)])
            continue
        groups: dict = {}
        index = _index(table, about["group"])
        for row in table["rows"]:
            groups.setdefault(row[index], []).append(row)
        lines = [
            [str(name if name is not None else "(empty)"), measured(rows, table, about)]
            for name, rows in groups.items()
        ]
        sheets.append(
            {
                "name": f"{at + 1} {about['title']}",
                "rows": [[about["group"], f"{about['measure']} of {about['value']}"], *lines],
            }
        )
        charts.append((len(sheets) - 1, about, len(lines)))
    if numbers:
        sheets.insert(0, {"name": "Figures", "rows": [["Figure", "Value"], *numbers]})
    for table in content["data"]:
        head = [column["name"] for column in table["columns"]]
        sheets.append({"name": table["name"], "rows": [head, *table["rows"]]})
    if not sheets:
        sheets.append({"name": "Dashboard", "rows": [[title]]})
    made = workbook(sheets, formulas=False)
    made["charts"] = [
        {
            "sheet": f"sheet-{place + 1 + bool(numbers)}",
            "type": about["chart"],
            "title": about["title"],
            "range": {"startRow": 0, "endRow": count, "startColumn": 0, "endColumn": 1},
        }
        for place, about, count in charts
    ]
    return made


def _index(table: dict, name: str) -> int:
    names = [column["name"] for column in table["columns"]]
    return names.index(name) if name in names else 0


def measured(rows: list[list], table: dict, about: dict):
    values = [row[_index(table, about["value"])] for row in rows]
    values = [value for value in values if value is not None]
    if about["measure"] == "count":
        return len(values)
    numbers = [value for value in values if is_number(value)]
    if not numbers:
        return None
    if about["measure"] == "average":
        return sum(numbers) / len(numbers)
    return {"sum": sum, "min": min, "max": max}[about["measure"]](numbers)


# --- cards and quizzes as documents


def study_document(kind: str, content: dict, title: str) -> str:
    """Markdown to print: cards as a table, a quiz with its answers on the last page."""
    lines = [f"# {_plain_line(title)}", ""]
    if kind == "cards":
        lines += ["| Question | Answer |", "| --- | --- |"]
        lines += [
            f"| {_plain_line(c['front'])} | {_plain_line(c['back'])} |" for c in content["cards"]
        ]
        return "\n".join(lines)
    letters = "ABCDEFGH"
    for number, question in enumerate(content["questions"], 1):
        lines += [f"**{number}. {_plain_line(question['text'])}**", ""]
        lines += [
            f"- {letters[i]}) {_plain_line(option)}" for i, option in enumerate(question["options"])
        ]
        lines.append("")
    lines += ["## Answers", ""]
    for number, question in enumerate(content["questions"], 1):
        answer = question["options"][question["answer"]]
        lines += [
            f"**{number}. {letters[question['answer']]}) {_plain_line(answer)}** "
            f"{_plain_line(question['explanation'])}",
            "",
        ]
    return "\n".join(lines)


def _plain_line(text: str) -> str:
    return escaped(" ".join(str(text).split()))
