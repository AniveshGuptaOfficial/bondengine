"""Property-based invariants for coupon schedule generation."""

from datetime import date
from decimal import Decimal

from hypothesis import assume, given, settings, strategies as st

from bondengine.businessdays import (
    BusinessDayCalendar,
    BusinessDayConvention,
)
from bondengine.daycount import year_fraction
from bondengine.models import DayCount, Frequency
from bondengine.schedule import ScheduleAnchor, generate_schedule

CALENDAR = BusinessDayCalendar(
    holidays={
        date(2024, 1, 1),
        date(2024, 3, 29),
        date(2024, 12, 25),
        date(2025, 1, 1),
    }
)
DATE_STRATEGY = st.dates(
    min_value=date(1995, 1, 1),
    max_value=date(2035, 12, 31),
)
FREQUENCY_STRATEGY = st.sampled_from(list(Frequency))
ANCHOR_STRATEGY = st.sampled_from(list(ScheduleAnchor))
CONVENTION_STRATEGY = st.sampled_from(list(BusinessDayConvention))
TOLERANCE = Decimal("1e-24")


@given(
    first=DATE_STRATEGY,
    second=DATE_STRATEGY,
    frequency=FREQUENCY_STRATEGY,
    anchor=ANCHOR_STRATEGY,
    end_of_month=st.booleans(),
)
@settings(max_examples=150, deadline=None)
def test_schedule_structure_is_consistent(
    first: date,
    second: date,
    frequency: Frequency,
    anchor: ScheduleAnchor,
    end_of_month: bool,
) -> None:
    start, maturity = sorted((first, second))
    assume(start < maturity)

    schedule = generate_schedule(
        start,
        maturity,
        frequency,
        DayCount.ACT_ACT_ISDA,
        BusinessDayConvention.UNADJUSTED,
        anchor=anchor,
        end_of_month=end_of_month,
    )

    dates = schedule.unadjusted_dates
    assert dates[0] == start
    assert dates[-1] == maturity
    assert all(left < right for left, right in zip(dates, dates[1:]))
    assert all(period.year_fraction > 0 for period in schedule.periods)
    assert sum(period.is_stub for period in schedule.periods) <= 1
    assert schedule.payment_dates == tuple(
        period.accrual_end for period in schedule.periods
    )


@given(
    first=DATE_STRATEGY,
    second=DATE_STRATEGY,
    frequency=FREQUENCY_STRATEGY,
    anchor=ANCHOR_STRATEGY,
)
@settings(max_examples=100, deadline=None)
def test_period_fractions_match_direct_calculation(
    first: date,
    second: date,
    frequency: Frequency,
    anchor: ScheduleAnchor,
) -> None:
    start, maturity = sorted((first, second))
    assume(start < maturity)

    schedule = generate_schedule(
        start,
        maturity,
        frequency,
        DayCount.ACT_ACT_ISDA,
        BusinessDayConvention.UNADJUSTED,
        anchor=anchor,
    )

    for period in schedule.periods:
        assert period.year_fraction == year_fraction(
            period.accrual_start,
            period.accrual_end,
            DayCount.ACT_ACT_ISDA,
        )

    direct = year_fraction(start, maturity, DayCount.ACT_ACT_ISDA)
    assert abs(schedule.total_year_fraction - direct) <= TOLERANCE


@given(
    first=DATE_STRATEGY,
    second=DATE_STRATEGY,
    frequency=FREQUENCY_STRATEGY,
    anchor=ANCHOR_STRATEGY,
    convention=CONVENTION_STRATEGY,
)
@settings(max_examples=100, deadline=None)
def test_payment_dates_are_adjusted_and_business_valid(
    first: date,
    second: date,
    frequency: Frequency,
    anchor: ScheduleAnchor,
    convention: BusinessDayConvention,
) -> None:
    start, maturity = sorted((first, second))
    assume(start < maturity)

    schedule = generate_schedule(
        start,
        maturity,
        frequency,
        DayCount.ACT_365F,
        convention,
        business_calendar=CALENDAR,
        anchor=anchor,
    )

    for period in schedule.periods:
        assert period.payment_date == CALENDAR.adjust(
            period.accrual_end, convention
        )
        if convention is not BusinessDayConvention.UNADJUSTED:
            assert CALENDAR.is_business_day(period.payment_date)
