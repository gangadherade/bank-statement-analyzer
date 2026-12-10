"""Bank export parsers. A file is read into a table of text cells, its format is
recognized from the column header row, and its rows are converted to the
ledger's sign rule: money out negative, money in positive, in integer cents."""

from __future__ import annotations

import csv
import datetime as dt
import io
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException

DATE_FORMAT = "%m/%d/%Y"  # how BoA writes dates; XLSX date cells are rendered the same way


class UnrecognizedFormat(Exception):
    """The file can't be read, or doesn't match any known export format."""


@dataclass(frozen=True)
class ParsedRow:
    date: dt.date
    description: str
    amount_cents: int


@dataclass(frozen=True)
class Format:
    bank: str
    account_type: str
    header: tuple[str, ...]  # the leading cells of the column header row
    date_col: str
    description_col: str
    amount_col: str
    issuer_signed: bool  # purchases positive, so amounts must be negated


@dataclass(frozen=True)
class ParsedFile:
    format: Format
    rows: list[ParsedRow]


FORMATS = (
    Format(
        "boa",
        "checking",
        ("Date", "Description", "Amount", "Running Bal."),
        "Date",
        "Description",
        "Amount",
        issuer_signed=False,
    ),
    Format(
        "boa",
        "credit_card",
        ("Posted Date", "Reference Number", "Payee", "Address", "Amount"),
        "Posted Date",
        "Payee",
        "Amount",
        issuer_signed=False,
    ),
    Format(  # business card
        "boa",
        "credit_card",
        (
            "CardHolder Name",
            "Account/Card Number - last 4 digits",
            "Posting Date",
            "Trans. Date",
            "Reference ID",
            "Description",
            "Amount",
        ),
        "Posting Date",
        "Description",
        "Amount",
        issuer_signed=True,
    ),
)


def parse_file(suffix: str, content: bytes) -> ParsedFile:
    """Parse a `.csv` or `.xlsx` export. Raises `UnrecognizedFormat`."""
    reader = READERS.get(suffix.lower())
    if reader is None:
        raise UnrecognizedFormat(f"unsupported file type {suffix!r}")
    return _parse_table(reader(content))


def _parse_table(rows: list[list[str]]) -> ParsedFile:
    """Find the first known header row and parse the rows under it. Rows with
    no amount (BoA's "Beginning balance" line) are not transactions."""
    for header_at, row in enumerate(rows):
        cells = tuple(c.strip() for c in row)
        fmt = next((f for f in FORMATS if cells[: len(f.header)] == f.header), None)
        if fmt is not None:
            parsed = _parse_rows(fmt, list(cells), rows[header_at + 1 :], header_at + 2)
            return ParsedFile(fmt, parsed)
    raise UnrecognizedFormat("no known column headers found")


def _parse_rows(
    fmt: Format, header: list[str], rows: list[list[str]], first_line: int
) -> list[ParsedRow]:
    date_i = header.index(fmt.date_col)
    desc_i = header.index(fmt.description_col)
    amount_i = header.index(fmt.amount_col)
    width = max(date_i, desc_i, amount_i) + 1

    parsed: list[ParsedRow] = []
    for line_no, row in enumerate(rows, start=first_line):
        if not any(cell.strip() for cell in row):
            continue
        if len(row) < width:
            raise UnrecognizedFormat(f"line {line_no}: expected at least {width} columns")
        amount_s = row[amount_i].strip()
        if not amount_s:
            continue
        cents = _cents(amount_s, line_no)
        parsed.append(
            ParsedRow(
                _date(row[date_i].strip(), line_no),
                row[desc_i].strip(),
                -cents if fmt.issuer_signed else cents,
            )
        )
    return parsed


def _date(text: str, line_no: int) -> dt.date:
    try:
        return dt.datetime.strptime(text, DATE_FORMAT).date()
    except ValueError as exc:
        raise UnrecognizedFormat(f"line {line_no}: bad date {text!r}") from exc


def _cents(amount: str, line_no: int) -> int:
    try:
        value = Decimal(amount.replace(",", "").replace("$", ""))
    except InvalidOperation as exc:
        raise UnrecognizedFormat(f"line {line_no}: bad amount {amount!r}") from exc
    return int((value * 100).to_integral_value())


# ---- readers: file bytes -> table of text cells ------------------------------


def _read_csv(content: bytes) -> list[list[str]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise UnrecognizedFormat("not UTF-8 text") from exc
    return list(csv.reader(io.StringIO(text)))


def _read_xlsx(content: bytes) -> list[list[str]]:
    """The first sheet as text cells, written the way the bank's CSV writes them,
    so one parser handles both."""
    try:
        book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except (InvalidFileException, zipfile.BadZipFile, KeyError) as exc:
        raise UnrecognizedFormat("not a readable Excel workbook") from exc
    try:
        sheet = book.worksheets[0]
        return [[_cell_text(v) for v in row] for row in sheet.iter_rows(values_only=True)]
    finally:
        book.close()


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, dt.datetime | dt.date):
        return value.strftime(DATE_FORMAT)
    return str(value)


READERS: dict[str, Callable[[bytes], list[list[str]]]] = {
    ".csv": _read_csv,
    ".xlsx": _read_xlsx,
}
SUPPORTED_SUFFIXES = frozenset(READERS)
