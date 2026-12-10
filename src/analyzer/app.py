"""Streamlit shell. Thin on purpose: it only calls `Ledger` and shows the results.

Start it with `./run.sh` from the repo root.
"""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import streamlit as st

from analyzer import ConfigError, ImportReport, Ledger, load_config
from analyzer.categorize import UNCATEGORIZED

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
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Files imported", len(report.files_imported))
    c2.metric("Files skipped", len(report.files_skipped))
    c3.metric("Transactions added", report.transactions_added)
    c4.metric(
        "Duplicates dropped",
        report.duplicates_dropped,
        help="Already imported from an overlapping statement for the same account",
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


def show_table(view: pd.DataFrame, file_stem: str) -> None:
    """The view with an editable category column, and download buttons. A
    category edit is saved through `Ledger.set_category`, then the page reruns."""
    # A fresh editor key after each save, so Streamlit doesn't replay the old
    # edit onto whichever row now sits in that position.
    version = st.session_state.get("category_edits", 0)
    edited = st.data_editor(
        view,
        hide_index=True,
        width="stretch",
        disabled=[c for c in view.columns if c != "category"],
        column_config={
            "amount": st.column_config.NumberColumn(format="%.2f"),
            "category": st.column_config.SelectboxColumn(
                options=[UNCATEGORIZED, *ledger.categories()], required=True
            ),
        },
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


uncategorized = ledger.uncategorized_count()
transactions_tab, queue_tab = st.tabs(
    ["Transactions", f"Review queue ({uncategorized})"]
)
with transactions_tab:
    show_table(ledger.transactions(), "transactions")
with queue_tab:
    st.metric("Uncategorized transactions", uncategorized)
    if uncategorized:
        show_table(ledger.review_queue(), "review-queue")
    else:
        st.success("Every transaction has a category.")
