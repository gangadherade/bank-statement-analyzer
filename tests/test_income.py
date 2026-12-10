"""Income vs expense, and the "Not income" marker.

Income is any deposit into a checking account, unless it is in a group marked
"Not income" (or in Transfer). Card credits are never income. Expense is the
spend from `spend_by_category`."""

from __future__ import annotations

import datetime as dt
import io
import sqlite3
from pathlib import Path

import pandas as pd
import pytest

from analyzer import DateRange, Ledger, load_config, preset_range
from conftest import Workspace, boa_card_csv, boa_checking_csv

TODAY = dt.date(2026, 1, 15)
ALL_TIME = preset_range("All time", TODAY)


def _ledger(ws: Workspace) -> Ledger:
    ws.add_file(
        "boa-checking-personal",
        "statement.csv",
        boa_checking_csv(
            [
                ("11/20/2025", "PAYROLL ACME CORP DES:DIR DEP", "2,500.00"),
                ("12/03/2025", "WHOLEFDS SEA 10234", "-80.00"),
                ("12/15/2025", "EMPLOYER EXPENSES DES:REIMB", "150.00"),
                ("01/03/2026", "PAYROLL ACME CORP DES:DIR DEP", "2,500.00"),
                ("01/04/2026", "CORNER BAKERY 0042", "-12.00"),
                ("01/10/2026", "IRS TREAS 310 DES:TAX REF", "400.00"),
            ]
        ),
    )
    ws.add_file(
        "boa-card",
        "statement.csv",
        boa_card_csv(
            [
                ("12/10/2025", "FOOT LOCKER - 01007 ANYTOWN NC", "-100.00"),
                ("01/06/2026", "FOOT LOCKER - 01007 ANYTOWN NC", "100.00"),  # the return
                ("01/07/2026", "STARBUCKS #1234 SEATTLE WA", "-5.00"),
                ("01/08/2026", "CASHBACK REWARD", "25.00"),
            ]
        ),
    )
    ledger = ws.ledger()
    ledger.rescan()
    return ledger


def _id(ledger: Ledger, merchant: str) -> int:
    txns = ledger.transactions()
    return int(txns.index[txns["merchant"] == merchant][0])


def _row(view: pd.DataFrame, month: str) -> list[float]:
    """Income, expense and net for one month, or for `Total`."""
    (row,) = view.loc[view["month"] == month, ["income", "expense", "net"]].values.tolist()
    return [float(v) for v in row]


def _totals(view: pd.DataFrame) -> dict[str, float]:
    return dict(zip(("income", "expense", "net"), _row(view, "Total"), strict=True))


def _income_by_month(view: pd.DataFrame) -> dict[str, float]:
    return dict(zip(view["month"], view["income"]))


# ---- income ----------------------------------------------------------------------


def test_checking_deposits_are_income(ws: Workspace) -> None:
    ledger = _ledger(ws)

    view = ledger.income_vs_expense(ALL_TIME)

    assert _income_by_month(view) == {
        "2025-11": 2500.0,
        "2025-12": 150.0,
        "2026-01": 2900.0,
        "Total": 5550.0,
    }


def test_card_credits_are_never_income(ws: Workspace) -> None:
    ledger = _ledger(ws)
    january = preset_range("This month", TODAY)

    view = ledger.income_vs_expense(january)

    # January income is only the checking paycheck and tax refund; the shoe
    # return and the cashback are negative expense instead.
    assert _totals(view)["income"] == 2900.0
    assert _totals(view)["expense"] == 12.0 + 5.0 - 100.0 - 25.0


