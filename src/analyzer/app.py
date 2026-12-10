"""Streamlit shell. Thin on purpose: it only calls `Ledger` and shows the results.

Start it with `./run.sh` from the repo root.
"""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from analyzer import ConfigError, DateRange, ImportReport, Ledger, load_config, preset_range
from analyzer import settings_page, subscriptions_page
from analyzer.categorize import UNCATEGORIZED
from analyzer.dates import CUSTOM, DEFAULT_PRESET, PRESETS

REPO = Path(__file__).resolve().parents[2]
CONFIG_PATH = Path(os.environ.get("ANALYZER_CONFIG", REPO / "config.yaml"))
DB_PATH = Path(os.environ.get("ANALYZER_DB", REPO / "data" / "ledger.db"))

st.set_page_config(page_title="Bank Statement Analyzer", layout="wide")
st.title("Bank Statement Analyzer")

try:
    config = load_config(CONFIG_PATH)
except ConfigError as exc:
    st.error(f"**Can't load config.** {exc}")
    st.info("Copy `config.example.yaml` to `config.yaml` and edit it, then reload this page.")
    st.stop()

ledger = Ledger(config, DB_PATH)

if st.button("Re-scan statements", type="primary"):
    st.session_state["report"] = ledger.rescan()

report: ImportReport | None = st.session_state.get("report")
if report is not None:
    st.subheader("Import summary")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Files imported", len(report.files_imported))
    c2.metric("Files skipped", len(report.files_skipped))
    c3.metric("Transactions added", report.transactions_added)
    c4.metric(
        "Duplicates dropped",
        report.duplicates_dropped,
        help="Already imported from an overlapping statement for the same account",
    )
    c5.metric(
        "Transfers detected",
        report.transfers_paired,
        help="New card payoffs and moves between own accounts; see Detected transfers",
    )
    for warning in report.warnings:
        st.warning(warning)
    if report.files_imported or report.files_skipped:
        with st.expander("File details"):
            for path in report.files_imported:
                st.write(f"Imported: `{path}`")
            for skipped in report.files_skipped:
                st.write(f"Skipped: `{skipped.path}` ({skipped.reason})")

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def date_range_picker() -> DateRange:
    """The range every view below shows: a preset, or two dates for Custom."""
    today = dt.date.today()
    p1, p2, p3, _ = st.columns([1, 1, 1, 3])
    preset = p1.selectbox("Date range", PRESETS, index=PRESETS.index(DEFAULT_PRESET))
    if preset != CUSTOM:
        chosen = preset_range(preset, today)
        st.caption(chosen.label())
        return chosen
    start = p2.date_input("From", dt.date(today.year, 1, 1), key="range-start")
    end = p3.date_input("To", today, key="range-end")
    assert isinstance(start, dt.date) and isinstance(end, dt.date)
    if start > end:
        st.error("The From date is after the To date.")
        st.stop()
    return preset_range(CUSTOM, today, start, end)


def show_table(view: pd.DataFrame, file_stem: str, editable: bool = False) -> None:
    """The view and its download buttons. With `editable`, the category column
    can be changed: each edit is saved through `Ledger.set_category`, then the
    page reruns."""
    money = view.select_dtypes("float").columns
    column_config: dict[str, Any] = {
        c: st.column_config.NumberColumn(format="%.2f") for c in money
    }
    if not editable:
        st.dataframe(view, hide_index=True, width="stretch", column_config=column_config)
    else:
        # A fresh editor key after each save, so Streamlit doesn't replay the old
        # edit onto whichever row now sits in that position.
        version = st.session_state.get("category_edits", 0)
        column_config["category"] = st.column_config.SelectboxColumn(
            options=[UNCATEGORIZED, *ledger.categories()], required=True
        )
        edited = st.data_editor(
            view,
            hide_index=True,
            width="stretch",
            disabled=[c for c in view.columns if c != "category"],
            column_config=column_config,
            key=f"{file_stem}-editor-{version}",
        )
        changed = edited["category"] != view["category"]
        if changed.any():
            new = edited.loc[changed, "category"]
            for txn_id, category in zip(new.index.tolist(), new.tolist(), strict=True):
                ledger.set_category(int(txn_id), str(category))
            st.session_state["category_edits"] = version + 1
            st.rerun()
    d1, d2, _ = st.columns([1, 1, 4])
    d1.download_button(
        "Download as CSV",
        Ledger.to_csv(view),
        f"{file_stem}.csv",
        "text/csv",
        key=f"{file_stem}-csv",
    )
    d2.download_button(
        "Download as Excel",
        Ledger.to_xlsx(view),
        f"{file_stem}.xlsx",
        XLSX_MIME,
        key=f"{file_stem}-xlsx",
    )


