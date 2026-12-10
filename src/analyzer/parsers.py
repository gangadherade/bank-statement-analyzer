"""Bank export parsers. Each one turns a file into rows that use the ledger's
sign convention: money out negative, money in positive, in integer cents."""

from __future__ import annotations

import csv
import datetime as dt
import io
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


class UnrecognizedFormat(Exception):
    """The file doesn't match any known export format."""


@dataclass(frozen=True)
class ParsedRow:
    date: dt.date
    description: str
    amount_cents: int


BOA_CHECKING_HEADER = ["Date", "Description", "Amount", "Running Bal."]


def parse_boa_checking_csv(text: str) -> list[ParsedRow]:
    """Bank of America checking CSV: an optional summary block, then a table
    headed `Date,Description,Amount,Running Bal.`. Amounts are already signed
    from the account holder's view. Rows with no amount (the "Beginning
    balance" line) are not transactions and are dropped."""
    rows = list(csv.reader(io.StringIO(text.lstrip("﻿"))))
    header_at = next(
        (i for i, r in enumerate(rows) if [c.strip() for c in r[:4]] == BOA_CHECKING_HEADER),
        None,
    )
    if header_at is None:
        raise UnrecognizedFormat("no 'Date,Description,Amount,Running Bal.' header")

    parsed: list[ParsedRow] = []
    for line_no, row in enumerate(rows[header_at + 1 :], start=header_at + 2):
        if not any(cell.strip() for cell in row):
            continue
        if len(row) < 3:
            raise UnrecognizedFormat(f"line {line_no}: expected at least 3 columns")
        date_s, desc, amount_s = (c.strip() for c in row[:3])
        if not amount_s:
            continue
        try:
            date = dt.datetime.strptime(date_s, "%m/%d/%Y").date()
        except ValueError as exc:
            raise UnrecognizedFormat(f"line {line_no}: bad date {date_s!r}") from exc
        parsed.append(ParsedRow(date, desc, _cents(amount_s, line_no)))
    return parsed


def _cents(amount: str, line_no: int) -> int:
    try:
        value = Decimal(amount.replace(",", "").replace("$", ""))
    except InvalidOperation as exc:
        raise UnrecognizedFormat(f"line {line_no}: bad amount {amount!r}") from exc
    return int((value * 100).to_integral_value())