def test_not_income_group_is_marked_in_sqlite(ws: Workspace) -> None:
    ledger = _ledger(ws)

    with ledger._db() as db:  # noqa: SLF001 - checking the stored marker itself
        marked = db.execute(
            "SELECT name FROM categories WHERE not_income = 1 AND parent_id IS NULL"
        ).fetchall()
        children = db.execute(
            "SELECT c.name FROM categories c JOIN categories p ON p.id = c.parent_id"
            " WHERE p.not_income = 1 ORDER BY c.name"
        ).fetchall()

    assert marked == [("Not income",)]
    assert children == [("Refund",), ("Reimbursement",), ("Tax Refund",)]


@pytest.mark.parametrize(
    "category", ["Not income › Reimbursement", "Not income › Tax Refund", "Not income"]
)
def test_moving_a_deposit_to_not_income_removes_it_from_income(
    ws: Workspace, category: str
) -> None:
    ledger = _ledger(ws)

    ledger.set_category(_id(ledger, "IRS TREAS"), category)
    view = ledger.income_vs_expense(ALL_TIME)

    assert _income_by_month(view)["2026-01"] == 2500.0
    assert _totals(view)["income"] == 5150.0
    # Nor does it become negative expense.
    assert _totals(view)["expense"] == 72.0
    assert not any(c.startswith("Not income") for c in ledger.spend_by_category()["category"])


def test_transfer_deposits_are_not_income(ws: Workspace) -> None:
    ledger = _ledger(ws)

    ledger.set_category(_id(ledger, "EMPLOYER EXPENSES"), "Transfer")

    assert _income_by_month(ledger.income_vs_expense(ALL_TIME))["2025-12"] == 0.0


def test_marker_survives_a_rename(ws: Workspace) -> None:
    ledger = _ledger(ws)
    ledger.set_category(_id(ledger, "IRS TREAS"), "Not income › Tax Refund")
    ledger.set_category(_id(ledger, "CORNER BAKERY"), "Not income › Refund")
    with ledger._db() as db, db:  # noqa: SLF001 - renaming arrives with ticket 07
        db.execute(
            "UPDATE categories SET name = 'Not counted'"
            " WHERE name = 'Not income' AND parent_id IS NULL"
        )

    view = ledger.income_vs_expense(ALL_TIME)

    assert "Not counted › Tax Refund" in ledger.categories()
    assert _totals(view)["income"] == 5150.0
    # Spend reads the same marker: the bakery stays out of spend.
    assert "CORNER BAKERY" not in set(ledger.top_merchants(ALL_TIME)["merchant"])
    assert not any(c.startswith("Not counted") for c in ledger.spend_by_category()["category"])


