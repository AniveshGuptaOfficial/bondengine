"""Coupon schedule generation.

Regular coupon dates are projected from an anchor date using whole-month
increments. Accrual periods use unadjusted dates, while payment dates are
adjusted with the requested business-day convention.
"""

from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Any

from .businessdays import (
    DEFAULT_CALENDAR,
    BusinessDayCalendar,
    BusinessDayConvention,
)
from .daycount import year_fraction as calculate_year_fraction
from .models import DayCount, Frequency
from .validation import (
    InvalidDateRangeError,
    require_date,
    require_date_range,
)


class ScheduleAnchor(str, Enum):
    """Date from which regular coupon dates are projected."""

    START = "Start"
    END = "End"

    def __str__(self) -> str:
        return self.value

    @classmethod
    def parse(cls, value: Any) -> ScheduleAnchor:
        """Parse a schedule-anchor name."""
        if isinstance(value, cls):
            return value
        if isinstance(value, str):
            key = " ".join(value.strip().upper().split())
            aliases = {
                "START": cls.START,
                "FORWARD": cls.START,
                "ISSUE": cls.START,
                "END": cls.END,
                "BACKWARD": cls.END,
                "MATURITY": cls.END,
            }
            try:
                return aliases[key]
            except KeyError:
                pass

        raise ValueError(
            f"unknown schedule anchor {value!r}; expected 'Start' or 'End'"
        )


@dataclass(frozen=True, slots=True)
class CouponPeriod:
    """One coupon accrual period.

    ``accrual_start`` and ``accrual_end`` are unadjusted coupon dates.
    ``payment_date`` is the adjusted cash-flow date.
    """

    accrual_start: date
    accrual_end: date
    payment_date: date
    year_fraction: Decimal
    is_stub: bool = False

    def __post_init__(self) -> None:
        if self.accrual_end <= self.accrual_start:
            raise ValueError("coupon period end must be later than start")
        if self.year_fraction <= 0:
            raise ValueError("coupon period year fraction must be positive")

    def coupon_amount(
        self, face_value: Decimal, coupon_rate: Decimal
    ) -> Decimal:
        """Return the coupon cash flow for a decimal annual coupon rate."""
        return face_value * coupon_rate * self.year_fraction


@dataclass(frozen=True, slots=True)
class CouponSchedule:
    """An ordered set of coupon periods plus their construction metadata."""

    periods: tuple[CouponPeriod, ...]
    frequency: Frequency
    day_count: DayCount
    business_day_convention: BusinessDayConvention
    business_calendar: BusinessDayCalendar
    anchor: ScheduleAnchor

    def __post_init__(self) -> None:
        if not self.periods:
            raise ValueError("schedule must contain at least one coupon period")
        for current, following in zip(self.periods, self.periods[1:]):
            if current.accrual_end != following.accrual_start:
                raise ValueError("coupon periods must be contiguous")

    @property
    def start_date(self) -> date:
        """First unadjusted accrual date."""
        return self.periods[0].accrual_start

    @property
    def maturity_date(self) -> date:
        """Final unadjusted accrual date."""
        return self.periods[-1].accrual_end

    @property
    def unadjusted_dates(self) -> tuple[date, ...]:
        """All unadjusted coupon dates, including both boundaries."""
        return (self.start_date,) + tuple(
            period.accrual_end for period in self.periods
        )

    @property
    def payment_dates(self) -> tuple[date, ...]:
        """All adjusted cash-flow dates."""
        return tuple(period.payment_date for period in self.periods)

    @property
    def total_year_fraction(self) -> Decimal:
        """Sum of all period year fractions."""
        return sum(
            (period.year_fraction for period in self.periods),
            start=Decimal(0),
        )

    def period_containing(self, settlement: date) -> CouponPeriod:
        """Return the period containing a settlement date.

        Coupon dates belong to the period beginning on that date.
        """
        value = require_date(settlement, name="settlement")
        for period in self.periods:
            if period.accrual_start <= value < period.accrual_end:
                return period
        raise InvalidDateRangeError(
            f"settlement {value.isoformat()} is outside the coupon schedule"
        )

    def accrued_year_fraction(self, settlement: date) -> Decimal:
        """Return the accrued fraction from the prior coupon date."""
        value = require_date(settlement, name="settlement")
        if value == self.start_date or value == self.maturity_date:
            return Decimal(0)
        if value < self.start_date or value > self.maturity_date:
            raise InvalidDateRangeError(
                f"settlement {value.isoformat()} is outside the coupon schedule"
            )

        period = self.period_containing(value)
        return calculate_year_fraction(
            period.accrual_start, value, self.day_count
        )


