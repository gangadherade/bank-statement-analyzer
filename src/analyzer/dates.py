"""Date ranges for the views: the presets, worked out from a supplied `today`
so they can be tested. No Streamlit here."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

THIS_MONTH = "This month"
LAST_MONTH = "Last month"
YTD = "YTD"
LAST_12_MONTHS = "Last 12 months"
ALL_TIME = "All time"
CUSTOM = "Custom"

PRESETS = (THIS_MONTH, LAST_MONTH, YTD, LAST_12_MONTHS, ALL_TIME, CUSTOM)
DEFAULT_PRESET = YTD


@dataclass(frozen=True)
class DateRange:
    """Both ends inclusive. `None` leaves that end open, so
    `DateRange(None, None)` is all time."""

    start: dt.date | None = None
    end: dt.date | None = None

    def __post_init__(self) -> None:
        if self.start is not None and self.end is not None and self.start > self.end:
            raise ValueError(f"Start date {self.start} is after end date {self.end}")

    def label(self) -> str:
        if self.start is None and self.end is None:
            return "All dates"
        if self.start is None:
            return f"Up to {self.end}"
        if self.end is None:
            return f"From {self.start}"
        return f"{self.start} to {self.end}"


def preset_range(
    preset: str,
    today: dt.date,
    custom_start: dt.date | None = None,
    custom_end: dt.date | None = None,
) -> DateRange:
    """The range a preset covers on `today`. Every preset ends today, except
    Last month (which ends on that month's last day) and All time and Custom.

    - This month: the 1st of this month to today.
    - Last month: the whole previous calendar month.
    - YTD: January 1st of this year to today.
    - Last 12 months: the current month plus the 11 before it, so the 1st of
      the month 11 months back to today. On 2026-01-15 that is 2025-02-01 to
      2026-01-15. Whole calendar months keep the monthly views to exactly 12
      columns, with only the current month partial.
    - All time: no limits, so every transaction is in it.
    - Custom: `custom_start` to `custom_end`; either may be left open.
    """
    first_of_month = today.replace(day=1)
    if preset == THIS_MONTH:
        return DateRange(first_of_month, today)
    if preset == LAST_MONTH:
        last_month_end = first_of_month - dt.timedelta(days=1)
        return DateRange(last_month_end.replace(day=1), last_month_end)
    if preset == YTD:
        return DateRange(dt.date(today.year, 1, 1), today)
    if preset == LAST_12_MONTHS:
        return DateRange(_add_months(first_of_month, -11), today)
    if preset == ALL_TIME:
        return DateRange()
    if preset == CUSTOM:
        return DateRange(custom_start, custom_end)
    raise ValueError(f"Unknown date range preset {preset!r}; expected one of {PRESETS}")


def _add_months(first_of_month: dt.date, months: int) -> dt.date:
    index = first_of_month.year * 12 + first_of_month.month - 1 + months
    return dt.date(index // 12, index % 12 + 1, 1)


def months_between(start: dt.date, end: dt.date) -> list[str]:
    """Every month from `start`'s to `end`'s, inclusive, as `YYYY-MM`."""
    months = []
    month = start.replace(day=1)
    while month <= end:
        months.append(f"{month:%Y-%m}")
        month = _add_months(month, 1)
    return months
