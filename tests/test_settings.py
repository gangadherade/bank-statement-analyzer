"""The Settings page's operations: categories and rules can be listed, added,
renamed or edited, and deleted. Changes apply to future imports only; deleting
a category in use moves its transactions to Uncategorized and deletes its
rules."""

from __future__ import annotations

import pandas as pd
import pytest

from analyzer import CategoryUsage, Ledger
from conftest import Workspace, boa_card_csv


def _import(ws: Workspace, name: str, rows: list[tuple[str, str, str]]) -> Ledger:
    ws.add_file("boa-card", name, boa_card_csv(rows))
    ledger = ws.ledger()
    ledger.rescan()
    return ledger


def _category(ledger: Ledger, description: str) -> str:
    txns = ledger.transactions()
    (category,) = txns.loc[txns["description"] == description, "category"]
    return str(category)


def _rule_id(ledger: Ledger, pattern: str, source: str = "starter") -> int:
    rules = ledger.rules()
    (rule_id,) = rules.index[(rules["pattern"] == pattern) & (rules["source"] == source)]
    return int(rule_id)


def _rules_for(ledger: Ledger, category: str) -> list[str]:
    rules = ledger.rules()
    return sorted(rules.loc[rules["category"] == category, "pattern"].tolist())


# ---- categories -------------------------------------------------------------


def test_starter_categories_are_listed(ws: Workspace) -> None:
    categories = ws.ledger().categories()
    assert "Food" in categories
    assert "Food › Groceries" in categories
    assert categories.index("Food") < categories.index("Food › Groceries")


def test_a_group_and_a_subcategory_can_be_added(ws: Workspace) -> None:
    ledger = ws.ledger()

    assert ledger.add_category("  Pets ") == "Pets"
    assert ledger.add_category("Vet", group="Pets") == "Pets › Vet"
    assert ledger.add_category("Bakery", group="Food") == "Food › Bakery"

    categories = ledger.categories()
    assert {"Pets", "Pets › Vet", "Food › Bakery"} <= set(categories)
    assert categories.index("Pets") < categories.index("Pets › Vet")


def test_a_new_category_can_be_used_for_corrections(ws: Workspace) -> None:
    ledger = _import(ws, "jan.csv", [("01/05/2026", "CORNER BAKERY 0042", "-12.00")])
    ledger.add_category("Bakery", group="Food")

    (txn_id,) = ledger.transactions().index
    ledger.set_category(int(txn_id), "Food › Bakery")

    assert _category(ledger, "CORNER BAKERY 0042") == "Food › Bakery"


@pytest.mark.parametrize(
    ("name", "group", "error"),
    [
        ("", None, "empty"),
        ("   ", "Food", "empty"),
        ("Food", None, "already a group"),
        ("food", None, "already a group"),
        ("Groceries", "Food", "already a subcategory"),
        ("GROCERIES", "Food", "already a subcategory"),
        ("Pets › Vet", None, "can't contain"),
        ("A›B", "Food", "can't contain"),
        ("Uncategorized", None, "reserved"),
        ("Vet", "Pets", "Unknown category"),
        ("Organic", "Food › Groceries", "subcategory"),
    ],
)
def test_adding_a_bad_category_is_rejected(
    ws: Workspace, name: str, group: str | None, error: str
) -> None:
    ledger = ws.ledger()
    before = ledger.categories()

    with pytest.raises(ValueError, match=error):
        ledger.add_category(name, group=group)

    assert ledger.categories() == before


def test_a_subcategory_name_can_repeat_across_groups(ws: Workspace) -> None:
    ledger = ws.ledger()
    # "Auto" is already under Insurance.
    assert ledger.add_category("Auto", group="Transport") == "Transport › Auto"


def test_renaming_a_category_changes_how_its_transactions_and_rules_show(
    ws: Workspace,
) -> None:
    ledger = _import(ws, "jan.csv", [("01/05/2026", "WHOLEFDS SEA 10234", "-84.12")])
    assert _category(ledger, "WHOLEFDS SEA 10234") == "Food › Groceries"

    assert ledger.rename_category("Food", "Food & Drink") == "Food & Drink"
    assert ledger.rename_category("Food & Drink › Groceries", "Supermarket") == (
        "Food & Drink › Supermarket"
    )

    assert _category(ledger, "WHOLEFDS SEA 10234") == "Food & Drink › Supermarket"
    assert "WHOLE FOODS" in _rules_for(ledger, "Food & Drink › Supermarket")
    categories = ledger.categories()
    assert "Food" not in categories
    assert "Food & Drink › Coffee" in categories


