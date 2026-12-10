"""Shared fixtures: a temporary statements folder, config and database."""

from __future__ import annotations

import csv
import datetime as dt
import io
import re
from dataclasses import dataclass
from pathlib import Path

import openpyxl
import pytest
import yaml

from analyzer import Ledger, load_config


def boa_checking_csv(rows: list[tuple[str, str, str]]) -> str:
    """A Bank of America checking export: a summary block, a blank line, then
    the transaction table. Each row is (date MM/DD/YYYY, description, amount)."""
    lines = [
        "Description,,Summary Amt.",
        'Beginning balance as of 01/01/2026,,"1,000.00"',
        'Total credits,,"2,500.00"',
        'Total debits,,"-1,200.00"',
        'Ending balance as of 01/31/2026,,"2,300.00"',
        "",
        "Date,Description,Amount,Running Bal.",
        '01/01/2026,Beginning balance as of 01/01/2026,,"1,000.00"',
    ]
    for date, desc, amount in rows:
        lines.append(f'{date},"{desc}","{amount}",""')
    return "\n".join(lines) + "\n"


def boa_card_csv(rows: list[tuple[str, str, str]]) -> str:
    """A Bank of America personal credit card export. Each row is (posted date
    MM/DD/YYYY, payee, amount). BoA signs these from the holder's view:
    purchases negative, payments and credits positive."""
    lines = ["Posted Date,Reference Number,Payee,Address,Amount"]
    for i, (date, payee, amount) in enumerate(rows):
        lines.append(f'{date},1000010{i:016d},"{payee}","SEATTLE WA ",{amount}')
    return "\n".join(lines) + "\n"


def boa_business_card_csv(rows: list[tuple[str, str, str]]) -> str:
    """A Bank of America business card export: a summary block, a blank line,
    then the transaction table. Each row is (posting date MM/DD/YYYY,
    description, amount). BoA signs these from the issuer's view: purchases
    positive, payments and credits negative."""
    lines = [
        "Description,,,,Summary Amt.",
        "Total credits,,,,-500.00",
        "Total debits,,,,1234.56",
        "",
        "CardHolder Name,Account/Card Number - last 4 digits,Posting Date,Trans. Date,"
        "Reference ID,Description,Amount,MCC,Merchant Category,Transaction Type,"
        "Expense Category",
    ]
    for i, (date, desc, amount) in enumerate(rows):
        kind = "D" if not amount.startswith("-") else "C"
        lines.append(
            f"JANE DOE,1234,{date},{date},Ref: 9999{i:019d},{desc},{amount},5411,"
            f"Grocery Stores,{kind},Supplies"
        )
    return "\n".join(lines) + "\n"


@dataclass
class Workspace:
    root: Path
    statements: Path
    config_path: Path
    db_path: Path

    def add_file(self, subfolder: str, name: str, content: str) -> Path:
        folder = self.statements / subfolder
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / name
        path.write_text(content)
        return path

    def add_xlsx(self, subfolder: str, name: str, csv_content: str) -> Path:
        """Save a sample export as a workbook the way Excel stores it: dates as
        date cells, amounts as numbers, everything else as text."""
        book = openpyxl.Workbook()
        sheet = book.active
        assert sheet is not None
        for row in csv.reader(io.StringIO(csv_content)):
            sheet.append([_excel_cell(cell) for cell in row])
        folder = self.statements / subfolder
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / name
        book.save(path)
        return path

    def ledger(self) -> Ledger:
        return Ledger(load_config(self.config_path), self.db_path)


def _excel_cell(cell: str) -> object:
    if re.fullmatch(r"\d{2}/\d{2}/\d{4}", cell):
        return dt.datetime.strptime(cell, "%m/%d/%Y")
    if re.fullmatch(r"-?[\d,]+\.\d{2}", cell):
        return float(cell.replace(",", ""))
    return cell or None


@pytest.fixture
def ws(tmp_path: Path) -> Workspace:
    statements = tmp_path / "Statements"
    statements.mkdir()
    for subfolder in ("boa-checking-personal", "boa-card", "boa-business-card"):
        (statements / subfolder).mkdir()
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump(
            {
                "statements_dir": str(statements),
                "accounts": {
                    "boa-checking-personal": {
                        "name": "BoA Checking (personal)",
                        "bank": "boa",
                        "type": "checking",
                    },
                    "boa-card": {"name": "BoA Card", "bank": "boa", "type": "credit_card"},
                    "boa-business-card": {
                        "name": "BoA Business Card",
                        "bank": "boa",
                        "type": "credit_card",
                    },
                },
            }
        )
    )
    return Workspace(tmp_path, statements, config_path, tmp_path / "data" / "ledger.db")
