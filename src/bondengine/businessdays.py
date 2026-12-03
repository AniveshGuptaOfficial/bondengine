"""Business-day calendars and date-adjustment conventions.

Holidays are supplied explicitly. This keeps the engine market-neutral and
avoids embedding assumptions about a particular country's holiday schedule.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum
from typing import Any, Final

from .validation import (
    UnknownConventionError,
    require_date,
    require_date_range,
)


def _normalise_convention(value: str) -> str:
    return " ".join(value.strip().upper().replace("_", " ").split())


class BusinessDayConvention(str, Enum):
    """Supported business-day adjustment conventions."""

    UNADJUSTED = "Unadjusted"
    FOLLOWING = "Following"
    MODIFIED_FOLLOWING = "Modified Following"
    PRECEDING = "Preceding"
    MODIFIED_PRECEDING = "Modified Preceding"

    def __str__(self) -> str:
        return self.value

    @classmethod
    def parse(cls, value: Any) -> BusinessDayConvention:
        """Parse a business-day convention name."""
        if isinstance(value, cls):
            return value
        if not isinstance(value, str):
            raise UnknownConventionError(
                f"unknown business-day convention {value!r}; "
                f"accepted values: {', '.join(member.value for member in cls)}"
            )

        try:
            return _ALIASES[_normalise_convention(value)]
        except KeyError:
            raise UnknownConventionError(
                f"unknown business-day convention {value!r}; "
                f"accepted values: {', '.join(member.value for member in cls)}"
            ) from None


_ALIASES: dict[str, BusinessDayConvention] = {
    _normalise_convention(member.value): member
    for member in BusinessDayConvention
}

_ALIASES.update(
    {
        "UNADJ": BusinessDayConvention.UNADJUSTED,
        "NONE": BusinessDayConvention.UNADJUSTED,
        "F": BusinessDayConvention.FOLLOWING,
        "MF": BusinessDayConvention.MODIFIED_FOLLOWING,
        "MOD FOLLOWING": BusinessDayConvention.MODIFIED_FOLLOWING,
        "P": BusinessDayConvention.PRECEDING,
        "MP": BusinessDayConvention.MODIFIED_PRECEDING,
        "MOD PRECEDING": BusinessDayConvention.MODIFIED_PRECEDING,
    }
)


@dataclass(frozen=True, slots=True)
class BusinessDayCalendar:
    """Immutable weekend-and-holiday calendar.

    ``weekend_days`` uses Python weekday numbers: Monday is 0 and Sunday is 6.
    Holidays that fall on a weekend are harmless because weekend days are
    already non-business days. Observed holidays must be supplied explicitly.
    """

    holidays: frozenset[date] = field(default_factory=frozenset)
    weekend_days: frozenset[int] = field(
        default_factory=lambda: frozenset({5, 6})
    )

    def __post_init__(self) -> None:
        normalised_holidays = frozenset(
            require_date(day, name="holiday") for day in self.holidays
        )
        normalised_weekend = frozenset(self.weekend_days)

        if not normalised_weekend.issubset(range(7)):
            raise ValueError("weekend_days must contain only integers from 0 to 6")
        if len(normalised_weekend) == 7:
            raise ValueError("at least one weekday must be a business day")

        object.__setattr__(self, "holidays", normalised_holidays)
        object.__setattr__(self, "weekend_days", normalised_weekend)

    def is_business_day(self, day: date) -> bool:
        """Return True when *day* is neither a weekend nor a supplied holiday."""
        value = require_date(day)
        return (
            value.weekday() not in self.weekend_days
            and value not in self.holidays
        )

    def _roll(self, day: date, step: int) -> date:
        current = day
        while True:
            current += timedelta(days=step)
            if self.is_business_day(current):
                return current

    def next_business_day(self, day: date) -> date:
        """Return *day* if it is a business day, otherwise the next one."""
        value = require_date(day)
        if self.is_business_day(value):
            return value
        return self._roll(value, 1)

    def previous_business_day(self, day: date) -> date:
        """Return *day* if it is a business day, otherwise the previous one."""
        value = require_date(day)
        if self.is_business_day(value):
            return value
        return self._roll(value, -1)

    def adjust(
        self,
        day: date,
        convention: BusinessDayConvention | str = (
            BusinessDayConvention.MODIFIED_FOLLOWING
        ),
    ) -> date:
        """Adjust *day* according to the requested convention."""
        value = require_date(day)
        parsed_convention = BusinessDayConvention.parse(convention)

        if (
            parsed_convention is BusinessDayConvention.UNADJUSTED
            or self.is_business_day(value)
        ):
            return value

        if parsed_convention is BusinessDayConvention.FOLLOWING:
            return self._roll(value, 1)
        if parsed_convention is BusinessDayConvention.PRECEDING:
            return self._roll(value, -1)
        if parsed_convention is BusinessDayConvention.MODIFIED_FOLLOWING:
            adjusted = self._roll(value, 1)
            if (adjusted.year, adjusted.month) != (value.year, value.month):
                return self._roll(value, -1)
            return adjusted

        adjusted = self._roll(value, -1)
        if (adjusted.year, adjusted.month) != (value.year, value.month):
            return self._roll(value, 1)
        return adjusted

    def add_business_days(self, day: date, days: int) -> date:
        """Move *days* business days from *day*.

        Positive counts consider business days strictly after the start,
        negative counts consider business days strictly before it. A zero count
        rolls a non-business starting date forward to the next business day.
        """
        value = require_date(day)
        if isinstance(days, bool) or not isinstance(days, int):
            raise TypeError("days must be an integer")
        if days == 0:
            return self.adjust(value, BusinessDayConvention.FOLLOWING)

        step = 1 if days > 0 else -1
        remaining = abs(days)
        current = value

        while remaining:
            current += timedelta(days=step)
            if self.is_business_day(current):
                remaining -= 1

        return current

    def business_days_between(self, start: date, end: date) -> int:
        """Count business days in the half-open interval ``[start, end)``."""
        start_date, end_date = require_date_range(start, end)
        total_days = (end_date - start_date).days
        if total_days == 0:
            return 0

        business_days_per_week = 7 - len(self.weekend_days)
        full_weeks, remainder = divmod(total_days, 7)
        count = full_weeks * business_days_per_week

        start_weekday = start_date.weekday()
        for offset in range(remainder):
            if (start_weekday + offset) % 7 not in self.weekend_days:
                count += 1

        for holiday in self.holidays:
            if (
                start_date <= holiday < end_date
                and holiday.weekday() not in self.weekend_days
            ):
                count -= 1

        return count


DEFAULT_CALENDAR: Final[BusinessDayCalendar] = BusinessDayCalendar()


def is_business_day(
    day: date,
    business_calendar: BusinessDayCalendar = DEFAULT_CALENDAR,
) -> bool:
    """Return whether *day* is a business day in *business_calendar*."""
    return business_calendar.is_business_day(day)


def adjust(
    day: date,
    convention: BusinessDayConvention | str = (
        BusinessDayConvention.MODIFIED_FOLLOWING
    ),
    business_calendar: BusinessDayCalendar = DEFAULT_CALENDAR,
) -> date:
    """Adjust *day* using *business_calendar*."""
    return business_calendar.adjust(day, convention)


def add_business_days(
    day: date,
    days: int,
    business_calendar: BusinessDayCalendar = DEFAULT_CALENDAR,
) -> date:
    """Add *days* business days using *business_calendar*."""
    return business_calendar.add_business_days(day, days)


def business_days_between(
    start: date,
    end: date,
    business_calendar: BusinessDayCalendar = DEFAULT_CALENDAR,
) -> int:
    """Count business days in ``[start, end)`` using *business_calendar*."""
    return business_calendar.business_days_between(start, end)
