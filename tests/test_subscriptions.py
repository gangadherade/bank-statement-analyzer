"""Recurring subscriptions: detection, the computed columns, the date range
and dismissal, all through `Ledger`.

A series is charges at one cleaned-up merchant, each within ±10% of the
latest (inclusive), spaced weekly (5-9 days), monthly (25-35 days) or
annually (355-375 days), with at least 3 charges (2 for annual)."""

from __future__ import annotations

import datetime as dt
import io

import pandas as pd
import pytest

from analyzer import DateRange, Ledger
from analyzer.ledger import SUBSCRIPTION_COLUMNS
from conftest import Workspace, boa_card_csv, boa_checking_csv

D = dt.date


def _card(ws: Workspace, charges: list[tuple[dt.date, str, str]], name: str = "card.csv") -> None:
    """Card rows given as (date, payee, amount spent); purchases are stored negative."""
    ws.add_file(
        "boa-card",
        name,
        boa_card_csv([(f"{d:%m/%d/%Y}", payee, f"-{amount}") for d, payee, amount in charges]),
    )


def _scan(ws: Workspace) -> Ledger:
    ledger = ws.ledger()
    ledger.rescan()
    return ledger


def _row(view: pd.DataFrame, merchant: str) -> dict[str, object]:
    rows = view[view["merchant"] == merchant]
    assert len(rows) == 1, view
    return dict(rows.iloc[0])


def _monthly(payee: str, amount: str, *dates: dt.date) -> list[tuple[dt.date, str, str]]:
    return [(d, payee, amount) for d in dates]


# ---- cadences -----------------------------------------------------------------


def test_monthly_subscription(ws: Workspace) -> None:
    _card(ws, _monthly("NETFLIX.COM 866-579-7172 CA", "15.49",
                       D(2025, 10, 5), D(2025, 11, 5), D(2025, 12, 6), D(2026, 1, 5)))
    view = _scan(ws).subscriptions()
    assert list(view.columns) == SUBSCRIPTION_COLUMNS
    assert _row(view, "NETFLIX.COM") == {
        "merchant": "NETFLIX.COM",
        "cadence": "monthly",
        "charges": 4,
        "last charge": D(2026, 1, 5),
        "latest amount": 15.49,
        "next expected": D(2026, 2, 5),
        "annualized cost": pytest.approx(15.49 * 12),
    }


def test_weekly_subscription(ws: Workspace) -> None:
    _card(ws, _monthly("WEEKLY BOX", "20.00",
                       D(2026, 1, 1), D(2026, 1, 8), D(2026, 1, 14), D(2026, 1, 23)))
    row = _row(_scan(ws).subscriptions(), "WEEKLY BOX")
    assert (row["cadence"], row["charges"]) == ("weekly", 4)
    assert row["next expected"] == D(2026, 1, 30)
    assert row["annualized cost"] == pytest.approx(20.00 * 52)


def test_annual_subscription_needs_only_two_charges(ws: Workspace) -> None:
    _card(ws, _monthly("AMAZON PRIME", "139.00", D(2025, 2, 10), D(2026, 2, 12)))
    row = _row(_scan(ws).subscriptions(), "AMAZON PRIME")
    assert (row["cadence"], row["charges"]) == ("annual", 2)
    assert row["next expected"] == D(2027, 2, 12)
    assert row["annualized cost"] == pytest.approx(139.00)


@pytest.mark.parametrize(
    ("gaps", "cadence"),
    [
        ((5, 9), "weekly"),
        ((25, 35), "monthly"),
        ((355, 375), "annual"),
    ],
)
def test_cadence_window_edges_are_inclusive(
    ws: Workspace, gaps: tuple[int, int], cadence: str
) -> None:
    start = D(2024, 1, 1)
    dates = [start, start + dt.timedelta(gaps[0]), start + dt.timedelta(gaps[0] + gaps[1])]
    _card(ws, _monthly("SOME SERVICE", "10.00", *dates))
    row = _row(_scan(ws).subscriptions(), "SOME SERVICE")
    assert (row["cadence"], row["charges"]) == (cadence, 3)


