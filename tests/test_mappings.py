"""Files the app doesn't recognize are skipped with a warning, and a custom
column mapping in config.yaml makes a subfolder's files importable."""

from __future__ import annotations

import datetime as dt
from typing import Any

import yaml

from conftest import Workspace, boa_checking_csv

ONE_AMOUNT_CSV = (
    "Trans Date,Memo,Category,Value\n"
    "01/04/2026,COFFEE SHOP,Food,-4.50\n"
    "01/09/2026,SALARY,Income,\"3,000.00\"\n"
)

DEBIT_CREDIT_CSV = (
    "Account export\n"
    "\n"
    "Date,Details,Withdrawals,Deposits,Balance\n"
    "02/01/2026,GROCERY STORE,82.10,,917.90\n"
    "02/03/2026,REFUND,,15.00,932.90\n"
    "02/05/2026,ATM,-40.00,,892.90\n"
    ",,,,\n"
)


def set_mapping(ws: Workspace, subfolder: str, columns: dict[str, str]) -> None:
    raw: dict[str, Any] = yaml.safe_load(ws.config_path.read_text())
    raw["accounts"][subfolder]["columns"] = columns
    ws.config_path.write_text(yaml.safe_dump(raw))


def test_unrecognized_file_is_skipped_with_a_warning_and_others_still_import(
    ws: Workspace,
) -> None:
    ws.add_file("boa-checking-personal", "mystery.csv", ONE_AMOUNT_CSV)
    ws.add_file(
        "boa-checking-personal", "jan.csv", boa_checking_csv([("01/05/2026", "SHELL", "-40.00")])
    )

    report = ws.ledger().rescan()

    assert report.files_imported == ["boa-checking-personal/jan.csv"]
    assert [s.path for s in report.files_skipped] == ["boa-checking-personal/mystery.csv"]
    assert "unrecognized format" in report.files_skipped[0].reason
    assert any("mystery.csv" in w and "unrecognized format" in w for w in report.warnings)
    assert len(ws.ledger().transactions()) == 1


def test_mapping_with_one_amount_column(ws: Workspace) -> None:
    set_mapping(
        ws, "boa-checking-personal", {"date": "Trans Date", "description": "Memo", "amount": "Value"}
    )
    ws.add_file("boa-checking-personal", "export.csv", ONE_AMOUNT_CSV)

    report = ws.ledger().rescan()

    assert report.files_imported == ["boa-checking-personal/export.csv"]
    assert report.warnings == []
    txns = ws.ledger().transactions()
    assert list(txns["description"]) == ["SALARY", "COFFEE SHOP"]
    assert list(txns["amount"]) == [3000.00, -4.50]
    assert list(txns["date"]) == [dt.date(2026, 1, 9), dt.date(2026, 1, 4)]


def test_mapping_with_debit_and_credit_columns_uses_the_common_sign_rule(ws: Workspace) -> None:
    set_mapping(
        ws,
        "boa-checking-personal",
        {"date": "Date", "description": "Details", "debit": "Withdrawals", "credit": "Deposits"},
    )
    ws.add_file("boa-checking-personal", "export.csv", DEBIT_CREDIT_CSV)

    report = ws.ledger().rescan()

    assert report.files_imported == ["boa-checking-personal/export.csv"]
    txns = ws.ledger().transactions()
    # Debits are money out whether the bank writes them positive or negative.
    assert list(txns["description"]) == ["ATM", "REFUND", "GROCERY STORE"]
    assert list(txns["amount"]) == [-40.00, 15.00, -82.10]


def test_mapping_works_for_xlsx_too(ws: Workspace) -> None:
    set_mapping(
        ws, "boa-checking-personal", {"date": "Trans Date", "description": "Memo", "amount": "Value"}
    )
    ws.add_xlsx("boa-checking-personal", "export.xlsx", ONE_AMOUNT_CSV)

    report = ws.ledger().rescan()

    assert report.files_imported == ["boa-checking-personal/export.xlsx"]
    assert list(ws.ledger().transactions()["amount"]) == [3000.00, -4.50]


def test_mapping_takes_precedence_over_automatic_detection(ws: Workspace) -> None:
    # A BoA checking export read through a mapping that picks the running
    # balance as the amount: the mapping wins, so the balance is imported.
    set_mapping(
        ws,
        "boa-checking-personal",
        {"date": "Date", "description": "Description", "amount": "Running Bal."},
    )
    ws.add_file(
        "boa-checking-personal",
        "jan.csv",
        "Date,Description,Amount,Running Bal.\n01/05/2026,SHELL,-40.00,960.00\n",
    )

    report = ws.ledger().rescan()

    assert report.files_imported == ["boa-checking-personal/jan.csv"]
    assert list(ws.ledger().transactions()["amount"]) == [960.00]


def test_mapping_with_a_missing_column_gives_a_clear_warning(ws: Workspace) -> None:
    set_mapping(
        ws, "boa-checking-personal", {"date": "Trans Date", "description": "Memo", "amount": "Amt"}
    )
    ws.add_file("boa-checking-personal", "export.csv", ONE_AMOUNT_CSV)

    report = ws.ledger().rescan()

    assert report.files_imported == []
    assert [s.path for s in report.files_skipped] == ["boa-checking-personal/export.csv"]
    warning = next(w for w in report.warnings if "export.csv" in w)
    assert "column mapping" in warning
    assert "'Amt'" in warning


def test_unrecognized_file_imports_on_the_rescan_after_a_mapping_is_added(ws: Workspace) -> None:
    ws.add_file("boa-checking-personal", "export.csv", ONE_AMOUNT_CSV)
    first = ws.ledger().rescan()
    assert first.files_imported == []

    set_mapping(
        ws, "boa-checking-personal", {"date": "Trans Date", "description": "Memo", "amount": "Value"}
    )
    second = ws.ledger().rescan()

    assert second.files_imported == ["boa-checking-personal/export.csv"]
    assert second.transactions_added == 2
    assert len(ws.ledger().transactions()) == 2
