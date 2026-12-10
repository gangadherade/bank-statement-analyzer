"""Automatic transfer detection and the Detected transfers view.

A card payoff is money out of checking and a credit on a configured card,
equal amounts, at most 5 days apart, with payment wording on at least one
side. An own-account move is money out of one configured checking account and
into another, equal amounts, at most 5 days apart. Paired transactions are
neither income nor expense."""

from __future__ import annotations

import datetime as dt
import io
import sqlite3
from typing import Any

import pandas as pd
import pytest
import yaml

from analyzer import DateRange, Ledger, preset_range
from conftest import Workspace, boa_business_card_csv, boa_card_csv, boa_checking_csv

ALL_TIME = preset_range("All time", dt.date(2026, 1, 15))
CHECKING = "boa-checking-personal"
BUSINESS = "boa-checking-business"


def add_business_checking(ws: Workspace) -> None:
    raw: dict[str, Any] = yaml.safe_load(ws.config_path.read_text())
    raw["accounts"][BUSINESS] = {
        "name": "BoA Checking (business)",
        "bank": "boa",
        "type": "checking",
    }
    ws.config_path.write_text(yaml.safe_dump(raw))
    (ws.statements / BUSINESS).mkdir(exist_ok=True)


def scan(ws: Workspace) -> Ledger:
    ledger = ws.ledger()
    ledger.rescan()
    return ledger


def pairs(ledger: Ledger) -> list[tuple[str, str, str]]:
    """(kind, out description, in description) for every detected pair."""
    view = ledger.detected_transfers()
    return list(zip(view["kind"], view["out description"], view["in description"]))


def payoff(
    ws: Workspace,
    checking_desc: str,
    card_desc: str,
    out_date: str = "01/10/2026",
    in_date: str = "01/11/2026",
) -> Ledger:
    ws.add_file(CHECKING, "chk.csv", boa_checking_csv([(out_date, checking_desc, "-300.00")]))
    ws.add_file("boa-card", "card.csv", boa_card_csv([(in_date, card_desc, "300.00")]))
    return scan(ws)


# ---- card payoffs ----------------------------------------------------------------


def test_payoff_with_wording_on_the_card_side_only(ws: Workspace) -> None:
    ledger = payoff(ws, "BILLPAY DES:WEB ID:12345", "PAYMENT - THANK YOU")

    assert pairs(ledger) == [("Card payoff", "BILLPAY DES:WEB ID:12345", "PAYMENT - THANK YOU")]


@pytest.mark.parametrize(
    "card_desc",
    [
        "PAYMENT",
        "PAYMENT FROM CHK 1234 CONF#abc123",
        "ONLINE PAYMENT FROM CHK 1234",
        "ONLINE SCHEDULED PAYMENT FROM CHK 1234",
        "online payment from chk 1234",
    ],
)
def test_card_side_payment_wording(ws: Workspace, card_desc: str) -> None:
    ledger = payoff(ws, "BILLPAY DES:WEB ID:12345", card_desc)

    assert [kind for kind, _, _ in pairs(ledger)] == ["Card payoff"]


@pytest.mark.parametrize(
    "checking_desc",
    [
        "Online Banking payment to CRD 1234 Confirmation# 111",
        "Online Scheduled payment to CRD 1234 Confirmation# 222",
        "Mobile Banking payment to CRD 1234 Confirmation# 333",
        "BANK OF AMERICA CREDIT CARD Bill Payment",
    ],
)
def test_payoff_with_wording_on_the_checking_side_only(ws: Workspace, checking_desc: str) -> None:
    ledger = payoff(ws, checking_desc, "STATEMENT CREDIT")

    assert pairs(ledger) == [("Card payoff", checking_desc, "STATEMENT CREDIT")]


def test_business_card_payoff_is_paired(ws: Workspace) -> None:
    ws.add_file(
        CHECKING,
        "chk.csv",
        boa_checking_csv([("01/10/2026", "Online Banking payment to CRD 9999 Conf# 1", "-75.00")]),
    )
    # The business card export signs a payment negative (issuer's view).
    ws.add_file(
        "boa-business-card",
        "card.csv",
        boa_business_card_csv([("01/12/2026", "PAYMENT FROM CHK 1234 CONF#x", "-75.00")]),
    )

    ledger = scan(ws)

    assert [kind for kind, _, _ in pairs(ledger)] == ["Card payoff"]
    assert list(ledger.detected_transfers()["amount"]) == [75.0]