def test_starter_not_income_must_name_a_group(ws: Workspace, tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("categories:\n  Not income: [Refund]\nnot_income: [Refund]\n")

    with pytest.raises(ValueError, match="'Refund'"):
        Ledger(load_config(ws.config_path), ws.db_path, bad)


def test_a_group_named_not_income_without_the_marker_counts(ws: Workspace) -> None:
    ledger = _ledger(ws)
    ledger.set_category(_id(ledger, "IRS TREAS"), "Not income › Tax Refund")
    with ledger._db() as db, db:  # noqa: SLF001 - unmarking arrives with ticket 07
        db.execute("UPDATE categories SET not_income = 0")

    assert _totals(ledger.income_vs_expense(ALL_TIME))["income"] == 5550.0


# ---- expense, months and totals ---------------------------------------------------


@pytest.mark.parametrize(
    "preset", ["This month", "Last month", "YTD", "Last 12 months", "All time"]
)
def test_expense_equals_the_spend_by_category_total(ws: Workspace, preset: str) -> None:
    ledger = _ledger(ws)
    date_range = preset_range(preset, TODAY)

    view = ledger.income_vs_expense(date_range)
    spend = ledger.spend_by_category(date_range)

    assert _totals(view)["expense"] == pytest.approx(spend["total"].sum())
    by_month = view.set_index("month")["expense"]
    for month in spend.columns[1:-1]:
        assert by_month[month] == pytest.approx(spend[month].sum())


def test_per_month_rows_and_range_totals(ws: Workspace) -> None:
    ledger = _ledger(ws)

    view = ledger.income_vs_expense(preset_range("Last 12 months", TODAY))

    months = [f"2025-{m:02d}" for m in range(2, 13)] + ["2026-01"]
    assert list(view.columns) == ["month", "income", "expense", "net"]
    assert list(view["month"]) == [*months, "Total"]
    assert _row(view, "2025-03") == [0.0, 0.0, 0.0]
    assert _row(view, "2025-12") == [150.0, 180.0, -30.0]
    assert _row(view, "2026-01") == [2900.0, -108.0, 3008.0]
    assert _totals(view) == {"income": 5550.0, "expense": 72.0, "net": 5478.0}
    # The total row is the sum of the month rows.
    month_rows = view[view["month"] != "Total"]
    for column, total in _totals(view).items():
        assert float(month_rows[column].sum()) == pytest.approx(total)


def test_all_time_spans_the_months_with_income_or_spend(ws: Workspace) -> None:
    ledger = _ledger(ws)

    view = ledger.income_vs_expense(ALL_TIME)

    # November has only a paycheck: income, but no spend.
    assert list(view["month"]) == ["2025-11", "2025-12", "2026-01", "Total"]


def test_empty_range_gives_zero_months_and_totals(ws: Workspace) -> None:
    ledger = _ledger(ws)

    view = ledger.income_vs_expense(DateRange(dt.date(2020, 1, 1), dt.date(2020, 1, 31)))

    assert view.values.tolist() == [["2020-01", 0.0, 0.0, 0.0], ["Total", 0.0, 0.0, 0.0]]


def test_empty_ledger_gives_only_a_zero_total(ws: Workspace) -> None:
    view = ws.ledger().income_vs_expense()

    assert view.values.tolist() == [["Total", 0.0, 0.0, 0.0]]


def test_downloads_match_the_view(ws: Workspace) -> None:
    ledger = _ledger(ws)
    view = ledger.income_vs_expense(preset_range("Last 12 months", TODAY))

    from_csv = pd.read_csv(io.BytesIO(Ledger.to_csv(view)))
    from_xlsx = pd.read_excel(io.BytesIO(Ledger.to_xlsx(view)), engine="openpyxl")

    for exported in (from_csv, from_xlsx):
        pd.testing.assert_frame_equal(exported, view, check_dtype=False)


# ---- upgrade -----------------------------------------------------------------------


def test_database_from_before_the_marker_is_upgraded(ws: Workspace) -> None:
    ledger = _ledger(ws)
    ledger.set_category(_id(ledger, "IRS TREAS"), "Not income › Tax Refund")
    # Take the database back to ticket 08's schema: no marker column.
    with sqlite3.connect(ws.db_path) as db:
        db.execute("ALTER TABLE categories DROP COLUMN not_income")
    db.close()

    upgraded = ws.ledger()

    assert _totals(upgraded.income_vs_expense(ALL_TIME))["income"] == 5150.0
    with upgraded._db() as db:  # noqa: SLF001 - checking the stored marker itself
        marked = db.execute("SELECT name FROM categories WHERE not_income = 1").fetchall()
    assert marked == [("Not income",)]


def test_upgrade_marks_by_name_only_once(ws: Workspace) -> None:
    ledger = _ledger(ws)
    with sqlite3.connect(ws.db_path) as db:
        db.execute("ALTER TABLE categories DROP COLUMN not_income")
    db.close()
    ws.ledger()
    # After the upgrade, the owner unmarks the group (ticket 07) ...
    with sqlite3.connect(ws.db_path) as db:
        db.execute("UPDATE categories SET not_income = 0")
    db.close()

    # ... and a later start doesn't mark it again.
    ws.ledger()
    with ledger._db() as db:  # noqa: SLF001 - checking the stored marker itself
        assert db.execute("SELECT COUNT(*) FROM categories WHERE not_income = 1").fetchone() == (
            0,
        )
