"""Correcting a transaction's category updates that transaction only and
learns a rule for its merchant, which wins over starter rules on future
imports. Past transactions are never rewritten."""

from __future__ import annotations

import sqlite3

import pandas as pd
import pytest

from analyzer import Ledger
from conftest import Workspace, boa_card_csv


def _import(ws: Workspace, name: str, rows: list[tuple[str, str, str]]) -> Ledger:
    ws.add_file("boa-card", name, boa_card_csv(rows))
    ledger = ws.ledger()
    ledger.rescan()
    return ledger


def _id(view: pd.DataFrame, description: str) -> int:
    (txn_id,) = view.index[view["description"] == description]
    return int(txn_id)


def _category(ledger: Ledger, description: str) -> str:
    txns = ledger.transactions()
    (category,) = txns.loc[txns["description"] == description, "category"]
    return str(category)


def _learned_rules(ws: Workspace) -> list[tuple[str, str]]:
    with sqlite3.connect(ws.db_path) as db:
        rows = db.execute(
            "SELECT r.pattern, c.name FROM rules r JOIN categories c ON c.id = r.category_id"
            " WHERE r.source = 'learned' ORDER BY r.pattern"
        ).fetchall()
    db.close()
    return [(str(p), str(n)) for p, n in rows]


def test_correcting_a_transaction_updates_only_that_transaction(ws: Workspace) -> None:
    ledger = _import(
        ws,
        "jan.csv",
        [
            ("01/05/2026", "CORNER BAKERY 0042", "-12.00"),
            ("01/06/2026", "CORNER BAKERY 0043", "-8.00"),
            ("01/07/2026", "SHELL OIL 10008", "-40.00"),
        ],
    )
    txns = ledger.transactions()

    ledger.set_category(_id(txns, "CORNER BAKERY 0042"), "Food › Dining")

    assert _category(ledger, "CORNER BAKERY 0042") == "Food › Dining"
    # The other transaction from the same merchant isn't rewritten.
    assert _category(ledger, "CORNER BAKERY 0043") == "Uncategorized"
    assert _category(ledger, "SHELL OIL 10008") == "Transport › Fuel"


def test_a_transaction_can_be_moved_to_a_top_level_group(ws: Workspace) -> None:
    ledger = _import(ws, "jan.csv", [("01/05/2026", "STREAMBOX 123", "-9.99")])

    ledger.set_category(_id(ledger.transactions(), "STREAMBOX 123"), "Subscriptions")

    assert _category(ledger, "STREAMBOX 123") == "Subscriptions"


def test_categorizing_from_the_review_queue_removes_it_and_lowers_the_count(
    ws: Workspace,
) -> None:
    ledger = _import(
        ws,
        "jan.csv",
        [
            ("01/05/2026", "CORNER BAKERY 0042", "-12.00"),
            ("01/06/2026", "MAPLE HARDWARE", "-30.00"),
        ],
    )
    queue = ledger.review_queue()
    assert ledger.uncategorized_count() == 2

    ledger.set_category(_id(queue, "MAPLE HARDWARE"), "Personal Care")

    assert ledger.uncategorized_count() == 1
    assert list(ledger.review_queue()["merchant"]) == ["CORNER BAKERY"]


def test_a_correction_saves_a_learned_rule_for_the_cleaned_up_merchant(
    ws: Workspace,
) -> None:
    ledger = _import(ws, "jan.csv", [("01/05/2026", "SQ *CORNER BAKERY #42 ANYTOWN NC", "-12.00")])

    ledger.set_category(_id(ledger.transactions(), "SQ *CORNER BAKERY #42 ANYTOWN NC"), "Food › Dining")

    assert _learned_rules(ws) == [("CORNER BAKERY", "Dining")]


def test_a_second_correction_replaces_the_learned_rule(ws: Workspace) -> None:
    ledger = _import(
        ws,
        "jan.csv",
        [
            ("01/05/2026", "CORNER BAKERY 0042", "-12.00"),
            ("01/06/2026", "CORNER BAKERY 0043", "-8.00"),
        ],
    )
    txns = ledger.transactions()

    ledger.set_category(_id(txns, "CORNER BAKERY 0042"), "Food › Dining")
    ledger.set_category(_id(txns, "CORNER BAKERY 0043"), "Food › Groceries")

    assert _learned_rules(ws) == [("CORNER BAKERY", "Groceries")]
    # Each correction changed its own transaction only.
    assert _category(ledger, "CORNER BAKERY 0042") == "Food › Dining"
    assert _category(ledger, "CORNER BAKERY 0043") == "Food › Groceries"

    ledger = _import(ws, "feb.csv", [("02/05/2026", "CORNER BAKERY 0099", "-9.00")])
    assert _category(ledger, "CORNER BAKERY 0099") == "Food › Groceries"


