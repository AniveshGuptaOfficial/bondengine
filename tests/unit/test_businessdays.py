"""Unit tests for business-day calendars and date adjustment."""

from datetime import date, datetime

import pytest

from bondengine.businessdays import (
    BusinessDayCalendar,
    BusinessDayConvention,
    add_business_days,
    adjust,
    business_days_between,
    is_business_day,
)
from bondengine.validation import InvalidDateRangeError

WEEKEND_CALENDAR = BusinessDayCalendar()
HOLIDAY_CALENDAR = BusinessDayCalendar(
    holidays={
        date(2024, 1, 1),
        date(2024, 3, 29),
        date(2024, 12, 25),
    }
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Unadjusted", BusinessDayConvention.UNADJUSTED),
        ("unadj", BusinessDayConvention.UNADJUSTED),
        ("Following", BusinessDayConvention.FOLLOWING),
        ("F", BusinessDayConvention.FOLLOWING),
        ("Modified Following", BusinessDayConvention.MODIFIED_FOLLOWING),
        ("mf", BusinessDayConvention.MODIFIED_FOLLOWING),
        ("modified_following", BusinessDayConvention.MODIFIED_FOLLOWING),
        ("Preceding", BusinessDayConvention.PRECEDING),
        ("P", BusinessDayConvention.PRECEDING),
        ("Modified Preceding", BusinessDayConvention.MODIFIED_PRECEDING),
        ("mp", BusinessDayConvention.MODIFIED_PRECEDING),
    ],
)
def test_business_day_convention_parse(
    text: str, expected: BusinessDayConvention
) -> None:
    assert BusinessDayConvention.parse(text) is expected


@pytest.mark.parametrize("member", list(BusinessDayConvention))
def test_business_day_convention_string(
    member: BusinessDayConvention,
) -> None:
    assert str(member) == member.value
    assert BusinessDayConvention.parse(member) is member


def test_weekend_calendar() -> None:
    assert WEEKEND_CALENDAR.is_business_day(date(2024, 1, 5))
    assert not WEEKEND_CALENDAR.is_business_day(date(2024, 1, 6))
    assert not WEEKEND_CALENDAR.is_business_day(date(2024, 1, 7))


def test_next_and_previous_business_day_are_idempotent() -> None:
    business_day = date(2024, 1, 5)

    assert WEEKEND_CALENDAR.next_business_day(business_day) == business_day
    assert (
        WEEKEND_CALENDAR.previous_business_day(business_day)
        == business_day
    )


def test_following_adjustment() -> None:
    assert WEEKEND_CALENDAR.adjust(
        date(2024, 1, 6), BusinessDayConvention.FOLLOWING
    ) == date(2024, 1, 8)


def test_preceding_adjustment() -> None:
    assert WEEKEND_CALENDAR.adjust(
        date(2024, 1, 6), BusinessDayConvention.PRECEDING
    ) == date(2024, 1, 5)


def test_holiday_adjustment() -> None:
    assert HOLIDAY_CALENDAR.adjust(
        date(2024, 1, 1), BusinessDayConvention.FOLLOWING
    ) == date(2024, 1, 2)
    assert HOLIDAY_CALENDAR.adjust(
        date(2024, 1, 1), BusinessDayConvention.PRECEDING
    ) == date(2023, 12, 29)


def test_modified_following_crosses_month_backwards() -> None:
    assert WEEKEND_CALENDAR.adjust(
        date(2024, 3, 30), BusinessDayConvention.MODIFIED_FOLLOWING
    ) == date(2024, 3, 29)


def test_modified_preceding_crosses_month_forwards() -> None:
    assert WEEKEND_CALENDAR.adjust(
        date(2025, 3, 1), BusinessDayConvention.MODIFIED_PRECEDING
    ) == date(2025, 3, 3)


def test_unadjusted_leaves_non_business_day_unchanged() -> None:
    assert WEEKEND_CALENDAR.adjust(
        date(2024, 1, 6), BusinessDayConvention.UNADJUSTED
    ) == date(2024, 1, 6)


def test_business_day_remains_unchanged() -> None:
    value = date(2024, 1, 5)

    for convention in BusinessDayConvention:
        assert WEEKEND_CALENDAR.adjust(value, convention) == value


def test_add_business_days_positive_and_negative() -> None:
    friday = date(2024, 1, 5)
    monday = date(2024, 1, 8)

    assert WEEKEND_CALENDAR.add_business_days(friday, 1) == monday
    assert WEEKEND_CALENDAR.add_business_days(monday, -1) == friday


def test_add_zero_business_days_rolls_forward() -> None:
    assert WEEKEND_CALENDAR.add_business_days(
        date(2024, 1, 6), 0
    ) == date(2024, 1, 8)


def test_add_business_days_skips_holiday() -> None:
    friday = date(2023, 12, 29)

    assert HOLIDAY_CALENDAR.add_business_days(friday, 1) == date(2024, 1, 2)


def test_business_days_between() -> None:
    assert WEEKEND_CALENDAR.business_days_between(
        date(2024, 1, 5), date(2024, 1, 8)
    ) == 1
    assert WEEKEND_CALENDAR.business_days_between(
        date(2024, 1, 8), date(2024, 1, 12)
    ) == 4
    assert WEEKEND_CALENDAR.business_days_between(
        date(2024, 1, 6), date(2024, 1, 8)
    ) == 0
    assert WEEKEND_CALENDAR.business_days_between(
        date(2024, 1, 5), date(2024, 1, 5)
    ) == 0


def test_business_days_between_excludes_holiday() -> None:
    assert HOLIDAY_CALENDAR.business_days_between(
        date(2024, 1, 1), date(2024, 1, 3)
    ) == 1


def test_business_days_between_rejects_reversed_range() -> None:
    with pytest.raises(InvalidDateRangeError):
        WEEKEND_CALENDAR.business_days_between(
            date(2024, 1, 8), date(2024, 1, 5)
        )


def test_next_and_previous_business_day() -> None:
    saturday = date(2024, 1, 6)

    assert WEEKEND_CALENDAR.next_business_day(saturday) == date(2024, 1, 8)
    assert WEEKEND_CALENDAR.previous_business_day(saturday) == date(
        2024, 1, 5
    )


def test_module_level_helpers_use_weekend_calendar() -> None:
    saturday = date(2024, 1, 6)

    assert is_business_day(date(2024, 1, 5))
    assert not is_business_day(saturday)
    assert adjust(saturday, "Following") == date(2024, 1, 8)
    assert add_business_days(date(2024, 1, 5), 1) == date(2024, 1, 8)
    assert business_days_between(date(2024, 1, 5), date(2024, 1, 8)) == 1


def test_datetime_is_normalised() -> None:
    result = WEEKEND_CALENDAR.adjust(
        datetime(2024, 1, 6, 14, 30), BusinessDayConvention.FOLLOWING
    )

    assert result == date(2024, 1, 8)
    assert type(result) is date