def test_no_payoff_without_payment_wording(ws: Workspace) -> None:
    # A merchant refund on the card the same size as an unrelated checking payment.
    ledger = payoff(ws, "LANDLORD DES:RENT ID:1", "AMAZON.COM REFUND")

    assert pairs(ledger) == []


def test_late_payment_fee_wording_is_not_payment_wording(ws: Workspace) -> None:
    ledger = payoff(ws, "LANDLORD DES:RENT ID:1", "LATE PAYMENT FEE REVERSAL")

    assert pairs(ledger) == []


def test_card_payment_to_acct_pairs_through_the_card_wording(ws: Workspace) -> None:
    # BoA sometimes writes a card payment as "to ACCT#" instead of "to CRD".
    ledger = payoff(
        ws,
        "Online Scheduled Payment to ACCT# 1234 Confirmation# 999",
        "ONLINE SCHEDULED PAYMENT FROM CHK 1234",
    )

    assert len(pairs(ledger)) == 1


def test_payment_to_acct_is_not_payment_wording_by_itself(ws: Workspace) -> None:
    # A loan payment and a same-size merchant refund on a card never pair.
    ledger = payoff(
        ws,
        "Online Scheduled Payment to ACCT# 6789 Confirmation# 999",
        "AMAZON.COM REFUND",
    )

    assert pairs(ledger) == []
    spend = ledger.top_merchants(ALL_TIME).set_index("merchant")["spend"]
    assert spend["ONLINE SCHEDULED PAYMENT TO ACCT"] == 300.0


def test_payment_to_an_unconfigured_card_stays_spend(ws: Workspace) -> None:
    ws.add_file(
        CHECKING,
        "chk.csv",
        boa_checking_csv([("01/10/2026", "CITI AUTOPAY DES:PAYMENT ID:1", "-120.00")]),
    )

    ledger = scan(ws)

    assert pairs(ledger) == []
    assert ledger.income_vs_expense(ALL_TIME).iloc[-1]["expense"] == 120.0


def test_card_to_card_is_never_paired(ws: Workspace) -> None:
    ws.add_file("boa-card", "card.csv", boa_card_csv([("01/10/2026", "BEST BUY 123", "-50.00")]))
    ws.add_file(
        "boa-business-card",
        "card.csv",
        boa_business_card_csv([("01/10/2026", "PAYMENT FROM CHK 1234", "-50.00")]),
    )

    assert pairs(scan(ws)) == []


def test_card_outflow_never_pairs_with_a_checking_deposit(ws: Workspace) -> None:
    ws.add_file("boa-card", "card.csv", boa_card_csv([("01/10/2026", "PAYMENT", "-50.00")]))
    ws.add_file(
        CHECKING,
        "chk.csv",
        boa_checking_csv([("01/10/2026", "Online Banking payment to CRD 1", "50.00")]),
    )

    assert pairs(scan(ws)) == []


# ---- own-account moves -----------------------------------------------------------


def test_move_between_own_checking_accounts_is_paired_without_wording(ws: Workspace) -> None:
    add_business_checking(ws)
    ws.add_file(BUSINESS, "biz.csv", boa_checking_csv([("01/10/2026", "XFER OUT 77", "-1,000.00")]))
    ws.add_file(CHECKING, "chk.csv", boa_checking_csv([("01/12/2026", "XFER IN 77", "1,000.00")]))

    ledger = scan(ws)

    view = ledger.detected_transfers()
    assert pairs(ledger) == [("Own-account move", "XFER OUT 77", "XFER IN 77")]
    assert list(view["out account"]) == ["BoA Checking (business)"]
    assert list(view["in account"]) == ["BoA Checking (personal)"]


def test_same_account_reversal_is_not_a_move(ws: Workspace) -> None:
    ws.add_file(
        CHECKING,
        "chk.csv",
        boa_checking_csv([("01/10/2026", "DEBIT", "-40.00"), ("01/11/2026", "REVERSAL", "40.00")]),
    )

    assert pairs(scan(ws)) == []


def test_unequal_amounts_or_same_direction_never_pair(ws: Workspace) -> None:
    add_business_checking(ws)
    ws.add_file(
        BUSINESS,
        "biz.csv",
        boa_checking_csv([("01/10/2026", "A", "-100.00"), ("01/10/2026", "B", "-250.00")]),
    )
    ws.add_file(
        CHECKING,
        "chk.csv",
        boa_checking_csv([("01/10/2026", "C", "100.01"), ("01/10/2026", "D", "-250.00")]),
    )

    assert pairs(scan(ws)) == []