@pytest.mark.parametrize("gaps", [(4, 4), (10, 10), (24, 24), (36, 36), (354, 354), (376, 376)])
def test_gaps_outside_every_window_are_not_recurring(
    ws: Workspace, gaps: tuple[int, int]
) -> None:
    start = D(2024, 1, 1)
    dates = [start, start + dt.timedelta(gaps[0]), start + dt.timedelta(gaps[0] + gaps[1])]
    _card(ws, _monthly("SOME SERVICE", "10.00", *dates))
    assert _scan(ws).subscriptions().empty


def test_monthly_subscription_is_not_also_annual(ws: Workspace) -> None:
    dates = [D(2025, m, 3) for m in range(1, 13)] + [D(2026, 1, 3)]
    _card(ws, _monthly("SPOTIFY USA", "11.99", *dates))
    view = _scan(ws).subscriptions()
    assert len(view) == 1
    assert (_row(view, "SPOTIFY USA")["cadence"], _row(view, "SPOTIFY USA")["charges"]) == (
        "monthly",
        13,
    )


# ---- amounts ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("earlier", "found"),
    [
        ("9.00", True),  # exactly 10% below the latest 10.00
        ("11.00", True),  # exactly 10% above
        ("8.99", False),  # just outside
        ("11.01", False),
    ],
)
def test_amounts_within_ten_percent_of_the_latest_inclusive(
    ws: Workspace, earlier: str, found: bool
) -> None:
    _card(
        ws,
        [
            (D(2025, 11, 1), "GYM CLUB", earlier),
            (D(2025, 12, 1), "GYM CLUB", earlier),
            (D(2026, 1, 1), "GYM CLUB", "10.00"),
        ],
    )
    assert (not _scan(ws).subscriptions().empty) is found


def test_one_off_purchases_at_the_same_merchant_are_skipped(ws: Workspace) -> None:
    charges = _monthly("AMAZON MKTPL", "14.99",
                       D(2025, 9, 15), D(2025, 10, 15), D(2025, 11, 15), D(2025, 12, 15))
    charges += [
        (D(2025, 9, 20), "AMAZON MKTPL", "54.10"),
        (D(2025, 10, 2), "AMAZON MKTPL", "15.50"),  # similar amount, off cadence
        (D(2025, 11, 30), "AMAZON MKTPL", "230.00"),
        (D(2025, 12, 16), "AMAZON MKTPL", "8.25"),
    ]
    _card(ws, charges)
    row =_row(_scan(ws).subscriptions(), "AMAZON MKTPL")
    assert (row["cadence"], row["charges"]) == ("monthly", 4)
    assert (row["last charge"], row["latest amount"]) == (D(2025, 12, 15), 14.99)


def test_a_price_change_switches_to_the_new_price_once_it_has_a_series(ws: Workspace) -> None:
    old = _monthly("STREAMER", "10.00", *(D(2025, m, 1) for m in range(1, 9)))
    new = _monthly("STREAMER", "13.00", D(2025, 9, 1), D(2025, 10, 1), D(2025, 11, 1))
    _card(ws, old + new)
    row = _row(_scan(ws).subscriptions(), "STREAMER")
    assert (row["latest amount"], row["charges"], row["last charge"]) == (
        13.00,
        3,
        D(2025, 11, 1),
    )


# ---- minimum counts -------------------------------------------------------------


def test_two_monthly_charges_are_not_enough(ws: Workspace) -> None:
    _card(ws, _monthly("NETFLIX.COM", "15.49", D(2025, 12, 5), D(2026, 1, 5)))
    assert _scan(ws).subscriptions().empty


def test_two_weekly_charges_are_not_enough(ws: Workspace) -> None:
    _card(ws, _monthly("WEEKLY BOX", "20.00", D(2026, 1, 1), D(2026, 1, 8)))
    assert _scan(ws).subscriptions().empty


def test_one_annual_charge_is_not_enough(ws: Workspace) -> None:
    _card(ws, _monthly("AMAZON PRIME", "139.00", D(2026, 2, 12)))
    assert _scan(ws).subscriptions().empty


