"""Bank export parsers. A file is read into a table of text cells, its format is
recognized from the column header row, and its rows are converted to the
ledger's sign rule: money out negative, money in positive, in integer cents."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


class UnrecognizedFormat(Exception):
    """The file doesn't match any known export format."""


@dataclass(frozen=True)
class ParsedRow:
    date: dt.date
    description: str
    amount_cents: int


@dataclass(frozen=True)
class Format:
    name: str
    header: tuple[str, ...]  # the leading cells of the column header row
    date_col: str
    description_col: str
    amount_col: str
    negate: bool  # True when the bank signs amounts from the issuer's view


FORMATS = (
    Format(
        "BoA checking",
        ("Date", "Description", "Amount", "Running Bal."),
        "Date",
        "Description",
        "Amount",
        negate=False,
    ),
    Format(
        "BoA card",
        ("Posted Date", "Reference Number", "Payee", "Address", "Amount"),
        "Posted Date",
        "Payee",
        "Amount",
        negate=False,
    ),
    Format(
        "BoA business card",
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
        negate=True,
    ),
)


def parse_table(rows: list[list[str]]) -> list[ParsedRow]:
    """Find the first known header row and parse the rows under it. Rows with
    no amount (BoA's "Beginning balance" line) are not transactions."""
    for header_at, row in enumerate(rows):
        cells = tuple(c.strip() for c in row)
        fmt = next((f for f in FORMATS if cells[: len(f.header)] == f.header), None)
        if fmt is not None:
            return _parse_rows(fmt, list(cells), rows[header_at + 1 :], header_at + 2)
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
                -cents if fmt.negate else cents,
            )
        )
    return parsed


def _date(text: str, line_no: int) -> dt.date:
    try:
        return dt.datetime.strptime(text, "%m/%d/%Y").date()
    except ValueError as exc:
        raise UnrecognizedFormat(f"line {line_no}: bad date {text!r}") from exc


def _cents(amount: str, line_no: int) -> int:
    try:
        value = Decimal(amount.replace(",", "").replace("$", ""))
    except InvalidOperation as exc:
        raise UnrecognizedFormat(f"line {line_no}: bad amount {amount!r}") from exc
    return int((value * 100).to_integral_value())
