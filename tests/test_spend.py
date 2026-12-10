"""Spend by category and top merchants, and date ranges on every query.

Spend is money out as a positive number. Card credits are negative spend in
their merchant's category; checking deposits are income, never spend; the
Transfer category and the "Not income" group are left out."""

from __future__ import annotations

import datetime as dt
import io

import pandas as pd
import pytest

from analyzer import DateRange, Ledger, preset_range
from conftest import Workspace, boa_card_csv, boa_checking_csv

TODAY = dt.date(2026, 1, 15)


def _ledger(ws: Workspace) -> Ledger:
    ws.add_file(
        "boa-checking-personal",
        "statement.csv",
        boa_checking_csv(
            [
                ("11/20/2025", "PAYROLL ACME CORP DES:DIR DEP", "2,500.00"),
                ("12/03/2025", "WHOLEFDS SEA 10234", "-80.00"),
                ("12/20/2025", "Online Banking payment to CRD 2222 Confirmation# 20002", "-300.00"),
                ("01/03/2026", "PAYROLL ACME CORP DES:DIR DEP", "2,500.00"),
                ("01/04/2026", "CORNER BAKERY 0042", "-12.00"),
            ]
        ),
    )
    ws.add_file(
        "boa-card",
        "statement.csv",
        boa_card_csv(
            [
                ("12/05/2025", "STARBUCKS #1234 SEATTLE WA", "-6.00"),
                ("12/10/2025", "FOOT LOCKER - 01007 ANYTOWN NC", "-100.00"),
                ("12/21/2025", "PAYMENT - THANK YOU", "300.00"),
                ("01/06/2026", "FOOT LOCKER - 01007 ANYTOWN NC", "100.00"),  # the return
                ("01/07/2026", "STARBUCKS #1234 SEATTLE WA", "-5.00"),
                ("01/08/2026", "SHELL OIL 10008", "-40.00"),
                ("01/09/2026", "WHOLEFDS SEA 10234", "-60.00"),
            ]
        ),
    )
    ledger = ws.ledger()
    ledger.rescan()
    return ledger


def _by_category(view: pd.DataFrame) -> dict[str, float]:
    return dict(zip(view["category"], view["total"]))


# ---- date ranges on the existing views ---------------------------------------


@pytest.mark.parametrize(
    ("preset", "dates"),
    [
        ("This month", {"2026-01-03", "2026-01-04", "2026-01-06", "2026-01-07", "2026-01-08",
                        "2026-01-09"}),
        ("Last month", {"2025-12-03", "2025-12-05", "2025-12-10", "2025-12-20", "2025-12-21"}),
        ("YTD", {"2026-01-03", "2026-01-04", "2026-01-06", "2026-01-07", "2026-01-08",
                 "2026-01-09"}),
        ("Last 12 months", {"2025-11-20", "2025-12-03", "2025-12-05", "2025-12-10",
                            "2025-12-20", "2025-12-21", "2026-01-03", "2026-01-04",
                            "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"}),
        ("All time", {"2025-11-20", "2025-12-03", "2025-12-05", "2025-12-10", "2025-12-20",
                      "2025-12-21", "2026-01-03", "2026-01-04", "2026-01-06", "2026-01-07",
                      "2026-01-08", "2026-01-09"}),
    ],
)
def test_transactions_are_limited_to_each_preset(
    ws: Workspace, preset: str, dates: set[str]
) -> None:
    ledger = _ledger(ws)

    view = ledger.transactions(preset_range(preset, TODAY))

    assert {d.isoformat() for d in view["date"]} == dates


def test_range_ends_are_inclusive(ws: Workspace) -> None:
    ledger = _ledger(ws)

    view = ledger.transactions(DateRange(dt.date(2025, 12, 5), dt.date(2025, 12, 10)))

    assert [d.isoformat() for d in view["date"]] == ["2025-12-10", "2025-12-05"]


def test_review_queue_and_its_count_follow_the_range(ws: Workspace) -> None:
    ledger = _ledger(ws)
    january = preset_range("This month", TODAY)

    queue = ledger.review_queue(january)

    assert set(queue["merchant"]) == {"CORNER BAKERY", "PAYROLL ACME CORP"}
    assert ledger.uncategorized_count(january) == 2
    # No range still means everything, except the card payoff pair: detected
    # transfers need no category, so they stay out of the queue.
    assert ledger.uncategorized_count() == len(ledger.review_queue()) == 3


# ---- spend by category -------------------------------------------------------


def test_shoe_return_nets_shopping_to_zero_and_leaves_income_alone(ws: Workspace) -> None:
    ledger = _ledger(ws)
    all_time = preset_range("All time", TODAY)

    spend = _by_category(ledger.spend_by_category(all_time))

    assert spend["Shopping › Clothing"] == 0.0
    # The return is not income: it shows only as negative spend, and the
    # paychecks are the only positive checking amounts.
    by_month = ledger.spend_by_category(all_time).set_index("category")
    assert by_month.loc["Shopping › Clothing", "2025-12"] == 100.0
    assert by_month.loc["Shopping › Clothing", "2026-01"] == -100.0
    assert "Income" not in spend and "Income › Salary" not in spend