def test_learned_rules_win_over_starter_rules(ws: Workspace) -> None:
    # Starter rules: SHELL is fuel, and the longer AMAZON PRIME is Subscriptions.
    ledger = _import(
        ws,
        "jan.csv",
        [
            ("01/05/2026", "SHELL OIL 10008", "-40.00"),
            ("01/06/2026", "AMAZON PRIME*AB1CD2EF3", "-14.99"),
        ],
    )
    txns = ledger.transactions()
    ledger.set_category(_id(txns, "SHELL OIL 10008"), "Food › Groceries")
    ledger.set_category(_id(txns, "AMAZON PRIME*AB1CD2EF3"), "Shopping › Online")

    ledger = _import(
        ws,
        "feb.csv",
        [
            ("02/05/2026", "SHELL OIL 99999", "-45.00"),
            ("02/06/2026", "AMAZON PRIME*XX1234567", "-14.99"),
        ],
    )

    assert _category(ledger, "SHELL OIL 99999") == "Food › Groceries"
    assert _category(ledger, "AMAZON PRIME*XX1234567") == "Shopping › Online"


def test_a_learned_rule_matches_its_exact_merchant_only(ws: Workspace) -> None:
    ledger = _import(ws, "jan.csv", [("01/05/2026", "SHELL OIL 10008", "-40.00")])
    ledger.set_category(_id(ledger.transactions(), "SHELL OIL 10008"), "Food › Groceries")

    # A different merchant containing SHELL OIL falls back to the starter rule.
    ledger = _import(ws, "feb.csv", [("02/05/2026", "SHELL OIL EXPRESS 123", "-45.00")])

    assert _category(ledger, "SHELL OIL EXPRESS 123") == "Transport › Fuel"


def test_learned_rules_apply_to_future_imports_only(ws: Workspace) -> None:
    ledger = _import(
        ws,
        "jan.csv",
        [
            ("01/05/2026", "CORNER BAKERY 0042", "-12.00"),
            ("01/20/2026", "CORNER BAKERY 0042 ANYTOWN", "-7.00"),
        ],
    )
    ledger.set_category(_id(ledger.transactions(), "CORNER BAKERY 0042"), "Food › Dining")

    # A rescan with nothing new changes nothing.
    ledger.rescan()
    assert _category(ledger, "CORNER BAKERY 0042 ANYTOWN") == "Uncategorized"

    ledger = _import(ws, "feb.csv", [("02/05/2026", "CORNER BAKERY 0042", "-11.00")])

    txns = ledger.transactions()
    assert list(txns.sort_values("date")["category"]) == [
        "Food › Dining",
        "Uncategorized",  # existing transaction from that merchant: unchanged
        "Food › Dining",  # the future import
    ]


def test_moving_back_to_uncategorized_requeues_it_and_forgets_the_rule(
    ws: Workspace,
) -> None:
    ledger = _import(ws, "jan.csv", [("01/05/2026", "SHELL OIL 10008", "-40.00")])
    txn_id = _id(ledger.transactions(), "SHELL OIL 10008")
    ledger.set_category(txn_id, "Food › Groceries")

    ledger.set_category(txn_id, "Uncategorized")

    assert _category(ledger, "SHELL OIL 10008") == "Uncategorized"
    assert ledger.uncategorized_count() == 1
    assert _learned_rules(ws) == []
    # Future imports fall back to the starter rule.
    ledger = _import(ws, "feb.csv", [("02/05/2026", "SHELL OIL 99999", "-45.00")])
    assert _category(ledger, "SHELL OIL 99999") == "Transport › Fuel"


def test_unknown_category_or_transaction_is_rejected(ws: Workspace) -> None:
    ledger = _import(ws, "jan.csv", [("01/05/2026", "CORNER BAKERY 0042", "-12.00")])
    txn_id = _id(ledger.transactions(), "CORNER BAKERY 0042")

    with pytest.raises(ValueError, match="Unknown category 'Food › Bakery'"):
        ledger.set_category(txn_id, "Food › Bakery")
    with pytest.raises(ValueError, match="Unknown category 'Groceries'"):
        ledger.set_category(txn_id, "Groceries")  # a subcategory needs its group
    with pytest.raises(ValueError, match="No transaction with id 9999"):
        ledger.set_category(9999, "Food › Dining")

    assert _category(ledger, "CORNER BAKERY 0042") == "Uncategorized"
    assert _learned_rules(ws) == []