# ---- which transactions are charges ------------------------------------------------


def test_only_spend_counts_not_transfers_not_income_or_credits(ws: Workspace) -> None:
    ws.add_file(
        "boa-checking-personal",
        "checking.csv",
        boa_checking_csv(
            [
                # Deposits are income, never charges.
                ("11/01/2025", "PAYROLL ACME CORP DES:DIR DEP", "2,500.00"),
                ("12/01/2025", "PAYROLL ACME CORP DES:DIR DEP", "2,500.00"),
                ("01/01/2026", "PAYROLL ACME CORP DES:DIR DEP", "2,500.00"),
                # Monthly outflows, later moved to Transfer.
                ("11/03/2025", "TRANSFER TO SAVINGS", "-500.00"),
                ("12/03/2025", "TRANSFER TO SAVINGS", "-500.00"),
                ("01/03/2026", "TRANSFER TO SAVINGS", "-500.00"),
            ]
        ),
    )
    # Monthly card credits are negative spend, not charges.
    ws.add_file(
        "boa-card",
        "card.csv",
        boa_card_csv(
            [
                ("11/10/2025", "CASHBACK BONUS", "5.00"),
                ("12/10/2025", "CASHBACK BONUS", "5.00"),
                ("01/10/2026", "CASHBACK BONUS", "5.00"),
            ]
        ),
    )
    ledger = _scan(ws)
    assert set(ledger.subscriptions()["merchant"]) == {"TRANSFER TO SAVINGS"}
    transfers = ledger.transactions()
    for txn_id in transfers.index[transfers["merchant"] == "TRANSFER TO SAVINGS"]:
        ledger.set_category(int(txn_id), "Transfer")
    assert ledger.subscriptions().empty


def test_charges_from_different_accounts_join_one_series(ws: Workspace) -> None:
    ws.add_file(
        "boa-checking-personal",
        "checking.csv",
        boa_checking_csv([("11/05/2025", "NETFLIX.COM", "-15.49")]),
    )
    _card(ws, _monthly("NETFLIX.COM", "15.49", D(2025, 12, 5), D(2026, 1, 5)))
    assert _row(_scan(ws).subscriptions(), "NETFLIX.COM")["charges"] == 3


# ---- computed columns -------------------------------------------------------------


@pytest.mark.parametrize(
    ("dates", "expected"),
    [
        ((D(2025, 11, 30), D(2025, 12, 31), D(2026, 1, 31)), D(2026, 2, 28)),
        ((D(2023, 11, 30), D(2023, 12, 31), D(2024, 1, 31)), D(2024, 2, 29)),  # leap year
        ((D(2025, 10, 31), D(2025, 11, 30), D(2025, 12, 31)), D(2026, 1, 31)),  # year end
        ((D(2025, 12, 31), D(2026, 1, 31), D(2026, 3, 2)), D(2026, 4, 2)),
    ],
)
def test_next_monthly_date_is_one_calendar_month_later(
    ws: Workspace, dates: tuple[dt.date, ...], expected: dt.date
) -> None:
    _card(ws, _monthly("SOME SERVICE", "10.00", *dates))
    assert _row(_scan(ws).subscriptions(), "SOME SERVICE")["next expected"] == expected


def test_next_annual_date_after_february_29(ws: Workspace) -> None:
    _card(ws, _monthly("DOMAIN RENEWAL", "20.00", D(2023, 3, 1), D(2024, 2, 29)))
    assert _row(_scan(ws).subscriptions(), "DOMAIN RENEWAL")["next expected"] == D(2025, 2, 28)


def test_largest_annualized_cost_first(ws: Workspace) -> None:
    _card(
        ws,
        _monthly("CHEAP APP", "2.99", D(2025, 11, 1), D(2025, 12, 1), D(2026, 1, 1))
        + _monthly("AMAZON PRIME", "139.00", D(2025, 1, 1), D(2026, 1, 1))
        + _monthly("WEEKLY BOX", "20.00", D(2026, 1, 1), D(2026, 1, 8), D(2026, 1, 15)),
    )
    view = _scan(ws).subscriptions()
    assert list(view["merchant"]) == ["WEEKLY BOX", "AMAZON PRIME", "CHEAP APP"]
    assert list(view["annualized cost"]) == pytest.approx([1040.00, 139.00, 35.88])


