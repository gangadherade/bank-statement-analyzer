"""Merchant clean-up, the starter category list and rules, and rule matching.
No database here: `Ledger` stores what this module produces."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

STARTER_PATH = Path(__file__).with_name("starter_rules.yaml")
SEPARATOR = " › "  # between a category's group and its name
UNCATEGORIZED = "Uncategorized"

# Card processors that put their own tag in front of the merchant's name.
_PROCESSOR_PREFIX = re.compile(r"^(?:TST|SQ|WWP|PP|PY|SP|DD|BT|IC|CKO|PAYPAL)\s?\*\s*")
# Everything from here on is detail, not the merchant: reference numbers,
# store numbers, Zelle memos and confirmation codes, ACH fields.
_CUT_AT = re.compile(r"\s+DES:|\*|#|\s+FOR\s+\"|;|\s+CONF(?:IRMATION)?\b|\s+-\s+")
_US_STATES = frozenset(
    "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE"
    " NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split()
)


def clean_merchant(description: str) -> str:
    """The merchant's name from a bank description, in upper case, for example
    `STARBUCKS #1234 SEATTLE WA` -> `STARBUCKS`."""
    text = " ".join(description.upper().split())
    text = _PROCESSOR_PREFIX.sub("", text)
    text = _CUT_AT.split(text, maxsplit=1)[0]
    words = text.split()
    if len(words) > 1 and words[0].isdigit():  # a leading store number: "1001 GREAT CLIPS"
        words = words[1:]
    # Store numbers, dates and phone numbers: drop from the first word with a
    # digit, but never the first word itself ("7-ELEVEN", "3M").
    for i, word in enumerate(words[1:], start=1):
        if any(ch.isdigit() for ch in word):
            words = words[:i]
            break
    if len(words) > 1 and words[-1] in _US_STATES:
        words = words[:-1]
    cleaned = canonical(" ".join(words).strip(" -,."))
    return cleaned or " ".join(description.upper().split())


# Bump when `clean_merchant` changes, so `Ledger` re-cleans stored merchant names.
CLEANUP_VERSION = 2


def canonical(name: str) -> str:
    """One spelling for a merchant written several ways: web addresses become
    plain names (`NETFLIX.COM`, `WWW.MYUHC.COM`, `WWW COSTCO COM`) and a word
    repeated straight after itself is dropped (`NETFLIX NETFLIX`). Applied to
    cleaned-up names and to rule patterns alike, so rules saved before this
    clean-up still match."""
    words: list[str] = []
    for word in name.split():
        if word.startswith("WWW.") and len(word) > 4:
            word = word[4:]
        if word.endswith(".COM") and len(word) > 4:
            word = word[:-4]
        if word in ("WWW", "COM") or (words and words[-1] == word):
            continue
        words.append(word)
    return " ".join(words) or name


@dataclass(frozen=True)
class Starter:
    categories: list[tuple[str, str | None]]  # (group, name); name None for the group itself
    rules: list[tuple[str, str]]  # (pattern, category path such as "Food › Groceries")
    # Groups whose transactions are never income or spend ("Not income").
    not_income_groups: list[str] = field(default_factory=list)
    # Groups for money moved between the owner's own accounts ("Transfer"):
    # never income or spend either.
    transfer_groups: list[str] = field(default_factory=list)


def load_starter(path: Path) -> Starter:
    """Read the starter categories, rules, and "Not income" and "Transfer"
    groups. Every rule must name a listed category, and every "Not income" or
    "Transfer" entry a listed group. Raises `ValueError` describing the problem."""
    raw: Any = yaml.safe_load(path.read_text())
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: expected 'categories' and 'rules'")
    categories: list[tuple[str, str | None]] = []
    for group, names in (raw.get("categories") or {}).items():
        categories.append((str(group), None))
        categories.extend((str(group), str(name)) for name in names or [])
    paths = {category_path(g, n) for g, n in categories}
    rules: list[tuple[str, str]] = []
    for path_text, patterns in (raw.get("rules") or {}).items():
        if path_text not in paths:
            raise ValueError(f"{path}: rule category {path_text!r} is not in 'categories'")
        rules.extend((str(p).upper().strip(), str(path_text)) for p in patterns)
    groups = {g for g, n in categories if n is None}
    marked: dict[str, list[str]] = {}
    for key in ("not_income", "transfer"):
        marked[key] = [str(g) for g in raw.get(key) or []]
        for group in marked[key]:
            if group not in groups:
                raise ValueError(f"{path}: {key} group {group!r} is not a group in 'categories'")
    return Starter(categories, rules, marked["not_income"], marked["transfer"])


def category_path(group: str, name: str | None) -> str:
    return group if name is None else f"{group}{SEPARATOR}{name}"


@dataclass(frozen=True)
class Rule:
    pattern: str
    category_id: int
    # A learned rule matches only a merchant equal to its pattern; a starter
    # rule matches its pattern as whole words anywhere in the merchant.
    learned: bool = False


def match(merchant: str, rules: list[Rule]) -> int | None:
    """The category for a cleaned-up merchant name, or None for Uncategorized.
    A learned rule for exactly this merchant wins; otherwise the most specific
    (longest) starter rule that matches. Rules must be given in priority order
    for ties."""
    for rule in rules:
        if rule.learned and canonical(rule.pattern) == merchant:
            return rule.category_id
    best: Rule | None = None
    for rule in rules:
        if (
            not rule.learned
            and _matches(rule.pattern, merchant)
            and (best is None or len(rule.pattern) > len(best.pattern))
        ):
            best = rule
    return best.category_id if best else None


def _matches(pattern: str, merchant: str) -> bool:
    pattern = canonical(pattern)
    return re.search(rf"(?<![A-Z0-9]){re.escape(pattern)}(?![A-Z0-9])", merchant) is not None
