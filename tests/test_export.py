from __future__ import annotations

import io

import pandas as pd

from analyzer import Ledger
from conftest import Workspace, boa_checking_csv


def _imported(ws: Workspace) -> pd.DataFrame:
    ws.add_file(
        "boa-checking-personal",
        "jan.csv",
        boa_checking_csv(
            [
                ("01/03/2026", "PAYROLL ACME CORP DES:DIR DEP", "2,500.00"),
                ("01/05/2026", 'STARBUCKS #1234, SEATTLE "WA"', "-6.45"),
            ]
        ),
    )
    ledger = ws.ledger()
    ledger.rescan()
    return ledger.transactions()


def test_csv_export_matches_the_transactions_view(ws: Workspace) -> None:
    view = _imported(ws)

    exported = pd.read_csv(io.BytesIO(Ledger.to_csv(view)))

    # The transaction id is the view's index, for inline editing; it isn't exported.
    assert view.index.name == "id"
    assert list(exported.columns) == ["date", "account", "merchant", "category", "description", "amount"]
    assert list(exported["date"]) == ["2026-01-05", "2026-01-03"]
    assert list(exported["description"]) == list(view["description"])
    assert list(exported["amount"]) == [-6.45, 2500.00]
    assert list(exported["account"]) == list(view["account"])
    assert list(exported["category"]) == list(view["category"])


def test_xlsx_export_matches_the_transactions_view(ws: Workspace) -> None:
    view = _imported(ws)

    exported = pd.read_excel(io.BytesIO(Ledger.to_xlsx(view)), engine="openpyxl")

    assert list(exported.columns) == ["date", "account", "merchant", "category", "description", "amount"]
    assert [d.date() for d in pd.to_datetime(exported["date"])] == list(view["date"])
    assert list(exported["description"]) == list(view["description"])
    assert list(exported["amount"]) == [-6.45, 2500.00]


def test_review_queue_export_matches_the_queue(ws: Workspace) -> None:
    _imported(ws)
    queue = ws.ledger().review_queue()

    exported = pd.read_csv(io.BytesIO(Ledger.to_csv(queue)))

    assert list(exported["merchant"]) == ["PAYROLL ACME CORP"]
    assert list(exported["category"]) == ["Uncategorized"]