def test_a_category_can_be_renamed_to_a_different_case_of_itself(ws: Workspace) -> None:
    ledger = ws.ledger()
    assert ledger.rename_category("Fees", "FEES") == "FEES"
    assert "FEES" in ledger.categories()


@pytest.mark.parametrize(
    ("path", "new_name", "error"),
    [
        ("Food", "Shopping", "already a group"),
        ("Food › Dining", "groceries", "already a subcategory"),
        ("Food", "", "empty"),
        ("Food", "A › B", "can't contain"),
        ("Fees", "uncategorized", "reserved"),
        ("Pets", "Animals", "Unknown category"),
        ("Groceries", "Supermarket", "Unknown category"),
    ],
)
def test_renaming_to_a_bad_name_or_an_unknown_category_is_rejected(
    ws: Workspace, path: str, new_name: str, error: str
) -> None:
    ledger = ws.ledger()
    before = ledger.categories()

    with pytest.raises(ValueError, match=error):
        ledger.rename_category(path, new_name)

    assert ledger.categories() == before


def test_deleting_an_unused_category(ws: Workspace) -> None:
    ledger = ws.ledger()
    ledger.add_category("Pets")

    assert ledger.category_usage("Pets") == CategoryUsage(0, 0, 0)
    assert ledger.delete_category("Pets") == CategoryUsage(0, 0, 0)

    assert "Pets" not in ledger.categories()


def test_deleting_a_subcategory_in_use_uncategorizes_its_transactions_and_deletes_its_rules(
    ws: Workspace,
) -> None:
    ledger = _import(
        ws,
        "jan.csv",
        [
            ("01/05/2026", "WHOLEFDS SEA 10234", "-84.12"),
            ("01/06/2026", "CORNER BAKERY 0042", "-12.00"),
            ("01/07/2026", "STARBUCKS #1234 SEATTLE", "-5.00"),
        ],
    )
    txns = ledger.transactions()
    (bakery_id,) = txns.index[txns["description"] == "CORNER BAKERY 0042"]
    ledger.set_category(int(bakery_id), "Food › Groceries")  # learns a rule
    starter_rules = len(_rules_for(ledger, "Food › Groceries")) - 1
    assert starter_rules > 0
    queue_before = ledger.uncategorized_count()

    usage = ledger.category_usage("Food › Groceries")
    assert usage == CategoryUsage(0, 2, starter_rules + 1)
    assert ledger.delete_category("Food › Groceries") == usage

    assert "Food › Groceries" not in ledger.categories()
    assert "Food" in ledger.categories()
    assert _category(ledger, "WHOLEFDS SEA 10234") == "Uncategorized"
    assert _category(ledger, "CORNER BAKERY 0042") == "Uncategorized"
    assert _category(ledger, "STARBUCKS #1234 SEATTLE") == "Food › Coffee"
    assert ledger.uncategorized_count() == queue_before + 2
    # Starter and learned rules for it are both gone; other rules stay.
    rules = ledger.rules()
    assert "Food › Groceries" not in set(rules["category"])
    assert "CORNER BAKERY" not in set(rules["pattern"])
    assert "STARBUCKS" in set(rules["pattern"])

    # Future imports no longer match the deleted rules.
    ws.add_file("boa-card", "feb.csv", boa_card_csv([("02/05/2026", "WHOLEFDS SEA 10009", "-9.00")]))
    ledger.rescan()
    assert _category(ledger, "WHOLEFDS SEA 10009") == "Uncategorized"


