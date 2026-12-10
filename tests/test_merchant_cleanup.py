"""A merchant written several ways gets one cleaned-up name (NETFLIX.COM,
Netflix 1 844..., NETFLIX.COM NETFLIX.COM -> NETFLIX). Rules saved under the
old spellings keep matching, and stored names are re-cleaned once without
touching categories."""

from __future__ import annotations

from conftest import Workspace, boa_card_csv


def _netflix_months(ws: Workspace) -> None:
    ws.add_file(
        "boa-card",
        "netflix.csv",
        boa_card_csv(
            [
                ("10/05/2025", "NETFLIX.COM NETFLIX.COM CA", "-15.49"),
                ("11/05/2025", "Netflix 1 8445052993 CA", "-15.49"),
                ("12/05/2025", "Netflix.com netflix.com CA", "-15.49"),
            ]
        ),
    )


def test_one_merchant_written_three_ways_is_one_subscription(ws: Workspace) -> None:
    _netflix_months(ws)
    ledger = ws.ledger()
    ledger.rescan()

    assert set(ledger.transactions()["merchant"]) == {"NETFLIX"}
    subs = ledger.subscriptions()
    assert list(subs["merchant"]) == ["NETFLIX"]
    assert list(subs["charges"]) == [3]


def test_rules_saved_with_web_addresses_still_match(ws: Workspace) -> None:
    ledger = ws.ledger()
    with ledger._db() as db, db:  # a learned rule saved before this clean-up
        (cat,) = db.execute(
            "SELECT c.id FROM categories c JOIN categories p ON p.id = c.parent_id"
            " WHERE p.name = 'Food' AND c.name = 'Dining'"
        ).fetchone()
        db.execute(
            "INSERT INTO rules (pattern, category_id, source) VALUES ('PIZZA.COM', ?, 'learned')",
            (cat,),
        )
    ws.add_file(
        "boa-card",
        "jan.csv",
        boa_card_csv(
            [
                ("01/07/2026", "PIZZA.COM 555-0100 CA", "-20.00"),
                ("01/08/2026", "ZOOM.COM 888-799-9666 CA", "-15.99"),  # starter rule ZOOM.COM
            ]
        ),
    )

    ledger.rescan()

    txns = ledger.transactions().set_index("merchant")
    assert txns.loc["PIZZA", "category"] == "Food › Dining"
    assert txns.loc["ZOOM", "category"] == "Subscriptions"


def test_stored_names_are_recleaned_once_and_categories_kept(ws: Workspace) -> None:
    _netflix_months(ws)
    ledger = ws.ledger()
    ledger.rescan()
    netflix_id = int(ledger.transactions().index[0])
    ledger.set_category(netflix_id, "Entertainment")
    # Put the database back as the earlier clean-up left it.
    with ledger._db() as db, db:
        db.execute(
            "UPDATE transactions SET merchant = 'NETFLIX.COM NETFLIX.COM' WHERE id = ?",
            (netflix_id,),
        )
        db.execute(
            "INSERT INTO dismissed_subscriptions VALUES ('NETFLIX.COM NETFLIX.COM', '2026-01-01')"
        )
        db.execute("UPDATE meta SET value = '1' WHERE key = 'merchant_cleanup'")

    reopened = ws.ledger()

    txns = reopened.transactions()
    assert txns.loc[netflix_id, "merchant"] == "NETFLIX"
    assert txns.loc[netflix_id, "category"] == "Entertainment"
    assert reopened.dismissed_subscriptions() == ["NETFLIX"]
    assert reopened.subscriptions().empty
