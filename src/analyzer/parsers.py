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


class MappingMismatch(UnrecognizedFormat):
    """A custom column mapping doesn't fit the file."""


@dataclass(frozen=True)
class ParsedRow:
    date: dt.date
    description: str
    amount_cents: int


@dataclass(frozen=True)
class Columns:
    """Which columns hold a transaction's date, description and amount. The
    amount is either one signed column (money out negative) or separate debit
    and credit columns, read as money out and money in whatever their sign."""

    date: str
    description: str
    amount: str | None = None
    debit: str | None = None
    credit: str | None = None

    def names(self) -> list[str]:
        return [
            c for c in (self.date, self.description, self.amount, self.debit, self.credit) if c
        ]


@dataclass(frozen=True)
class Format:
    bank: str
    account_type: str
    header: tuple[str, ...]  # the leading cells of the column header row
    columns: Columns
    issuer_signed: bool  # purchases positive, so amounts must be negated


@dataclass(frozen=True)
class ParsedFile:
    format: Format | None  # None when read through a custom column mapping
    rows: list[ParsedRow]


FORMATS = (
    Format(
        "boa",
        "checking",
        ("Date", "Description", "Amount", "Running Bal."),
        Columns("Date", "Description", "Amount"),
        issuer_signed=False,
    ),
    Format(
        "boa",
        "credit_card",
        ("Posted Date", "Reference Number", "Payee", "Address", "Amount"),
        Columns("Posted Date", "Payee", "Amount"),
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
        Columns("Posting Date", "Description", "Amount"),
        issuer_signed=True,
    ),
)


def parse_file(suffix: str, content: bytes, mapping: Columns | None = None) -> ParsedFile:
    """Parse a `.csv` or `.xlsx` export: through `mapping` when given, otherwise
    by recognizing a known format. Raises `UnrecognizedFormat`, or its subclass
    `MappingMismatch` when the mapping doesn't fit the file."""
    reader = READERS.get(suffix.lower())
    if reader is None:
        raise UnrecognizedFormat(f"unsupported file type {suffix!r}")
    table = reader(content)
    if mapping is not None:
        return _parse_mapped(mapping, table)
    return _parse_known(table)


def _parse_known(rows: list[list[str]]) -> ParsedFile:
    """Find the first known header row and parse the rows under it."""
    for header_at, row in enumerate(rows):
        cells = [c.strip() for c in row]
        fmt = next((f for f in FORMATS if tuple(cells[: len(f.header)]) == f.header), None)
        if fmt is not None:
            parsed = _parse_rows(
                fmt.columns, fmt.issuer_signed, cells, rows[header_at + 1 :], header_at + 2
            )
            return ParsedFile(fmt, parsed)
    raise UnrecognizedFormat("no known column headers found")


def _parse_mapped(mapping: Columns, rows: list[list[str]]) -> ParsedFile:
    """Find the first row holding every mapped column name and parse the rows
    under it."""
    wanted = mapping.names()
    for header_at, row in enumerate(rows):
        cells = [c.strip() for c in row]
        if all(name in cells for name in wanted):
            parsed = _parse_rows(mapping, False, cells, rows[header_at + 1 :], header_at + 2)
            return ParsedFile(None, parsed)
    found = {c.strip() for row in rows for c in row}
    missing = ", ".join(repr(n) for n in wanted if n not in found)
    if not missing:  # each name is somewhere, but never all in one row
        missing = ", ".join(repr(n) for n in wanted)
        raise MappingMismatch(f"no single header row has all of the columns {missing}")
    raise MappingMismatch(f"column(s) {missing} not found in the file")


def _parse_rows(
    columns: Columns,
    issuer_signed: bool,
    header: list[str],
    rows: list[list[str]],
    first_line: int,
) -> list[ParsedRow]:
    """Rows with no amount (BoA's "Beginning balance" line, a trailing row of
    empty cells) are not transactions."""
    date_i = header.index(columns.date)
    desc_i = header.index(columns.description)
    amount_i = header.index(columns.amount) if columns.amount else None
    debit_i = header.index(columns.debit) if columns.debit else None
    credit_i = header.index(columns.credit) if columns.credit else None
    width = max(i for i in (date_i, desc_i, amount_i, debit_i, credit_i) if i is not None) + 1

    parsed: list[ParsedRow] = []
    for line_no, row in enumerate(rows, start=first_line):
        if not any(cell.strip() for cell in row):
            continue
        if len(row) < width:
            raise UnrecognizedFormat(f"line {line_no}: expected at least {width} columns")
        cents = _row_cents(row, amount_i, debit_i, credit_i, line_no)
        if cents is None:
            continue
        parsed.append(
            ParsedRow(
                _date(row[date_i].strip(), line_no),
                row[desc_i].strip(),
                -cents if issuer_signed else cents,
            )
        )
    return parsed


def _row_cents(
    row: list[str],
    amount_i: int | None,
    debit_i: int | None,
    credit_i: int | None,
    line_no: int,
) -> int | None:
    """The row's amount under the common sign rule, or None if it has none."""
    if amount_i is not None:
        text = row[amount_i].strip()
        return _cents(text, line_no) if text else None
    assert debit_i is not None and credit_i is not None
    debit_s, credit_s = row[debit_i].strip(), row[credit_i].strip()
    if not debit_s and not credit_s:
        return None
    debit = abs(_cents(debit_s, line_no)) if debit_s else 0
    credit = abs(_cents(credit_s, line_no)) if credit_s else 0
    return credit - debit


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
