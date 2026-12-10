"""Date range presets, worked out from a fixed today."""

from __future__ import annotations

import datetime as dt

import pytest

from analyzer import DateRange, preset_range
from analyzer.dates import DEFAULT_PRESET, PRESETS, months_between

D = dt.date


def test_presets_are_listed_in_order_with_ytd_the_default() -> None:
    assert PRESETS == ("This month", "Last month", "YTD", "Last 12 months", "All time", "Custom")
    assert DEFAULT_PRESET == "YTD"


@pytest.mark.parametrize(
    ("preset", "today", "start", "end"),
    [
        ("This month", D(2026, 6, 18), D(2026, 6, 1), D(2026, 6, 18)),
        ("This month", D(2026, 1, 1), D(2026, 1, 1), D(2026, 1, 1)),
        ("Last month", D(2026, 6, 18), D(2026, 5, 1), D(2026, 5, 31)),
        ("Last month", D(2026, 3, 31), D(2026, 2, 1), D(2026, 2, 28)),
        ("Last month", D(2024, 3, 5), D(2024, 2, 1), D(2024, 2, 29)),
        ("YTD", D(2026, 6, 18), D(2026, 1, 1), D(2026, 6, 18)),
        ("Last 12 months", D(2026, 6, 18), D(2025, 7, 1), D(2026, 6, 18)),
        ("Last 12 months", D(2026, 12, 31), D(2026, 1, 1), D(2026, 12, 31)),
        # Year boundaries.
        ("This month", D(2026, 1, 15), D(2026, 1, 1), D(2026, 1, 15)),
        ("Last month", D(2026, 1, 15), D(2025, 12, 1), D(2025, 12, 31)),
        ("YTD", D(2026, 1, 15), D(2026, 1, 1), D(2026, 1, 15)),
        ("Last 12 months", D(2026, 1, 15), D(2025, 2, 1), D(2026, 1, 15)),
    ],
)
def test_preset_ranges(preset: str, today: dt.date, start: dt.date, end: dt.date) -> None:
    assert preset_range(preset, today) == DateRange(start, end)


def test_last_12_months_spans_exactly_twelve_calendar_months() -> None:
    for today in (D(2026, 1, 15), D(2026, 6, 30), D(2026, 12, 9)):
        r = preset_range("Last 12 months", today)
        assert r.start is not None and r.end is not None
        assert len(months_between(r.start, r.end)) == 12


def test_all_time_is_unbounded() -> None:
    assert preset_range("All time", D(2026, 1, 15)) == DateRange(None, None)


def test_custom_uses_the_given_dates() -> None:
    assert preset_range("Custom", D(2026, 1, 15), D(2025, 3, 2), D(2025, 4, 9)) == DateRange(
        D(2025, 3, 2), D(2025, 4, 9)
    )


def test_custom_start_after_end_is_rejected() -> None:
    with pytest.raises(ValueError, match="after"):
        preset_range("Custom", D(2026, 1, 15), D(2025, 4, 9), D(2025, 3, 2))


def test_unknown_preset_is_rejected() -> None:
    with pytest.raises(ValueError, match="Fortnight"):
        preset_range("Fortnight", D(2026, 1, 15))