def test_deleting_a_group_deletes_its_subcategories_the_same_way(ws: Workspace) -> None:
    ledger = _import(
        ws,
        "jan.csv",
        [
            ("01/05/2026", "WHOLEFDS SEA 10234", "-84.12"),
            ("01/07/2026", "STARBUCKS #1234 SEATTLE", "-5.00"),
            ("01/08/2026", "CORNER BAKERY 0042", "-12.00"),
            ("01/09/2026", "SHELL OIL 10008", "-40.00"),
        ],
    )
    txns = ledger.transactions()
    (bakery_id,) = txns.index[txns["description"] == "CORNER BAKERY 0042"]
    ledger.set_category(int(bakery_id), "Food")  # the group itself
    food_rules = sum(
        len(_rules_for(ledger, c)) for c in ledger.categories() if c.split(" › ")[0] == "Food"
    )

    usage = ledger.delete_category("Food")

    assert usage == CategoryUsage(3, 3, food_rules)  # Groceries, Dining, Coffee
    assert not [c for c in ledger.categories() if c.startswith("Food")]
    for description in ("WHOLEFDS SEA 10234", "STARBUCKS #1234 SEATTLE", "CORNER BAKERY 0042"):
        assert _category(ledger, description) == "Uncategorized"
    assert _category(ledger, "SHELL OIL 10008") == "Transport › Fuel"
    assert not [c for c in ledger.rules()["category"] if c.startswith("Food")]
    # The name is free again.
    assert ledger.add_category("Food") == "Food"


def test_deleting_an_unknown_category_is_rejected(ws: Workspace) -> None:
    ledger = ws.ledger()
    with pytest.raises(ValueError, match="Unknown category"):
        ledger.delete_category("Pets")
    with pytest.raises(ValueError, match="Unknown category"):
        ledger.category_usage("Food › Pets")


# ---- rules ------------------------------------------------------------------


def test_rules_are_listed_with_category_and_source(ws: Workspace) -> None:
    ledger = _import(ws, "jan.csv", [("01/05/2026", "CORNER BAKERY 0042", "-12.00")])
    (txn_id,) = ledger.transactions().index
    ledger.set_category(int(txn_id), "Food › Dining")

    rules = ledger.rules()

    assert list(rules.columns) == ["pattern", "category", "source"]
    assert rules.index.name == "id"
    # Learned rules come first.
    assert rules.iloc[0].tolist() == ["CORNER BAKERY", "Food › Dining", "learned"]
    whole_foods = rules.loc[rules["pattern"] == "WHOLE FOODS"]
    assert whole_foods[["category", "source"]].values.tolist() == [
        ["Food › Groceries", "starter"]
    ]
    assert set(rules["source"]) == {"starter", "learned"}


def test_editing_a_rule_applies_to_future_imports_only(ws: Workspace) -> None:
    ledger = _import(ws, "jan.csv", [("01/05/2026", "WHOLEFDS SEA 10234", "-84.12")])
    rule_id = _rule_id(ledger, "WHOLEFDS")

    ledger.update_rule(rule_id, category="Shopping")

    rules = ledger.rules()
    assert list(rules.loc[rule_id]) == ["WHOLEFDS", "Shopping", "starter"]
    # Past transaction untouched; a new one uses the edited rule.
    assert _category(ledger, "WHOLEFDS SEA 10234") == "Food › Groceries"
    ws.add_file("boa-card", "feb.csv", boa_card_csv([("02/05/2026", "WHOLEFDS SEA 10009", "-9.00")]))
    ledger.rescan()
    assert _category(ledger, "WHOLEFDS SEA 10009") == "Shopping"


def test_editing_a_starter_rule_pattern_keeps_it_a_whole_word_starter_rule(
    ws: Workspace,
) -> None:
    ledger = ws.ledger()
    rule_id = _rule_id(ledger, "WHOLE FOODS")

    ledger.update_rule(rule_id, pattern="  corner   bakery ", category="Food › Dining")

    assert list(ledger.rules().loc[rule_id]) == ["CORNER BAKERY", "Food › Dining", "starter"]
    # Still matches whole words, not just the exact merchant.
    ws.add_file(
        "boa-card", "jan.csv", boa_card_csv([("01/05/2026", "THE CORNER BAKERY CAFE", "-7.00")])
    )
    ledger.rescan()
    assert _category(ledger, "THE CORNER BAKERY CAFE") == "Food › Dining"


def test_editing_a_learned_rule_pattern(ws: Workspace) -> None:
    ledger = _import(ws, "jan.csv", [("01/05/2026", "CORNER BAKERY 0042", "-12.00")])
    (txn_id,) = ledger.transactions().index
    ledger.set_category(int(txn_id), "Food › Dining")
    rule_id = _rule_id(ledger, "CORNER BAKERY", "learned")

    ledger.update_rule(rule_id, pattern="corner bakery cafe")

    assert list(ledger.rules().loc[rule_id]) == [
        "CORNER BAKERY CAFE",
        "Food › Dining",
        "learned",
    ]
    assert _category(ledger, "CORNER BAKERY 0042") == "Food › Dining"


