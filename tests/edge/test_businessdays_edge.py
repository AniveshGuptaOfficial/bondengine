"""Edge-case tests for business-day calendars."""

from datetime import date, datetime

import pytest

from bondengine.businessdays import (
    BusinessDayCalendar,
    BusinessDayConvention,
    adjust,
    business_days_between,
)
from bondengine.validation import UnknownConventionError


def test_custom_weekend_supports_sunday_business_day() -> None:
    calendar = BusinessDayCalendar(weekend_days=frozenset({4, 5}))

    assert not calendar.is_business_day(date(2024, 1, 5))
    assert not calendar.is_business_day(date(2024, 1, 6))
    assert calendar.is_business_day(date(2024, 1, 7))


def test_holiday_on_weekend_does_not_reduce_business_day_count() -> None:
    calendar = BusinessDayCalendar(holidays={date(2024, 1, 6)})

    assert (
        calendar.business_days_between(date(2024, 1, 5), date(2024, 1, 8))
        == 1
    )


def test_datetime_holiday_is_normalised_to_date() -> None:
    calendar = BusinessDayCalendar(
        holidays={datetime(2024, 1, 1, 12, 30)}
    )

    assert calendar.holidays == frozenset({date(2024, 1, 1)})
    assert not calendar.is_business_day(date(2024, 1, 1))


@pytest.mark.parametrize(
    "weekend_days",
    [
        frozenset({7}),
        frozenset({-1}),
        frozenset({0, 1, 2, 3, 4, 5, 6}),
    ],
)
def test_invalid_weekend_masks_are_rejected(
    weekend_days: frozenset[int],
) -> None:
    with pytest.raises(ValueError):
        BusinessDayCalendar(weekend_days=weekend_days)


@pytest.mark.parametrize(
    "value",
    ["", "Modified", "Business Day", None, 1],
)
def test_unknown_business_day_conventions_raise_typed_error(
    value: object,
) -> None:
    with pytest.raises(UnknownConventionError):
        BusinessDayConvention.parse(value)


@pytest.mark.parametrize("days", [1.5, True, False, "1"])
def test_add_business_days_requires_integer_count(days: object) -> None:
    with pytest.raises(TypeError):
        BusinessDayCalendar().add_business_days(date(2024, 1, 5), days)


def test_adjustment_to_non_business_day_is_rejected_as_convention() -> None:
    with pytest.raises(UnknownConventionError):
        adjust(date(2024, 1, 6), "Following Business Day")


def test_business_days_between_large_span() -> None:
    calendar = BusinessDayCalendar()

    assert (
        calendar.business_days_between(
            date(2000, 1, 1), date(2030, 1, 1)
        )
        > 7000
    )


def test_empty_holiday_calendar_is_valid() -> None:
    calendar = BusinessDayCalendar(holidays=frozenset())

    assert calendar.is_business_day(date(2024, 1, 5))


@pytest.mark.parametrize("convention", list(BusinessDayConvention))
def test_all_conventions_return_a_business_day(
    convention: BusinessDayConvention,
) -> None:
    calendar = BusinessDayCalendar(holidays={date(2024, 1, 1)})

    if convention is BusinessDayConvention.UNADJUSTED:
        assert calendar.adjust(date(2024, 1, 1), convention) == date(
            2024, 1, 1
        )
    else:
        assert calendar.is_business_day(
            calendar.adjust(date(2024, 1, 1), convention)
        )