def test_spend_per_category_and_month(ws: Workspace) -> None:
    ledger = _ledger(ws)

    view = ledger.spend_by_category(preset_range("Last 12 months", TODAY))

    months = [f"2025-{m:02d}" for m in range(2, 13)] + ["2026-01"]
    assert list(view.columns) == ["category", *months, "total"]
    rows = view.set_index("category")
    assert rows.loc["Food › Groceries", "2025-12"] == 80.0  # checking debit
    assert rows.loc["Food › Groceries", "2026-01"] == 60.0  # card purchase
    assert rows.loc["Food › Groceries", "total"] == 140.0
    assert rows.loc["Food › Coffee", "total"] == 11.0
    assert rows.loc["Transport › Fuel", "2025-11"] == 0.0
    # Largest total first.
    assert list(view["total"]) == sorted(view["total"], reverse=True)


def test_checking_deposits_are_not_spend(ws: Workspace) -> None:
    ledger = _ledger(ws)

    view = ledger.spend_by_category(preset_range("All time", TODAY))

    # Payroll deposits (Uncategorized) don't offset Uncategorized spend: only
    # the bakery is in it. The card payoff is a detected transfer, so neither
    # side is.
    assert _by_category(view)["Uncategorized"] == 12.0


def test_all_time_spans_the_months_with_data(ws: Workspace) -> None:
    ledger = _ledger(ws)

    view = ledger.spend_by_category(preset_range("All time", TODAY))

    # November has only a paycheck, so spend starts in December.
    assert list(view.columns) == ["category", "2025-12", "2026-01", "total"]


def test_transfer_and_not_income_are_not_spend(ws: Workspace) -> None:
    ledger = _ledger(ws)
    with ledger._db() as db, db:  # noqa: SLF001 - no correction UI until ticket 06
        db.execute(
            "UPDATE transactions SET category_id ="
            " (SELECT id FROM categories WHERE name = 'Transfer' AND parent_id IS NULL)"
            " WHERE description LIKE 'Online Banking payment%'"
        )
        db.execute(
            "UPDATE transactions SET category_id ="
            " (SELECT c.id FROM categories c JOIN categories p ON p.id = c.parent_id"
            "  WHERE p.name = 'Not income' AND c.name = 'Refund')"
            " WHERE description LIKE 'CORNER BAKERY%'"
        )

    view = ledger.spend_by_category(preset_range("All time", TODAY))
    merchants = ledger.top_merchants(preset_range("All time", TODAY))

    assert not any(c.startswith(("Transfer", "Not income")) for c in view["category"])
    assert "CORNER BAKERY" not in set(merchants["merchant"])
    assert "ONLINE BANKING PAYMENT TO CRD" not in set(merchants["merchant"])


def test_empty_range_gives_an_empty_table(ws: Workspace) -> None:
    ledger = _ledger(ws)

    view = ledger.spend_by_category(DateRange(dt.date(2020, 1, 1), dt.date(2020, 1, 31)))

    assert view.empty
    assert list(view.columns) == ["category", "2020-01", "total"]
    assert ledger.top_merchants(DateRange(dt.date(2020, 1, 1), dt.date(2020, 1, 31))).empty


# ---- top merchants -----------------------------------------------------------


def test_top_merchants_are_ranked_by_spend_in_the_range(ws: Workspace) -> None:
    ledger = _ledger(ws)

    view = ledger.top_merchants(preset_range("Last 12 months", TODAY))

    assert list(view.columns) == ["rank", "merchant", "transactions", "spend"]
    # The card payoff and its payment credit are a detected transfer: not listed.
    assert list(view["merchant"]) == [
        "WHOLEFDS SEA",
        "SHELL OIL",
        "CORNER BAKERY",
        "STARBUCKS",
        "FOOT LOCKER",
    ]
    assert list(view["spend"]) == [140.0, 40.0, 12.0, 11.0, 0.0]
    assert list(view["rank"]) == [1, 2, 3, 4, 5]
    assert view.set_index("merchant").loc["STARBUCKS", "transactions"] == 2


def test_top_merchants_follow_the_range(ws: Workspace) -> None:
    ledger = _ledger(ws)

    view = ledger.top_merchants(preset_range("This month", TODAY))

    assert list(view["merchant"][:3]) == ["WHOLEFDS SEA", "SHELL OIL", "CORNER BAKERY"]
    assert view.set_index("merchant").loc["FOOT LOCKER", "spend"] == -100.0


# ---- downloads -----------------------------------------------------------------


@pytest.mark.parametrize("query", ["spend_by_category", "top_merchants"])
def test_downloads_match_the_view(ws: Workspace, query: str) -> None:
    ledger = _ledger(ws)
    view: pd.DataFrame = getattr(ledger, query)(preset_range("Last 12 months", TODAY))

    from_csv = pd.read_csv(io.BytesIO(Ledger.to_csv(view)))
    from_xlsx = pd.read_excel(io.BytesIO(Ledger.to_xlsx(view)), engine="openpyxl")

    for exported in (from_csv, from_xlsx):
        assert list(exported.columns) == list(view.columns)
        pd.testing.assert_frame_equal(exported, view, check_dtype=False)
