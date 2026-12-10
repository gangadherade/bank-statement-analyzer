"""Recurring subscription detection: pure functions over one merchant's
charges. No SQLite or Streamlit here; `Ledger.subscriptions` feeds it.

A **charge** is a spend transaction (see `ledger._SPEND_SQL`) with money going
out, so Transfer, "Not income" and card credits are never charges.

Within one cleaned-up merchant, a **series** is a run of charges where
- every amount is within ±10% of the series' latest charge, boundary
  included: `|amount - latest| <= 10% of latest` (exact, in cents);
- each charge follows the one before it by a gap inside its cadence's
  window, both ends inclusive (see `CADENCES`):
  weekly 5-9 days (7 ± 2), monthly 25-35 days (28-31 days, give or take
  3-4 for weekends and posting delays), annual 355-375 days (365 ± 10);
- it has at least 3 charges, or 2 for annual.

Charges in between that don't fit (an unrelated one-off purchase at the same
merchant, a charge of a different size) are skipped, so a series is found
among them. A merchant gives at most one subscription: of all its series, the
one whose latest charge is most recent, then the one with the most charges,
then the shorter cadence. "Most recent" first means that after a price change
the new price takes over once it has a series of its own; "most charges" next
means a monthly subscription isn't also read as annual (every 12th charge) and
a weekly one isn't read as monthly.
"""

from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import dataclass

WEEKLY = "weekly"
MONTHLY = "monthly"
ANNUAL = "annual"


@dataclass(frozen=True)
class Cadence:
    name: str
    min_gap: int  # days between consecutive charges, inclusive
    max_gap: int
    min_charges: int
    per_year: int  # for the annualized cost


CADENCES = (
    Cadence(WEEKLY, 5, 9, 3, 52),
    Cadence(MONTHLY, 25, 35, 3, 12),
    Cadence(ANNUAL, 355, 375, 2, 1),
)
# Amounts within this percentage of the series' latest charge, inclusive.
AMOUNT_TOLERANCE_PERCENT = 10


@dataclass(frozen=True)
class Charge:
    date: dt.date
    cents: int  # money out, positive


@dataclass(frozen=True)
class Subscription:
    merchant: str
    cadence: Cadence
    charges: tuple[Charge, ...]  # the series, oldest first

    @property
    def latest(self) -> Charge:
        return self.charges[-1]

    @property
    def next_date(self) -> dt.date:
        return next_date(self.latest.date, self.cadence.name)

    @property
    def annual_cents(self) -> int:
        return self.latest.cents * self.cadence.per_year


def next_date(latest: dt.date, cadence: str) -> dt.date:
    """`latest` plus one period: 7 days, one calendar month or one year. A day
    the next month or year doesn't have becomes its last day, so Jan 31 gives
    Feb 28 (or 29) and Feb 29 gives Feb 28 the next year."""
    if cadence == WEEKLY:
        return latest + dt.timedelta(days=7)
    if cadence == MONTHLY:
        year, month = divmod(latest.year * 12 + latest.month, 12)
        month += 1
    elif cadence == ANNUAL:
        year, month = latest.year + 1, latest.month
    else:
        raise ValueError(f"Unknown cadence {cadence!r}")
    return dt.date(year, month, min(latest.day, calendar.monthrange(year, month)[1]))


def within_tolerance(cents: int, latest_cents: int) -> bool:
    """Whether `cents` is within ±10% of `latest_cents`, boundary included."""
    return 100 * abs(cents - latest_cents) <= AMOUNT_TOLERANCE_PERCENT * latest_cents


def detect(merchant: str, charges: list[Charge]) -> Subscription | None:
    """The merchant's subscription, if its charges hold a series (see the
    module docstring), else `None`."""
    ordered = sorted(charges, key=lambda c: (c.date, c.cents))
    best: Subscription | None = None
    best_key: tuple[dt.date, int, int] | None = None
    for rank, cadence in enumerate(CADENCES):
        for end, latest in enumerate(ordered):
            series = _longest_series(ordered[: end + 1], cadence)
            if len(series) < cadence.min_charges:
                continue
            key = (latest.date, len(series), -rank)
            if best_key is None or key > best_key:
                best, best_key = Subscription(merchant, cadence, series), key
    return best


def _longest_series(charges: list[Charge], cadence: Cadence) -> tuple[Charge, ...]:
    """The longest series of `cadence` ending at the last of `charges` (which
    are in date order), using only charges within tolerance of that last one."""
    latest = charges[-1]
    pool = [c for c in charges[:-1] if within_tolerance(c.cents, latest.cents)] + [latest]
    # length[i] and previous[i]: the longest series ending at pool[i].
    length = [1] * len(pool)
    previous: list[int | None] = [None] * len(pool)
    for i, charge in enumerate(pool):
        for j in range(i - 1, -1, -1):
            gap = (charge.date - pool[j].date).days
            if gap > cadence.max_gap:
                break
            if gap >= cadence.min_gap and length[j] + 1 > length[i]:
                length[i], previous[i] = length[j] + 1, j
    series = []
    at: int | None = len(pool) - 1
    while at is not None:
        series.append(pool[at])
        at = previous[at]
    return tuple(reversed(series))
