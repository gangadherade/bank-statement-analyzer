"""Each supported export format is recognized from its columns and its amounts
are converted to the common rule: money out negative, money in positive."""

from __future__ import annotations

import datetime as dt

import pytest

from conftest import Workspace, boa_business_card_csv, boa_card_csv, boa_checking_csv


def test_boa_card_csv_keeps_purchases_negative_and_payments_positive(ws: Workspace) -> None:
    ws.add_file(
        "boa-card",
        "January2026_1111.csv",
        boa_card_csv(
            [
                ("01/07/2026", "WHOLEFDS SEA 10234", "-84.12"),
                ("01/15/2026", "PAYMENT - THANK YOU", "500.00"),
            ]
        ),
    )

    report = ws.ledger().rescan()

    assert report.files_imported == ["boa-card/January2026_1111.csv"]
    txns = ws.ledger().transactions()
    assert list(txns["description"]) == ["PAYMENT - THANK YOU", "WHOLEFDS SEA 10234"]
    assert list(txns["amount"]) == [500.00, -84.12]
    assert list(txns["date"]) == [dt.date(2026, 1, 15), dt.date(2026, 1, 7)]
    assert set(txns["account"]) == {"BoA Card"}


def test_boa_business_card_csv_flips_issuer_signs(ws: Workspace) -> None:
    ws.add_file(
        "boa-business-card",
        "stmt.csv",
        boa_business_card_csv(
            [
                ("02/03/2026", "OFFICE DEPOT #123", "1234.56"),
                ("02/10/2026", "PAYMENT RECEIVED", "-500.00"),
            ]
        ),
    )

    report = ws.ledger().rescan()

    assert report.files_imported == ["boa-business-card/stmt.csv"]
    txns = ws.ledger().transactions()
    assert list(txns["description"]) == ["PAYMENT RECEIVED", "OFFICE DEPOT #123"]
    assert list(txns["amount"]) == [500.00, -1234.56]
    assert list(txns["date"]) == [dt.date(2026, 2, 10), dt.date(2026, 2, 3)]
    assert set(txns["account"]) == {"BoA Business Card"}


@pytest.mark.parametrize(
    ("subfolder", "content", "expected_amounts"),
    [
        (
            "boa-checking-personal",
            boa_checking_csv(
                [("03/01/2026", "PAYROLL", "2,500.00"), ("03/02/2026", "RENT", "-1,800.00")]
            ),
            [-1800.00, 2500.00],
        ),
        (
            "boa-card",
            boa_card_csv([("03/01/2026", "REFUND", "20.00"), ("03/02/2026", "SHELL", "-41.10")]),
            [-41.10, 20.00],
        ),
        (
            "boa-business-card",
            boa_business_card_csv(
                [("03/01/2026", "PAYMENT", "-300.00"), ("03/02/2026", "FEDEX", "88.20")]
            ),
            [-88.20, 300.00],
        ),
    ],
)
def test_xlsx_exports_import_like_their_csv(
    ws: Workspace, subfolder: str, content: str, expected_amounts: list[float]
) -> None:
    ws.add_xlsx(subfolder, "march.xlsx", content)

    report = ws.ledger().rescan()

    assert report.files_imported == [f"{subfolder}/march.xlsx"]
    assert report.warnings == []
    txns = ws.ledger().transactions()
    assert list(txns["amount"]) == expected_amounts
    assert list(txns["date"]) == [dt.date(2026, 3, 2), dt.date(2026, 3, 1)]


def test_damaged_xlsx_is_skipped_with_a_warning(ws: Workspace) -> None:
    ws.add_file("boa-card", "broken.xlsx", "this is not a workbook")
    ws.add_file("boa-card", "jan.csv", boa_card_csv([("01/07/2026", "SHELL", "-41.10")]))

    report = ws.ledger().rescan()

    assert report.files_imported == ["boa-card/jan.csv"]
    assert [s.path for s in report.files_skipped] == ["boa-card/broken.xlsx"]
    assert any("broken.xlsx" in w for w in report.warnings)


def test_export_in_the_wrong_account_folder_is_skipped_with_a_warning(ws: Workspace) -> None:
    ws.add_file(
        "boa-checking-personal",
        "card.csv",
        boa_business_card_csv([("02/03/2026", "OFFICE DEPOT #123", "1234.56")]),
    )

    report = ws.ledger().rescan()

    assert report.files_imported == []
    assert report.transactions_added == 0
    assert [s.path for s in report.files_skipped] == ["boa-checking-personal/card.csv"]
    assert any("card.csv" in w and "credit_card" in w for w in report.warnings)
