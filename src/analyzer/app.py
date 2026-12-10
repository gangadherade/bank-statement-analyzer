"""Streamlit shell. Thin on purpose: it only calls `Ledger` and shows the results.

Start it with `./run.sh` from the repo root.
"""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import streamlit as st

from analyzer import ConfigError, ImportReport, Ledger, load_config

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
    st.dataframe(
        view,
        hide_index=True,
        width="stretch",
        column_config={"amount": st.column_config.NumberColumn(format="%.2f")},
    )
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