def test_accounts_no_longer_in_the_config_are_not_paired(ws: Workspace) -> None:
    add_business_checking(ws)
    ws.add_file(BUSINESS, "biz.csv", boa_checking_csv([("01/10/2026", "XFER OUT", "-500.00")]))
    scan(ws)
    raw: dict[str, Any] = yaml.safe_load(ws.config_path.read_text())
    del raw["accounts"][BUSINESS]
    ws.config_path.write_text(yaml.safe_dump(raw))
    ws.add_file(CHECKING, "chk.csv", boa_checking_csv([("01/11/2026", "XFER IN", "500.00")]))

    assert pairs(scan(ws)) == []


# ---- the 5-day window, ambiguity and one pair per transaction ---------------------


@pytest.mark.parametrize(
    ("out_date", "in_date", "paired"),
    [
        ("01/10/2026", "01/15/2026", True),  # 5 days
        ("01/10/2026", "01/16/2026", False),  # 6 days
        ("01/15/2026", "01/10/2026", True),  # the card side posted first
        ("01/16/2026", "01/10/2026", False),
        ("12/29/2025", "01/03/2026", True),  # across a year end
    ],
)
def test_five_day_window(ws: Workspace, out_date: str, in_date: str, paired: bool) -> None:
    ledger = payoff(ws, "BILLPAY", "PAYMENT", out_date, in_date)

    assert len(pairs(ledger)) == (1 if paired else 0)


def test_five_day_window_for_own_account_moves(ws: Workspace) -> None:
    add_business_checking(ws)
    ws.add_file(
        BUSINESS,
        "biz.csv",
        boa_checking_csv([("01/01/2026", "OUT 5", "-10.00"), ("01/01/2026", "OUT 6", "-20.00")]),
    )
    ws.add_file(
        CHECKING,
        "chk.csv",
        boa_checking_csv([("01/06/2026", "IN 5", "10.00"), ("01/07/2026", "IN 6", "20.00")]),
    )

    ledger = scan(ws)

    assert pairs(ledger) == [("Own-account move", "OUT 5", "IN 5")]
    assert list(ledger.detected_transfers()["days apart"]) == [5]


def test_closest_date_wins(ws: Workspace) -> None:
    ws.add_file(CHECKING, "chk.csv", boa_checking_csv([("01/10/2026", "BILLPAY", "-300.00")]))
    ws.add_file(
        "boa-card",
        "card.csv",
        boa_card_csv(
            [("01/06/2026", "PAYMENT - THANK YOU", "300.00"), ("01/12/2026", "PAYMENT", "300.00")]
        ),
    )

    ledger = scan(ws)

    view = ledger.detected_transfers()
    assert list(view["in date"]) == [dt.date(2026, 1, 12)]
    assert list(view["days apart"]) == [2]


def test_equally_close_candidates_go_to_the_lowest_id(ws: Workspace) -> None:
    ws.add_file(CHECKING, "chk.csv", boa_checking_csv([("01/10/2026", "BILLPAY", "-300.00")]))
    ws.add_file(
        "boa-card",
        "card.csv",
        boa_card_csv(
            [("01/12/2026", "PAYMENT - THANK YOU", "300.00"), ("01/08/2026", "PAYMENT", "300.00")]
        ),
    )

    ledger = scan(ws)

    # Both are 2 days away; the one stored first (lower id) wins.
    assert pairs(ledger) == [("Card payoff", "BILLPAY", "PAYMENT - THANK YOU")]


def test_each_transaction_is_in_at_most_one_pair(ws: Workspace) -> None:
    add_business_checking(ws)
    ws.add_file(
        BUSINESS,
        "biz.csv",
        boa_checking_csv(
            [
                ("01/10/2026", "OUT A", "-200.00"),
                ("01/11/2026", "OUT B", "-200.00"),
                ("01/12/2026", "OUT C", "-200.00"),
            ]
        ),
    )
    ws.add_file(
        CHECKING,
        "chk.csv",
        boa_checking_csv([("01/11/2026", "IN X", "200.00"), ("01/12/2026", "IN Y", "200.00")]),
    )

    ledger = scan(ws)

    # Same-day matches first (B-X, C-Y); A is left with nothing to pair with.
    assert sorted(pairs(ledger)) == [
        ("Own-account move", "OUT B", "IN X"),
        ("Own-account move", "OUT C", "IN Y"),
    ]
    with sqlite3.connect(ws.db_path) as db:
        ids = [i for row in db.execute("SELECT out_id, in_id FROM transfer_pairs") for i in row]
    assert len(ids) == len(set(ids))


