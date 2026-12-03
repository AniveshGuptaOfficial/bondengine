"""Property-based invariants for business-day calculations."""

from datetime import date, timedelta

from hypothesis import given, settings, strategies as st

from bondengine.businessdays import BusinessDayCalendar, BusinessDayConvention

CALENDAR = BusinessDayCalendar(
    holidays={
        date(2024, 1, 1),
        date(2024, 3, 29),
        date(2024, 12, 25),
        date(2025, 1, 1),
    }
)
DATE_STRATEGY = st.dates(min_value=date(2020, 1, 1), max_value=date(2030, 12, 31))


@given(day=DATE_STRATEGY)
@settings(max_examples=200, deadline=None)
def test_following_is_on_or_after_input(day: date) -> None:
    adjusted = CALENDAR.adjust(day, BusinessDayConvention.FOLLOWING)

    assert adjusted >= day
    assert CALENDAR.is_business_day(adjusted)


@given(day=DATE_STRATEGY)
@settings(max_examples=200, deadline=None)
def test_preceding_is_on_or_before_input(day: date) -> None:
    adjusted = CALENDAR.adjust(day, BusinessDayConvention.PRECEDING)

    assert adjusted <= day
    assert CALENDAR.is_business_day(adjusted)


@given(day=DATE_STRATEGY)
@settings(max_examples=200, deadline=None)
def test_modified_adjustments_are_idempotent(day: date) -> None:
    following = CALENDAR.adjust(
        day, BusinessDayConvention.MODIFIED_FOLLOWING
    )
    preceding = CALENDAR.adjust(
        day, BusinessDayConvention.MODIFIED_PRECEDING
    )

    assert CALENDAR.is_business_day(following)
    assert CALENDAR.is_business_day(preceding)
    assert (
        CALENDAR.adjust(following, BusinessDayConvention.MODIFIED_FOLLOWING)
        == following
    )
    assert (
        CALENDAR.adjust(preceding, BusinessDayConvention.MODIFIED_PRECEDING)
        == preceding
    )


@given(
    start=DATE_STRATEGY,
    end=DATE_STRATEGY,
)
@settings(max_examples=100, deadline=None)
def test_business_days_between_matches_brute_force(
    start: date, end: date
) -> None:
    first, second = sorted((start, end))
    expected = sum(
        1
        for offset in range((second - first).days)
        if CALENDAR.is_business_day(first + timedelta(days=offset))
    )

    assert CALENDAR.business_days_between(first, second) == expected


@given(day=DATE_STRATEGY, days=st.integers(min_value=0, max_value=30))
@settings(max_examples=200, deadline=None)
def test_add_business_days_agrees_with_count(
    day: date, days: int
) -> None:
    start = CALENDAR.adjust(day, BusinessDayConvention.FOLLOWING)
    result = CALENDAR.add_business_days(start, days)

    assert CALENDAR.is_business_day(result)
    assert CALENDAR.business_days_between(start, result) == days