date_range = date_range_picker()
uncategorized = ledger.uncategorized_count(date_range)
(
    spend_tab,
    merchants_tab,
    income_tab,
    subscriptions_tab,
    transfers_tab,
    transactions_tab,
    queue_tab,
    settings_tab,
) = st.tabs(
    [
        "Spend by category",
        "Top merchants",
        "Income vs expense",
        "Subscriptions",
        "Detected transfers",
        "Transactions",
        f"Review queue ({uncategorized})",
        "Settings",
    ]
)
with spend_tab:
    st.caption(
        "Money out per month. Card credits count against their category;"
        " checking deposits, detected transfers, Transfer and Not income are left out."
    )
    show_table(ledger.spend_by_category(date_range), "spend-by-category")
with merchants_tab:
    show_table(ledger.top_merchants(date_range), "top-merchants")
with income_tab:
    st.caption(
        "Income is deposits into checking accounts, except Not income, Transfer and"
        " detected transfers;"
        " card credits are never income. Expense is the Spend by category total."
    )
    income_vs_expense = ledger.income_vs_expense(date_range)
    totals = income_vs_expense.iloc[-1]
    m1, m2, m3, _ = st.columns([1, 1, 1, 3])
    m1.metric("Income", f"{totals['income']:,.2f}")
    m2.metric("Expense", f"{totals['expense']:,.2f}")
    m3.metric("Net", f"{totals['net']:,.2f}")
    show_table(income_vs_expense, "income-vs-expense")
with subscriptions_tab:
    subscriptions_page.render(ledger, date_range, show_table)
with transfers_tab:
    st.caption(
        "Card payoffs from checking and moves between your own checking accounts,"
        " paired after each re-scan. Both sides are left out of income and expense."
        " A pair is listed when either side falls in the range."
    )
    transfer_flash = st.session_state.pop("transfers-flash", None)
    if transfer_flash is not None:
        st.success(transfer_flash)
    transfers = ledger.detected_transfers(date_range)
    show_table(transfers, "detected-transfers")
    if not transfers.empty:
        labels = {
            pair_id: f"{out_date} · {amount:,.2f} · {out_account} → {in_account}"
            for pair_id, out_date, amount, out_account, in_account in zip(
                transfers.index.tolist(),
                transfers["out date"],
                transfers["amount"],
                transfers["out account"],
                transfers["in account"],
                strict=True,
            )
        }
        u1, u2, _ = st.columns([3, 1, 2])
        chosen = u1.selectbox(
            "Not a transfer?", list(labels), format_func=labels.__getitem__, key="undo-pair"
        )
        if u2.button("Undo pair", key="undo-pair-button") and chosen is not None:
            ledger.undo_transfer(int(chosen))
            st.session_state["transfers-flash"] = (
                "Pair undone. Both sides count as income or expense again, and the"
                " pair won't be made again on later re-scans."
            )
            st.rerun()
with transactions_tab:
    show_table(ledger.transactions(date_range), "transactions", editable=True)
with queue_tab:
    st.metric("Uncategorized transactions", uncategorized)
    if uncategorized:
        show_table(ledger.review_queue(date_range), "review-queue", editable=True)
    else:
        st.success("Every transaction in this range has a category.")
with settings_tab:
    settings_page.render(ledger)