def test_a_payoff_and_a_move_compete_for_the_same_outflow(ws: Workspace) -> None:
    add_business_checking(ws)
    ws.add_file(CHECKING, "chk.csv", boa_checking_csv([("01/10/2026", "BILLPAY", "-300.00")]))
    ws.add_file(BUSINESS, "biz.csv", boa_checking_csv([("01/13/2026", "DEPOSIT", "300.00")]))
    ws.add_file("boa-card", "card.csv", boa_card_csv([("01/11/2026", "PAYMENT", "300.00")]))

    ledger = scan(ws)

    assert pairs(ledger) == [("Card payoff", "BILLPAY", "PAYMENT")]


# ---- income and expense ----------------------------------------------------------


def _mixed_ledger(ws: Workspace) -> Ledger:
    add_business_checking(ws)
    ws.add_file(
        CHECKING,
        "chk.csv",
        boa_checking_csv(
            [
                ("01/03/2026", "PAYROLL ACME CORP DES:DIR DEP", "2,500.00"),
                ("01/05/2026", "Online Banking payment to CRD 1234 Conf# 1", "-300.00"),
                ("01/07/2026", "XFER IN", "1,000.00"),
                ("01/08/2026", "WHOLEFDS SEA 10234", "-80.00"),
            ]
        ),
    )
    ws.add_file(BUSINESS, "biz.csv", boa_checking_csv([("01/06/2026", "XFER OUT", "-1,000.00")]))
    ws.add_file(
        "boa-card",
        "card.csv",
        boa_card_csv(
            [
                ("01/06/2026", "PAYMENT - THANK YOU", "300.00"),
                ("01/07/2026", "SHELL OIL 10008", "-40.00"),
            ]
        ),
    )
    return scan(ws)


def test_paired_transactions_are_neither_income_nor_expense(ws: Workspace) -> None:
    ledger = _mixed_ledger(ws)

    assert len(pairs(ledger)) == 2
    total = ledger.income_vs_expense(ALL_TIME).iloc[-1]
    assert (total["income"], total["expense"]) == (2500.0, 120.0)


def test_paired_transactions_are_left_out_of_spend_and_top_merchants(ws: Workspace) -> None:
    ledger = _mixed_ledger(ws)

    spend = ledger.spend_by_category(ALL_TIME)
    assert float(spend["total"].sum()) == 120.0
    merchants = set(ledger.top_merchants(ALL_TIME)["merchant"])
    assert merchants == {"WHOLEFDS SEA", "SHELL OIL"}


def test_paired_transactions_are_left_out_whatever_their_category(ws: Workspace) -> None:
    ledger = _mixed_ledger(ws)
    txns = ledger.transactions()
    for txn_id in txns.index[txns["description"].str.startswith(("XFER", "Online", "PAYMENT"))]:
        ledger.set_category(int(txn_id), "Shopping")

    total = ledger.income_vs_expense(ALL_TIME).iloc[-1]
    assert (total["income"], total["expense"]) == (2500.0, 120.0)
    assert "Shopping" not in set(ledger.spend_by_category(ALL_TIME)["category"])


# ---- across scans ----------------------------------------------------------------


def test_pairs_across_files_and_scans_and_report_the_count(ws: Workspace) -> None:
    ws.add_file(CHECKING, "chk.csv", boa_checking_csv([("01/10/2026", "BILLPAY", "-300.00")]))
    first = ws.ledger().rescan()
    ws.add_file("boa-card", "card.csv", boa_card_csv([("01/11/2026", "PAYMENT", "300.00")]))

    ledger = ws.ledger()
    second = ledger.rescan()

    assert (first.transfers_paired, second.transfers_paired) == (0, 1)
    assert pairs(ledger) == [("Card payoff", "BILLPAY", "PAYMENT")]


