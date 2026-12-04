"""Edge-case tests for coupon schedule generation."""

from calendar import monthrange
from datetime import date, datetime
from decimal import Decimal

import pytest

from bondengine.businessdays import (
    BusinessDayCalendar,
    BusinessDayConvention,
)
from bondengine.models import DayCount, Frequency
from bondengine.schedule import ScheduleAnchor, generate_schedule
from bondengine.validation import (
    InvalidDateRangeError,
    UnknownConventionError,
)


@pytest.mark.parametrize(
    ("start", "maturity"),
    [
        (date(2024, 1, 2), date(2024, 1, 1)),
        (date(2024, 1, 1), date(2024, 1, 1)),
    ],
)
def test_schedule_requires_positive_date_range(
    start: date, maturity: date
) -> None:
    with pytest.raises(InvalidDateRangeError):
        generate_schedule(
            start,
            maturity,
            Frequency.ANNUAL,
            DayCount.ACT_365F,
            BusinessDayConvention.UNADJUSTED,
        )


@pytest.mark.parametrize("frequency", ["Weekly", "", None, 12])
def test_invalid_frequency_is_rejected(frequency: object) -> None:
    with pytest.raises(UnknownConventionError):
        generate_schedule(
            date(2024, 1, 1),
            date(2025, 1, 1),
            frequency,
            DayCount.ACT_365F,
            BusinessDayConvention.UNADJUSTED,
        )


def test_invalid_day_count_is_rejected() -> None:
    with pytest.raises(UnknownConventionError):
        generate_schedule(
            date(2024, 1, 1),
            date(2025, 1, 1),
            Frequency.ANNUAL,
            "ACT/365A",
            BusinessDayConvention.UNADJUSTED,
        )


def test_invalid_business_day_convention_is_rejected() -> None:
    with pytest.raises(UnknownConventionError):
        generate_schedule(
            date(2024, 1, 1),
            date(2025, 1, 1),
            Frequency.ANNUAL,
            DayCount.ACT_365F,
            "Next Good Day",
        )


@pytest.mark.parametrize("anchor", ["Sideways", "", None, 1])
def test_invalid_schedule_anchor_is_rejected(anchor: object) -> None:
    with pytest.raises(ValueError):
        ScheduleAnchor.parse(anchor)


def test_schedule_anchor_string_representation() -> None:
    assert str(ScheduleAnchor.START) == "Start"
    assert str(ScheduleAnchor.END) == "End"


def test_end_of_month_flag_must_be_boolean() -> None:
    with pytest.raises(TypeError):
        generate_schedule(
            date(2024, 1, 1),
            date(2025, 1, 1),
            Frequency.ANNUAL,
            DayCount.ACT_365F,
            BusinessDayConvention.UNADJUSTED,
            end_of_month=1,
        )


def test_single_day_schedule_is_a_stub() -> None:
    schedule = generate_schedule(
        date(2024, 1, 1),
        date(2024, 1, 2),
        Frequency.ANNUAL,
        DayCount.ACT_365F,
        BusinessDayConvention.UNADJUSTED,
    )

    assert schedule.unadjusted_dates == (
        date(2024, 1, 1),
        date(2024, 1, 2),
    )
    assert len(schedule.periods) == 1
    assert schedule.periods[0].is_stub
    assert schedule.periods[0].year_fraction == Decimal(1) / Decimal(365)


def test_monthly_schedule_uses_month_ends() -> None:
    schedule = generate_schedule(
        date(2024, 1, 31),
        date(2024, 12, 31),
        Frequency.MONTHLY,
        DayCount.ACT_365F,
        BusinessDayConvention.UNADJUSTED,
        end_of_month=True,
    )

    expected = (
        date(2024, 1, 31),
        date(2024, 2, 29),
        date(2024, 3, 31),
        date(2024, 4, 30),
        date(2024, 5, 31),
        date(2024, 6, 30),
        date(2024, 7, 31),
        date(2024, 8, 31),
        date(2024, 9, 30),
        date(2024, 10, 31),
        date(2024, 11, 30),
        date(2024, 12, 31),
    )
    assert schedule.unadjusted_dates == expected
    assert all(
        value.day == monthrange(value.year, value.month)[1]
        for value in schedule.unadjusted_dates
    )


def test_leap_day_maturity_with_end_of_month_rule() -> None:
    schedule = generate_schedule(
        date(2023, 8, 31),
        date(2024, 2, 29),
        Frequency.SEMIANNUAL,
        DayCount.ACT_ACT_ISDA,
        BusinessDayConvention.UNADJUSTED,
        end_of_month=True,
    )

    assert schedule.unadjusted_dates == (
        date(2023, 8, 31),
        date(2024, 2, 29),
    )
    assert not schedule.periods[0].is_stub


def test_datetime_boundaries_are_normalised() -> None:
    schedule = generate_schedule(
        datetime(2024, 1, 1, 10, 30),
        datetime(2025, 1, 1, 16, 45),
        Frequency.ANNUAL,
        DayCount.ACT_365F,
        BusinessDayConvention.UNADJUSTED,
    )

    assert schedule.start_date == date(2024, 1, 1)
    assert schedule.maturity_date == date(2025, 1, 1)
    assert type(schedule.start_date) is date


def test_all_following_payment_dates_are_business_days() -> None:
    calendar = BusinessDayCalendar(
        holidays={
            date(2024, 1, 1),
            date(2024, 7, 4),
            date(2025, 1, 1),
        }
    )
    schedule = generate_schedule(
        date(2023, 7, 4),
        date(2025, 1, 1),
        Frequency.SEMIANNUAL,
        DayCount.ACT_365F,
        BusinessDayConvention.FOLLOWING,
        business_calendar=calendar,
    )

    assert all(
        calendar.is_business_day(payment_date)
        for payment_date in schedule.payment_dates
    )


def test_accrued_fraction_rejects_dates_outside_schedule() -> None:
    schedule = generate_schedule(
        date(2024, 1, 1),
        date(2025, 1, 1),
        Frequency.ANNUAL,
        DayCount.ACT_365F,
        BusinessDayConvention.UNADJUSTED,
    )

    with pytest.raises(InvalidDateRangeError):
        schedule.accrued_year_fraction(date(2023, 12, 31))
    with pytest.raises(InvalidDateRangeError):
        schedule.accrued_year_fraction(date(2025, 1, 2))
    with pytest.raises(InvalidDateRangeError):
        schedule.period_containing(date(2025, 1, 1))
