"""Property-based invariants for ACT day-count conventions.

Additivity is intentionally tested only for ACT conventions. The 30/360
family is a mixed month/year convention and is not additive in general.
"""

from datetime import date
from decimal import Decimal

from hypothesis import given, settings, strategies as st

from bondengine.daycount import day_count, year_fraction
from bondengine.models import DayCount

ACTUAL_CONVENTIONS = (
    DayCount.ACT_360,
    DayCount.ACT_365F,
    DayCount.ACT_ACT_ISDA,
)

DATE_STRATEGY = st.dates(
    min_value=date(1900, 1, 1),
    max_value=date(2100, 12, 31),
)

YEAR_FRACTION_TOLERANCE = Decimal("1e-24")


@given(a=DATE_STRATEGY, b=DATE_STRATEGY, c=DATE_STRATEGY)
@settings(max_examples=250, deadline=None)
def test_act_day_counts_are_additive(
    a: date, b: date, c: date
) -> None:
    first, second, third = sorted((a, b, c))

    for convention in ACTUAL_CONVENTIONS:
        assert (
            day_count(first, second, convention)
            + day_count(second, third, convention)
            == day_count(first, third, convention)
        )


@given(a=DATE_STRATEGY, b=DATE_STRATEGY, c=DATE_STRATEGY)
@settings(max_examples=250, deadline=None)
def test_act_year_fractions_are_additive(
    a: date, b: date, c: date
) -> None:
    first, second, third = sorted((a, b, c))

    for convention in ACTUAL_CONVENTIONS:
        left = year_fraction(first, second, convention) + year_fraction(
            second, third, convention
        )
        right = year_fraction(first, third, convention)
        assert abs(left - right) <= YEAR_FRACTION_TOLERANCE


@given(a=DATE_STRATEGY, b=DATE_STRATEGY, c=DATE_STRATEGY)
@settings(max_examples=250, deadline=None)
def test_act_year_fractions_are_monotonic(
    a: date, b: date, c: date
) -> None:
    first, second, third = sorted((a, b, c))

    for convention in ACTUAL_CONVENTIONS:
        assert year_fraction(first, second, convention) <= year_fraction(
            first, third, convention
        )


@given(st.integers(min_value=1900, max_value=2099))
@settings(max_examples=100, deadline=None)
def test_act_act_isda_full_calendar_year_is_exactly_one(year: int) -> None:
    start = date(year, 1, 1)
    end = date(year + 1, 1, 1)

    assert year_fraction(start, end, DayCount.ACT_ACT_ISDA) == Decimal(1)