def test_pairs_persist_and_are_never_recomputed(ws: Workspace) -> None:
    ws.add_file(CHECKING, "chk.csv", boa_checking_csv([("01/10/2026", "BILLPAY", "-300.00")]))
    ws.add_file("boa-card", "jan14.csv", boa_card_csv([("01/14/2026", "PAYMENT", "300.00")]))
    ledger = scan(ws)
    before = ledger.detected_transfers()
    # A closer candidate arrives later; the existing pair stays as it is.
    ws.add_file(
        "boa-card", "jan10.csv", boa_card_csv([("01/10/2026", "PAYMENT - THANK YOU", "300.00")])
    )

    report = ledger.rescan()
    again = ledger.rescan()

    assert (report.transfers_paired, again.transfers_paired) == (0, 0)
    pd.testing.assert_frame_equal(ledger.detected_transfers(), before)
    assert list(before["days apart"]) == [4]


def test_an_existing_database_is_paired_when_first_opened(ws: Workspace) -> None:
    _mixed_ledger(ws)
    with sqlite3.connect(ws.db_path) as db:  # as a database from before ticket 10
        db.execute("DROP TABLE transfer_pairs")

    ledger = ws.ledger()

    assert len(pairs(ledger)) == 2
    assert ledger.income_vs_expense(ALL_TIME).iloc[-1]["income"] == 2500.0


# ---- the Detected transfers view -------------------------------------------------


def _year_end_ledger(ws: Workspace) -> Ledger:
    return payoff(
        ws,
        "Online Banking payment to CRD 1234 Conf# 1",
        "PAYMENT FROM CHK 1234",
        "12/30/2025",
        "01/02/2026",
    )


def test_view_columns(ws: Workspace) -> None:
    view = _year_end_ledger(ws).detected_transfers()

    assert list(view.columns) == [
        "kind",
        "amount",
        "out date",
        "out account",
        "out description",
        "in date",
        "in account",
        "in description",
        "days apart",
    ]
    assert view.iloc[0].tolist() == [
        "Card payoff",
        300.0,
        dt.date(2025, 12, 30),
        "BoA Checking (personal)",
        "Online Banking payment to CRD 1234 Conf# 1",
        dt.date(2026, 1, 2),
        "BoA Card",
        "PAYMENT FROM CHK 1234",
        3,
    ]
    assert view.index.name == "id"


@pytest.mark.parametrize(
    ("start", "end", "listed"),
    [
        (dt.date(2025, 12, 1), dt.date(2025, 12, 31), True),  # only the out side
        (dt.date(2026, 1, 1), dt.date(2026, 1, 31), True),  # only the in side
        (dt.date(2025, 12, 31), dt.date(2026, 1, 1), False),  # between the two
        (dt.date(2026, 2, 1), dt.date(2026, 2, 28), False),
    ],
)
def test_view_lists_a_pair_when_either_side_is_in_the_range(
    ws: Workspace, start: dt.date, end: dt.date, listed: bool
) -> None:
    view = _year_end_ledger(ws).detected_transfers(DateRange(start, end))

    assert len(view) == (1 if listed else 0)


def test_view_is_newest_first(ws: Workspace) -> None:
    ws.add_file(
        CHECKING,
        "chk.csv",
        boa_checking_csv(
            [("01/03/2026", "BILLPAY", "-10.00"), ("02/03/2026", "BILLPAY", "-20.00")]
        ),
    )
    ws.add_file(
        "boa-card",
        "card.csv",
        boa_card_csv([("01/04/2026", "PAYMENT", "10.00"), ("02/04/2026", "PAYMENT", "20.00")]),
    )

    assert list(scan(ws).detected_transfers()["amount"]) == [20.0, 10.0]


def test_downloads_match_the_view(ws: Workspace) -> None:
    view = _year_end_ledger(ws).detected_transfers()

    csv = pd.read_csv(io.BytesIO(Ledger.to_csv(view)))
    xlsx = pd.read_excel(io.BytesIO(Ledger.to_xlsx(view)))

    for table in (csv, xlsx):
        assert list(table.columns) == list(view.columns)
        assert table["kind"].tolist() == ["Card payoff"]
        assert table["amount"].tolist() == [300.0]
        assert table["days apart"].tolist() == [3]
        assert table["in description"].tolist() == ["PAYMENT FROM CHK 1234"]


def test_empty_view(ws: Workspace) -> None:
    view = ws.ledger().detected_transfers()

    assert view.empty
    assert len(view.columns) == 9
