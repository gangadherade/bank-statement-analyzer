"""Transactions repeated across overlapping statements are imported once,
matched on date, amount, description and account."""

from __future__ import annotations

from conftest import Workspace, boa_card_csv, boa_checking_csv


def test_overlapping_statements_import_each_transaction_once(ws: Workspace) -> None:
    ws.add_file(
        "boa-checking-personal",
        "jan.csv",
        boa_checking_csv(
            [("01/05/2026", "STARBUCKS", "-6.45"), ("01/28/2026", "SHELL OIL", "-40.00")]
        ),
    )
    ws.add_file(
        "boa-checking-personal",
        "jan-feb.csv",
        boa_checking_csv(
            [
                ("01/28/2026", "SHELL OIL", "-40.00"),
                ("02/02/2026", "ZELLE FROM BOB", "1,000.00"),
            ]
        ),
    )

    report = ws.ledger().rescan()

    assert report.transactions_added == 3
    assert report.duplicates_dropped == 1
    txns = ws.ledger().transactions()
    assert list(txns["description"]) == ["ZELLE FROM BOB", "SHELL OIL", "STARBUCKS"]


def test_overlap_with_a_file_from_an_earlier_rescan_is_dropped(ws: Workspace) -> None:
    ws.add_file(
        "boa-checking-personal", "jan.csv", boa_checking_csv([("01/28/2026", "SHELL", "-40.00")])
    )
    ws.ledger().rescan()

    ws.add_file(
        "boa-checking-personal",
        "late-jan.csv",
        boa_checking_csv([("01/28/2026", "SHELL", "-40.00"), ("01/30/2026", "RENT", "-900.00")]),
    )
    report = ws.ledger().rescan()

    assert report.files_imported == ["boa-checking-personal/late-jan.csv"]
    assert report.transactions_added == 1
    assert report.duplicates_dropped == 1
    assert len(ws.ledger().transactions()) == 2


def test_same_transaction_on_two_accounts_is_kept_on_both(ws: Workspace) -> None:
    ws.add_file("boa-card", "jan.csv", boa_card_csv([("01/07/2026", "NETFLIX", "-15.49")]))
    ws.add_file(
        "boa-checking-personal",
        "jan.csv",
        boa_checking_csv([("01/07/2026", "NETFLIX", "-15.49")]),
    )

    report = ws.ledger().rescan()

    assert report.transactions_added == 2
    assert report.duplicates_dropped == 0
    txns = ws.ledger().transactions()
    assert sorted(txns["account"]) == ["BoA Card", "BoA Checking (personal)"]


def test_identical_transactions_within_one_statement_are_all_kept(ws: Workspace) -> None:
    # Two coffees on the same day for the same price are two real purchases.
    two_coffees = [("01/05/2026", "STARBUCKS", "-4.50"), ("01/05/2026", "STARBUCKS", "-4.50")]
    ws.add_file("boa-checking-personal", "jan.csv", boa_checking_csv(two_coffees))

    report = ws.ledger().rescan()

    assert report.transactions_added == 2
    assert report.duplicates_dropped == 0


def test_overlap_drops_only_as_many_copies_as_were_already_imported(ws: Workspace) -> None:
    ws.add_file(
        "boa-checking-personal",
        "a.csv",
        boa_checking_csv([("01/05/2026", "STARBUCKS", "-4.50")]),
    )
    ws.add_file(
        "boa-checking-personal",
        "b.csv",
        boa_checking_csv(
            [("01/05/2026", "STARBUCKS", "-4.50"), ("01/05/2026", "STARBUCKS", "-4.50")]
        ),
    )

    report = ws.ledger().rescan()

    assert report.transactions_added == 2
    assert report.duplicates_dropped == 1
    assert len(ws.ledger().transactions()) == 2
