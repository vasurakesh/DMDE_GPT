"""Spreadsheets and CSV files. Each sheet becomes a section, and its rows become tables."""

import csv
import io
from pathlib import Path

import openpyxl

from .blocks import Block, ParsedDocument, ParseError, table_markdown
from .markup import read_text

ROWS_PER_BLOCK = 25
MAX_ROWS = 200_000


def parse_sheet(path: Path) -> ParsedDocument:
    try:
        # An open file, because openpyxl goes by the extension and uploads are stored without one.
        # data_only gives the results of formulas as they were last saved. Nothing is calculated.
        book = openpyxl.load_workbook(
            path.open("rb"), read_only=True, data_only=True, keep_links=False
        )
    except Exception as error:
        raise ParseError("This spreadsheet is damaged or protected with a password.") from error
    blocks: list[Block] = []
    for sheet in book.worksheets:
        blocks.append(Block("heading", sheet.title, level=1))
        blocks += row_blocks([[_show(c) for c in row] for row in sheet.iter_rows(values_only=True)])
    properties = book.properties
    metadata = {"title": properties.title, "author": properties.creator}
    return ParsedDocument(blocks, metadata={k: str(v) for k, v in metadata.items() if v})


def parse_csv(path: Path) -> ParsedDocument:
    text = read_text(path)
    try:
        dialect = csv.Sniffer().sniff(text[:20_000], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    try:
        rows = list(csv.reader(io.StringIO(text), dialect))
    except csv.Error as error:
        raise ParseError("This CSV file is damaged.") from error
    return ParsedDocument(row_blocks(rows))


def row_blocks(rows: list[list[str]]) -> list[Block]:
    """Tables of a few rows each. All repeat the heading row and say which rows they hold."""
    if len(rows) > MAX_ROWS:
        raise ParseError(f"This table has more than {MAX_ROWS:,} rows.")
    numbered = [(n, _trim(row)) for n, row in enumerate(rows, 1)]
    numbered = [(n, row) for n, row in numbered if any(row)]
    if not numbered:
        return []
    # The heading is the first row that is about as wide as the table. Titles above it are text.
    width = max(len(row) for _, row in numbered[:50])
    start = next(
        (i for i, (_, row) in enumerate(numbered) if sum(map(bool, row)) >= max(2, width * 0.6)), 0
    )
    blocks = [Block("text", " ".join(filter(None, row))) for _, row in numbered[:start]]
    heading, body = numbered[start][1], numbered[start + 1 :]
    if not body:
        return [*blocks, Block("text", " ".join(filter(None, heading)))]
    for at in range(0, len(body), ROWS_PER_BLOCK):
        part = body[at : at + ROWS_PER_BLOCK]
        table = table_markdown([["Row", *heading], *([str(n), *row] for n, row in part)])
        blocks.append(Block("table", table))
    return blocks


def _trim(row: list[str]) -> list[str]:
    row = [" ".join(cell.split()) for cell in row]
    while row and not row[-1]:
        row.pop()
    return row


def _show(value) -> str:
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return (
            value.isoformat(sep=" ").removesuffix(" 00:00:00")
            if hasattr(value, "hour") and hasattr(value, "year")
            else value.isoformat()
        )
    if isinstance(value, float):
        return f"{value:.10g}"
    return str(value)
