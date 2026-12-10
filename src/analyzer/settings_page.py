"""The Settings tab: manage categories and rules. Streamlit only; every change
goes through `Ledger`, which holds the rules about what is allowed."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pandas as pd
import streamlit as st

from .categorize import SEPARATOR
from .ledger import CategoryUsage, Ledger

NEW_GROUP = "(new group)"
# Bumped after every change. `app.py` puts it in its editors' keys as well, so
# no table replays an edit made against the old categories or rules.
VERSION_KEY = "category_edits"


def render(ledger: Ledger) -> None:
    flash = st.session_state.pop("settings-flash", None)
    if flash is not None:
        kind, text = flash
        (st.success if kind == "success" else st.error)(text)
    st.caption(
        "Changes here apply to future imports only. Past transactions keep their"
        " category, except that deleting a category moves its transactions to"
        " Uncategorized."
    )
    st.subheader("Categories")
    _categories(ledger)
    st.subheader("Rules")
    _rules(ledger)


def _apply(action: Callable[[], str]) -> None:
    """Run a change, remember its outcome for the next run, and rerun so every
    table and option list is rebuilt from the database."""
    try:
        st.session_state["settings-flash"] = ("success", action())
    except ValueError as exc:
        st.session_state["settings-flash"] = ("error", str(exc))
    st.session_state[VERSION_KEY] = st.session_state.get(VERSION_KEY, 0) + 1
    st.rerun()


def _categories(ledger: Ledger) -> None:
    version = st.session_state.get(VERSION_KEY, 0)
    categories = ledger.categories()
    groups = [c for c in categories if SEPARATOR not in c]
    st.dataframe(pd.DataFrame({"category": categories}), hide_index=True, height=250)

    add, rename, delete = st.columns(3)
    with add.form("add-category", clear_on_submit=True):
        st.markdown("**Add**")
        group = st.selectbox("Under", [NEW_GROUP, *groups], key=f"add-group-{version}")
        name = st.text_input("Name")
        if st.form_submit_button("Add category"):
            parent = None if group == NEW_GROUP else group
            _apply(lambda: f"Added {ledger.add_category(name, group=parent)}.")

    with rename.form("rename-category", clear_on_submit=True):
        st.markdown("**Rename**")
        path = st.selectbox("Category", categories, key=f"rename-path-{version}")
        new_name = st.text_input("New name")
        if st.form_submit_button("Rename category") and path is not None:
            _apply(lambda: f"Renamed {path} to {ledger.rename_category(path, new_name)}.")

    with delete:
        st.markdown("**Delete**")
        target = st.selectbox("Category", categories, key=f"delete-path-{version}")
        if target is not None:
            usage = ledger.category_usage(target)
            st.warning(_delete_warning(target, usage))
            sure = st.checkbox(f"Yes, delete {target}", key=f"delete-sure-{version}")
            if st.button("Delete category", disabled=not sure):
                _apply(lambda: _deleted(target, ledger.delete_category(target)))


def _delete_warning(path: str, usage: CategoryUsage) -> str:
    parts = []
    if usage.subcategories:
        parts.append(f"its {_n(usage.subcategories, 'subcategory', 'subcategories')}")
    parts.append(
        f"{_n(usage.transactions, 'transaction')} move to Uncategorized"
        f" and {_n(usage.rules, 'rule')} are deleted"
    )
    if usage.subcategories:
        return f"Deleting {path} also deletes {parts[0]}; {parts[1]}."
    return f"Deleting {path}: {parts[0]}."


def _deleted(path: str, usage: CategoryUsage) -> str:
    return (
        f"Deleted {path}"
        + (
            f" and {_n(usage.subcategories, 'subcategory', 'subcategories')}"
            if usage.subcategories
            else ""
        )
        + f". {_n(usage.transactions, 'transaction')} moved to Uncategorized;"
        f" {_n(usage.rules, 'rule')} deleted."
    )


def _n(count: int, singular: str, plural: str | None = None) -> str:
    return f"{count:,} {singular if count == 1 else plural or singular + 's'}"


def _rules(ledger: Ledger) -> None:
    st.caption(
        "Starter rules match their words anywhere in the merchant name; learned"
        " rules (from your corrections) match the exact merchant and win. Editing"
        " a rule keeps its kind. Tick **delete** to remove a rule."
    )
    version = st.session_state.get(VERSION_KEY, 0)
    view = ledger.rules()
    view["delete"] = False
    column_config: dict[str, Any] = {
        "pattern": st.column_config.TextColumn(required=True),
        "category": st.column_config.SelectboxColumn(
            options=ledger.categories(), required=True
        ),
        "delete": st.column_config.CheckboxColumn(),
    }
    edited = st.data_editor(
        view,
        hide_index=True,
        width="stretch",
        disabled=["source"],
        column_config=column_config,
        key=f"rules-editor-{version}",
    )
    deleted = edited.index[edited["delete"].astype(bool)].tolist()
    changed = edited.index[
        (edited["pattern"] != view["pattern"]) | (edited["category"] != view["category"])
    ].tolist()
    if not deleted and not changed:
        return

    def save() -> str:
        for rule_id in deleted:
            ledger.delete_rule(int(rule_id))
        for rule_id in changed:
            if rule_id in deleted:
                continue
            before, after = view.loc[rule_id], edited.loc[rule_id]
            pattern, category = after["pattern"], after["category"]
            ledger.update_rule(
                int(rule_id),
                pattern=None if pattern == before["pattern"] else str(pattern or ""),
                category=None if category == before["category"] else str(category),
            )
        edits = len(set(changed) - set(deleted))
        return f"Rules saved: {edits} edited, {len(deleted)} deleted."

    _apply(save)
