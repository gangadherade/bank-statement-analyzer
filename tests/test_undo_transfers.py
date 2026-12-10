"""Undoing a detected transfer, the manual Transfer category, and keeping
detected transfers out of the review queue."""

from __future__ import annotations

import sqlite3

import pytest

from conftest import Workspace, boa_card_csv, boa_checking_csv
from test_transfers import ALL_TIME, BUSINESS, CHECKING, add_business_checking, pairs, scan


def _totals(ws: Workspace) -> tuple[float, float]:
    """(income, expense) over all time."""
    total = ws.ledger().income_vs_expense(ALL_TIME).iloc[-1]
    return float(total["income"]), float(total["expense"])


def _move(ws: Workspace) -> None:
    """A 1,000 move from personal to business checking, paired automatically."""
    add_business_checking(ws)
    ws.add_file(CHECKING, "out.csv", boa_checking_csv([("01/10/2026", "TO BUSINESS", "-1,000.00")]))
    ws.add_file(BUSINESS, "in.csv", boa_checking_csv([("01/10/2026", "FROM PERSONAL", "1,000.00")]))


# ---- undo ----------------------------------------------------------------------


def test_undoing_a_pair_puts_both_sides_back_into_income_and_expense(ws: Workspace) -> None:
    _move(ws)
    ledger = scan(ws)
    assert _totals(ws) == (0.0, 0.0)

    ledger.undo_transfer(int(ledger.detected_transfers().index[0]))

    assert pairs(ledger) == []
    assert _totals(ws) == (1000.0, 1000.0)


def test_an_undone_pair_stays_undone_after_rescans(ws: Workspace) -> None:
    _move(ws)
    ledger = scan(ws)
    ledger.undo_transfer(int(ledger.detected_transfers().index[0]))

    again = scan(ws)
    ws.add_file(CHECKING, "feb.csv", boa_checking_csv([("02/01/2026", "COFFEE", "-4.00")]))
    once_more = scan(ws)

    assert pairs(again) == pairs(once_more) == []
    assert _totals(ws) == (1000.0, 1004.0)


def test_an_undone_side_can_still_pair_with_another_partner(ws: Workspace) -> None:
    # The owner undoes the closest match; the next-closest one then pairs.
    add_business_checking(ws)
    ws.add_file(CHECKING, "out.csv", boa_checking_csv([("01/10/2026", "TO BUSINESS", "-500.00")]))
    ws.add_file(
        BUSINESS,
        "in.csv",
        boa_checking_csv(
            [("01/10/2026", "CLIENT REFUND", "500.00"), ("01/12/2026", "FROM PERSONAL", "500.00")]
        ),
    )
    ledger = scan(ws)
    assert [p[2] for p in pairs(ledger)] == ["CLIENT REFUND"]

    ledger.undo_transfer(int(ledger.detected_transfers().index[0]))
    ledger.rescan()

    assert [p[2] for p in pairs(ledger)] == ["FROM PERSONAL"]


def test_undoing_an_unknown_pair_is_an_error(ws: Workspace) -> None:
    with pytest.raises(ValueError, match="No detected transfer"):
        ws.ledger().undo_transfer(999)


# ---- the review queue ------------------------------------------------------------


def test_detected_transfers_are_not_in_the_review_queue_until_undone(ws: Workspace) -> None:
    ws.add_file(
        CHECKING,
        "chk.csv",
        boa_checking_csv(
            [
                ("01/10/2026", "Online Banking payment to CRD 1234 Confirmation# 1", "-300.00"),
                ("01/11/2026", "CORNER BAKERY 0042", "-12.00"),
            ]
        ),
    )
    ws.add_file("boa-card", "card.csv", boa_card_csv([("01/11/2026", "PAYMENT FROM CHK 9", "300.00")]))
    ledger = scan(ws)

    assert list(ledger.review_queue()["merchant"]) == ["CORNER BAKERY"]
    assert ledger.uncategorized_count() == 1

    ledger.undo_transfer(int(ledger.detected_transfers().index[0]))

    assert ledger.uncategorized_count() == 3


# ---- the Transfer category ---------------------------------------------------------


def test_transfer_category_is_marked_and_kept_out_of_income_and_expense(ws: Workspace) -> None:
    ws.add_file(
        CHECKING,
        "jan.csv",
        boa_checking_csv(
            [
                ("01/05/2026", "BROKERAGE DES:XFER", "-2,000.00"),
                ("01/06/2026", "SAVINGS DES:XFER", "700.00"),
            ]
        ),
    )
    ledger = scan(ws)
    assert _totals(ws) == (700.0, 2000.0)

    for txn_id in ledger.transactions().index:
        ledger.set_category(int(txn_id), "Transfer")

    assert _totals(ws) == (0.0, 0.0)
    assert ledger.spend_by_category(ALL_TIME).empty
    assert ledger.top_merchants(ALL_TIME).empty


def test_the_transfer_marker_survives_a_rename(ws: Workspace) -> None:
    ws.add_file(CHECKING, "jan.csv", boa_checking_csv([("01/05/2026", "BROKERAGE", "-2,000.00")]))
    ledger = scan(ws)
    ledger.set_category(int(ledger.transactions().index[0]), "Transfer")

    ledger.rename_category("Transfer", "Between my accounts")

    assert _totals(ws) == (0.0, 0.0)


def test_correcting_to_transfer_is_learned_for_future_imports(ws: Workspace) -> None:
    ws.add_file(
        CHECKING, "jan.csv", boa_checking_csv([("01/05/2026", "BROKERAGE DES:XFER ID:1", "-500.00")])
    )
    ledger = scan(ws)
    ledger.set_category(int(ledger.transactions().index[0]), "Transfer")

    ws.add_file(
        CHECKING, "feb.csv", boa_checking_csv([("02/05/2026", "BROKERAGE DES:XFER ID:2", "-800.00")])
    )
    ledger.rescan()

    txns = ledger.transactions()
    assert list(txns["category"]) == ["Transfer", "Transfer"]
    assert _totals(ws) == (0.0, 0.0)


def test_database_from_before_the_marker_marks_its_transfer_group(ws: Workspace) -> None:
    ledger = ws.ledger()
    ws.add_file(CHECKING, "jan.csv", boa_checking_csv([("01/05/2026", "BROKERAGE", "-2,000.00")]))
    ledger.rescan()
    ledger.set_category(int(ledger.transactions().index[0]), "Transfer")
    with sqlite3.connect(ws.db_path) as db:
        db.execute("ALTER TABLE categories DROP COLUMN transfer")
    db.close()

    reopened = ws.ledger()

    with sqlite3.connect(ws.db_path) as db:
        marked = db.execute("SELECT name FROM categories WHERE transfer = 1").fetchall()
    db.close()
    assert marked == [("Transfer",)]
    assert reopened.income_vs_expense(ALL_TIME).iloc[-1]["expense"] == 0.0
