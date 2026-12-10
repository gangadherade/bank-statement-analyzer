"""Transfer detection: which transactions pair up as a card payoff or a move
between the owner's own checking accounts. No database here: `Ledger` feeds
in the unpaired transactions and stores the pairs this module returns.

Two kinds of pair, and nothing else:
- **Card payoff:** money out of a checking account and a credit on a credit
  card account, equal amounts, at most `MAX_DAYS` apart, with payment wording
  (see `PAYOFF_WORDING`) on at least one side.
- **Own-account move:** money out of one checking account and into another,
  equal amounts, at most `MAX_DAYS` apart. No wording needed.

Card to card is never paired, and checking to card only as a payoff, so a
merchant refund on a card can't pair with an unrelated payment of the same
amount. A card outflow is never one side of a pair."""

from __future__ import annotations

import datetime as dt
import re
from collections import defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass

CHECKING = "checking"
CREDIT_CARD = "credit_card"

PAYOFF = "payoff"
OWN_ACCOUNT = "own_account"
KIND_LABELS = {PAYOFF: "Card payoff", OWN_ACCOUNT: "Own-account move"}

MAX_DAYS = 5  # inclusive: 5 days apart pairs, 6 doesn't


@dataclass(frozen=True)
class PayoffWording:
    """Description patterns that mark a card payoff, matched case-insensitively
    against the description with its whitespace collapsed. Add another bank's
    wording (Citi, ticket 13) to these tuples.

    BoA's `Online Scheduled Payment to ACCT# ####` is deliberately in neither
    tuple: the owner pays both cards and a loan that way. A payment to a card
    pairs through the card's own `PAYMENT FROM CHK` credit; a loan payment has
    no matching card credit, so it stays expense (owner decision, 2026-12-10)."""

    checking: tuple[re.Pattern[str], ...]  # the money-out side
    card: tuple[re.Pattern[str], ...]  # the credit on the card


def _patterns(*regexes: str) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(r, re.IGNORECASE) for r in regexes)


PAYOFF_WORDING = PayoffWording(
    checking=_patterns(
        # BoA: "Online Banking / Online Scheduled / Mobile Banking payment to CRD 1234 ..."
        r"\bpayment to CRD\b",
        r"^BANK OF AMERICA CREDIT CARD Bill Payment\b",
    ),
    card=_patterns(
        # BoA: "PAYMENT FROM CHK 1234 ...", "ONLINE PAYMENT FROM CHK ...",
        # "ONLINE SCHEDULED PAYMENT FROM CHK ..." (exports sometimes cut it off
        # after PAYMENT), plain "PAYMENT" and "PAYMENT - THANK YOU".
        r"^(ONLINE (SCHEDULED )?)?PAYMENT( FROM CHK\b.*| - THANK YOU)?$",
    ),
)


def _matches(patterns: tuple[re.Pattern[str], ...], description: str) -> bool:
    text = " ".join(description.split())
    return any(p.search(text) for p in patterns)


def is_checking_payoff(description: str) -> bool:
    return _matches(PAYOFF_WORDING.checking, description)


def is_card_payoff(description: str) -> bool:
    return _matches(PAYOFF_WORDING.card, description)


@dataclass(frozen=True)
class Candidate:
    """A transaction that could be one side of a pair. `account_type` is the
    account's type in config.yaml; amounts are signed, money out negative."""

    id: int
    account: str
    account_type: str
    date: dt.date
    amount_cents: int
    description: str


@dataclass(frozen=True)
class Pair:
    out_id: int  # the money-out side
    in_id: int  # the money-in side
    kind: str  # PAYOFF or OWN_ACCOUNT


def _kind(out: Candidate, into: Candidate) -> str | None:
    if out.account == into.account or out.account_type != CHECKING:
        return None
    if into.account_type == CHECKING:
        return OWN_ACCOUNT
    if into.account_type == CREDIT_CARD and (
        is_checking_payoff(out.description) or is_card_payoff(into.description)
    ):
        return PAYOFF
    return None


def find_pairs(
    candidates: Iterable[Candidate], excluded: Collection[tuple[int, int]] = ()
) -> list[Pair]:
    """Pair up `candidates`, each at most once. `excluded` holds (out id, in
    id) combinations that are never a pair (ones the owner undid); each side
    can still pair with another partner.

    Every money-out and money-in transaction of equal size, in different
    accounts, at most `MAX_DAYS` apart and of a pairable kind (see the module
    docstring) is a possible pair. They are taken greedily in order of
    (days apart, out id, in id): the closest dates win, and among equally
    close ones the lowest ids, so the result never depends on input order. A
    pair is kept unless one of its transactions is already in a kept pair."""
    by_size: dict[int, tuple[list[Candidate], list[Candidate]]] = defaultdict(
        lambda: ([], [])
    )
    for c in candidates:
        if c.amount_cents < 0:
            by_size[-c.amount_cents][0].append(c)
        elif c.amount_cents > 0:
            by_size[c.amount_cents][1].append(c)

    possible: list[tuple[int, int, int, str]] = []
    for outs, ins in by_size.values():
        for out in outs:
            for into in ins:
                gap = abs((into.date - out.date).days)
                if (
                    gap <= MAX_DAYS
                    and (out.id, into.id) not in excluded
                    and (kind := _kind(out, into)) is not None
                ):
                    possible.append((gap, out.id, into.id, kind))

    used: set[int] = set()
    pairs = []
    for _, out_id, in_id, kind in sorted(possible):
        if out_id not in used and in_id not in used:
            used.update((out_id, in_id))
            pairs.append(Pair(out_id, in_id, kind))
    return pairs
