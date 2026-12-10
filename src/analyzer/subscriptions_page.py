"""The Subscriptions tab: recurring charges, with dismiss and restore. Streamlit
only; detection and dismissals live in `Ledger`."""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd
import streamlit as st

from .dates import DateRange
from .ledger import Ledger

FLASH_KEY = "subscriptions-flash"


def render(
    ledger: Ledger,
    date_range: DateRange,
    show_table: Callable[[pd.DataFrame, str], None],
) -> None:
    """`show_table` is `app.show_table`: the table plus its downloads."""
    flash = st.session_state.pop(FLASH_KEY, None)
    if flash is not None:
        st.success(flash)
    st.caption(
        "Repeating charges at one merchant: amounts within 10% of the latest,"
        " every week, month or year, at least 3 times (2 for yearly). Found over"
        " all history; shown if a charge falls in the selected range."
    )
    view = ledger.subscriptions(date_range)
    if view.empty:
        st.info("No subscriptions with a charge in this range.")
    else:
        st.metric("Annualized cost", f"{view['annualized cost'].sum():,.2f}")
        show_table(view, "subscriptions")
        d1, d2, _ = st.columns([2, 1, 3])
        merchant = d1.selectbox(
            "Not a subscription?", view["merchant"].tolist(), key="dismiss-merchant"
        )
        if d2.button("Dismiss", key="dismiss") and merchant is not None:
            ledger.dismiss_subscription(str(merchant))
            _done(f"Dismissed {merchant}. It stays hidden after re-scans.")

    dismissed = ledger.dismissed_subscriptions()
    if dismissed:
        with st.expander(f"Dismissed ({len(dismissed)})"):
            r1, r2, _ = st.columns([2, 1, 3])
            merchant = r1.selectbox("Merchant", dismissed, key="restore-merchant")
            if r2.button("Restore", key="restore") and merchant is not None:
                ledger.restore_subscription(merchant)
                _done(f"Restored {merchant}.")


def _done(message: str) -> None:
    st.session_state[FLASH_KEY] = message
    st.rerun()