def _is_month_end(value: date) -> bool:
    return value.day == monthrange(value.year, value.month)[1]


def _add_months(anchor: date, months: int, use_eom: bool) -> date:
    """Add whole months, optionally preserving month-end status."""
    month_index = anchor.month - 1 + months
    year = anchor.year + month_index // 12
    month = month_index % 12 + 1
    last_day = monthrange(year, month)[1]

    if use_eom and _is_month_end(anchor):
        day = last_day
    else:
        day = min(anchor.day, last_day)

    return date(year, month, day)


def _regular_dates(
    anchor: date,
    boundary: date,
    step_months: int,
    direction: int,
    use_eom: bool,
) -> list[date]:
    """Project regular dates from *anchor* without crossing *boundary*."""
    dates = [anchor]
    index = 1

    while True:
        candidate = _add_months(
            anchor, direction * step_months * index, use_eom
        )
        if direction < 0 and candidate < boundary:
            break
        if direction > 0 and candidate > boundary:
            break

        dates.append(candidate)
        if candidate == boundary:
            break
        index += 1

    return dates


def generate_schedule(
    start_date: date,
    maturity_date: date,
    frequency: Frequency | str,
    day_count: DayCount | str,
    business_day_convention: BusinessDayConvention | str,
    *,
    business_calendar: BusinessDayCalendar = DEFAULT_CALENDAR,
    end_of_month: bool = True,
    anchor: ScheduleAnchor | str = ScheduleAnchor.END,
) -> CouponSchedule:
    """Generate a coupon schedule between two unadjusted dates.

    With the default end anchor, regular dates are projected backwards from
    maturity and any irregular period is a first stub. With the start anchor,
    regular dates are projected forwards from the issue/start date and any
    irregular period is a final stub.

    The end-of-month rule is active only when ``end_of_month`` is true and the
    selected anchor itself falls on a month-end date.
    """
    start, maturity = require_date_range(
        start_date,
        maturity_date,
        start_name="start_date",
        end_name="maturity_date",
        allow_equal=False,
    )
    parsed_frequency = Frequency.parse(frequency)
    parsed_day_count = DayCount.parse(day_count)
    parsed_convention = BusinessDayConvention.parse(
        business_day_convention
    )
    parsed_anchor = ScheduleAnchor.parse(anchor)

    if not isinstance(end_of_month, bool):
        raise TypeError("end_of_month must be a boolean")

    step_months = parsed_frequency.months
    if parsed_anchor is ScheduleAnchor.END:
        regular_anchor = maturity
        direction = -1
        boundary = start
    else:
        regular_anchor = start
        direction = 1
        boundary = maturity

    use_eom = end_of_month and _is_month_end(regular_anchor)
    regular = _regular_dates(
        regular_anchor,
        boundary,
        step_months,
        direction,
        use_eom,
    )
    regular_set = frozenset(regular)

    schedule_dates = sorted(regular)
    if schedule_dates[0] != start:
        schedule_dates.insert(0, start)
    if schedule_dates[-1] != maturity:
        schedule_dates.append(maturity)

    periods = []
    for accrual_start, accrual_end in zip(
        schedule_dates, schedule_dates[1:]
    ):
        periods.append(
            CouponPeriod(
                accrual_start=accrual_start,
                accrual_end=accrual_end,
                payment_date=business_calendar.adjust(
                    accrual_end, parsed_convention
                ),
                year_fraction=calculate_year_fraction(
                    accrual_start, accrual_end, parsed_day_count
                ),
                is_stub=not (
                    accrual_start in regular_set
                    and accrual_end in regular_set
                ),
            )
        )

    return CouponSchedule(
        periods=tuple(periods),
        frequency=parsed_frequency,
        day_count=parsed_day_count,
        business_day_convention=parsed_convention,
        business_calendar=business_calendar,
        anchor=parsed_anchor,
    )