# ---- date range ----------------------------------------------------------------------


def test_detection_uses_all_history_and_the_range_picks_what_is_shown(ws: Workspace) -> None:
    _card(
        ws,
        _monthly("NETFLIX.COM", "15.49", D(2025, 10, 5), D(2025, 11, 5), D(2025, 12, 5),
                 D(2026, 1, 5))
        + _monthly("OLD GYM", "30.00", D(2025, 3, 1), D(2025, 4, 1), D(2025, 5, 1)),
    )
    ledger = _scan(ws)
    this_month = DateRange(D(2026, 1, 1), D(2026, 1, 15))  # one Netflix charge
    assert list(ledger.subscriptions(this_month)["merchant"]) == ["NETFLIX.COM"]
    assert _row(ledger.subscriptions(this_month), "NETFLIX.COM")["charges"] == 4
    assert set(ledger.subscriptions(DateRange(D(2025, 1, 1), D(2025, 12, 31)))["merchant"]) == {
        "NETFLIX.COM",
        "OLD GYM",
    }
    assert ledger.subscriptions(DateRange(D(2025, 6, 1), D(2025, 9, 30))).empty
    assert len(ledger.subscriptions()) == 2


# ---- dismissal ------------------------------------------------------------------------


def test_dismissal_hides_a_merchant_and_survives_a_rescan(ws: Workspace) -> None:
    _card(
        ws,
        _monthly("NETFLIX.COM", "15.49", D(2025, 10, 5), D(2025, 11, 5), D(2025, 12, 5))
        + _monthly("GROCER", "50.00", D(2025, 10, 7), D(2025, 11, 7), D(2025, 12, 7)),
    )
    ledger = _scan(ws)
    ledger.dismiss_subscription("GROCER")
    ledger.dismiss_subscription("GROCER")  # twice is harmless
    assert list(ledger.subscriptions()["merchant"]) == ["NETFLIX.COM"]
    assert ledger.dismissed_subscriptions() == ["GROCER"]

    # A new statement with another grocer charge, re-scanned by a fresh Ledger.
    _card(ws, _monthly("GROCER", "50.00", D(2026, 1, 7)), name="card-2.csv")
    again = _scan(ws)
    assert list(again.subscriptions()["merchant"]) == ["NETFLIX.COM"]
    assert again.dismissed_subscriptions() == ["GROCER"]

    again.restore_subscription("GROCER")
    assert _row(again.subscriptions(), "GROCER")["charges"] == 4
    assert again.dismissed_subscriptions() == []
    with pytest.raises(ValueError):
        again.restore_subscription("GROCER")


def test_downloads_match_the_view(ws: Workspace) -> None:
    _card(
        ws,
        _monthly("NETFLIX.COM", "15.49", D(2025, 10, 5), D(2025, 11, 5), D(2025, 12, 5))
        + _monthly("GROCER", "50.00", D(2025, 10, 7), D(2025, 11, 7), D(2025, 12, 7)),
    )
    ledger = _scan(ws)
    ledger.dismiss_subscription("GROCER")
    view = ledger.subscriptions()
    from_csv = pd.read_csv(io.BytesIO(Ledger.to_csv(view)))
    from_xlsx = pd.read_excel(io.BytesIO(Ledger.to_xlsx(view)))
    for exported in (from_csv, from_xlsx):
        assert list(exported.columns) == SUBSCRIPTION_COLUMNS
        assert list(exported["merchant"]) == ["NETFLIX.COM"]
        assert list(exported["annualized cost"]) == pytest.approx([15.49 * 12])


def test_empty_ledger_has_no_subscriptions(ws: Workspace) -> None:
    view = _scan(ws).subscriptions()
    assert view.empty and list(view.columns) == SUBSCRIPTION_COLUMNS