def test_a_learned_rule_cannot_take_another_learned_rules_pattern(ws: Workspace) -> None:
    ledger = _import(
        ws,
        "jan.csv",
        [("01/05/2026", "CORNER BAKERY 0042", "-12.00"), ("01/06/2026", "MAPLE HARDWARE", "-3")],
    )
    for txn_id in ledger.transactions().index:
        ledger.set_category(int(txn_id), "Shopping › Home")
    rule_id = _rule_id(ledger, "MAPLE HARDWARE", "learned")
    before = ledger.rules()

    with pytest.raises(ValueError, match="already a learned rule for 'CORNER BAKERY'"):
        ledger.update_rule(rule_id, pattern="Corner Bakery", category="Food › Dining")

    pd.testing.assert_frame_equal(ledger.rules(), before)


def test_a_learned_rule_may_share_a_pattern_with_a_starter_rule(ws: Workspace) -> None:
    ledger = _import(ws, "jan.csv", [("01/05/2026", "CORNER BAKERY 0042", "-12.00")])
    (txn_id,) = ledger.transactions().index
    ledger.set_category(int(txn_id), "Food › Dining")

    ledger.update_rule(_rule_id(ledger, "CORNER BAKERY", "learned"), pattern="whole foods")

    assert len(ledger.rules().query("pattern == 'WHOLE FOODS'")) == 2


@pytest.mark.parametrize(
    ("pattern", "category", "error"),
    [
        ("  ", None, "empty"),
        ("STARBUCKS", None, "already a starter rule for 'STARBUCKS'"),
        (None, "Food › Bakery", "Unknown category"),
        (None, "Uncategorized", "Unknown category"),
    ],
)
def test_bad_rule_edits_are_rejected(
    ws: Workspace, pattern: str | None, category: str | None, error: str
) -> None:
    ledger = ws.ledger()
    rule_id = _rule_id(ledger, "WHOLE FOODS")
    before = ledger.rules()

    with pytest.raises(ValueError, match=error):
        ledger.update_rule(rule_id, pattern=pattern, category=category)

    pd.testing.assert_frame_equal(ledger.rules(), before)


def test_unknown_rule_ids_are_rejected(ws: Workspace) -> None:
    ledger = ws.ledger()
    with pytest.raises(ValueError, match="No rule"):
        ledger.update_rule(999_999, pattern="X")
    with pytest.raises(ValueError, match="No rule"):
        ledger.delete_rule(999_999)


def test_deleting_a_rule_applies_to_future_imports_only(ws: Workspace) -> None:
    ledger = _import(ws, "jan.csv", [("01/05/2026", "WHOLEFDS SEA 10234", "-84.12")])
    rule_id = _rule_id(ledger, "WHOLEFDS")
    count = len(ledger.rules())

    ledger.delete_rule(rule_id)

    assert len(ledger.rules()) == count - 1
    assert rule_id not in ledger.rules().index
    assert _category(ledger, "WHOLEFDS SEA 10234") == "Food › Groceries"
    ws.add_file("boa-card", "feb.csv", boa_card_csv([("02/05/2026", "WHOLEFDS SEA 10009", "-9.00")]))
    ledger.rescan()
    assert _category(ledger, "WHOLEFDS SEA 10009") == "Uncategorized"


def test_deleting_a_learned_rule_lets_starter_rules_apply_again(ws: Workspace) -> None:
    ledger = _import(ws, "jan.csv", [("01/05/2026", "SHELL OIL 10008", "-40.00")])
    (txn_id,) = ledger.transactions().index
    ledger.set_category(int(txn_id), "Food › Dining")

    ledger.delete_rule(_rule_id(ledger, "SHELL OIL", "learned"))

    assert _category(ledger, "SHELL OIL 10008") == "Food › Dining"  # not rewritten
    ws.add_file("boa-card", "feb.csv", boa_card_csv([("02/05/2026", "SHELL OIL 57445", "-30.00")]))
    ledger.rescan()
    assert _category(ledger, "SHELL OIL 57445") == "Transport › Fuel"
