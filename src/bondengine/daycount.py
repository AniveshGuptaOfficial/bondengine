"""Day-count calculations for supported bond conventions.

The reference path returns :class:`decimal.Decimal` year fractions. A later
NumPy batch path can use the corresponding float implementation for speed.
"""

from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal, localcontext
from typing import Final

from .models import DayCount
from .validation import require_date_range

DECIMAL_PRECISION: Final[int] = 28


def _days_30_360_bond(start: date, end: date) -> int:
    """Return the ISDA 30/360 Bond Basis day count.

    Unlike the NASD/SIA variant, no end-of-February adjustment is applied.
    """
    start_day = min(start.day, 30)
    end_day = end.day
    if end_day == 31 and start_day == 30:
        end_day = 30

    return (
        360 * (end.year - start.year)
        + 30 * (end.month - start.month)
        + (end_day - start_day)
    )


def _days_30e_360(start: date, end: date) -> int:
    """Return the 30E/360 day count."""
    start_day = min(start.day, 30)
    end_day = min(end.day, 30)

    return (
        360 * (end.year - start.year)
        + 30 * (end.month - start.month)
        + (end_day - start_day)
    )


def _days_in_year(year: int) -> int:
    return 366 if calendar.isleap(year) else 365


def _act_act_isda(start: date, end: date) -> Decimal:
    """Return the ACT/ACT ISDA year fraction, split at calendar year ends."""
    total = Decimal(0)
    current = start

    while current.year < end.year:
        next_year = date(current.year + 1, 1, 1)
        total += Decimal((next_year - current).days) / Decimal(
            _days_in_year(current.year)
        )
        current = next_year

    total += Decimal((end - current).days) / Decimal(_days_in_year(current.year))
    return total


def _day_count_unchecked(
    start: date, end: date, convention: DayCount
) -> int:
    if convention is DayCount.THIRTY_360_BOND:
        return _days_30_360_bond(start, end)
    if convention is DayCount.THIRTY_E_360:
        return _days_30e_360(start, end)
    return (end - start).days


def day_count(
    start: date,
    end: date,
    convention: DayCount | str,
) -> int:
    """Return the convention-specific whole-day count from *start* to *end*.

    For ACT/ACT ISDA this is the raw actual day count; the year-fraction
    function performs the calendar-year split.
    """
    start_date, end_date = require_date_range(start, end)
    parsed_convention = DayCount.parse(convention)
    return _day_count_unchecked(start_date, end_date, parsed_convention)


def year_fraction(
    start: date,
    end: date,
    convention: DayCount | str,
) -> Decimal:
    """Return the year fraction from *start* to *end* as a Decimal."""
    start_date, end_date = require_date_range(start, end)
    parsed_convention = DayCount.parse(convention)

    with localcontext() as context:
        context.prec = DECIMAL_PRECISION

        if parsed_convention is DayCount.ACT_ACT_ISDA:
            return _act_act_isda(start_date, end_date)

        numerator = _day_count_unchecked(
            start_date, end_date, parsed_convention
        )
        basis = 365 if parsed_convention is DayCount.ACT_365F else 360
        return Decimal(numerator) / Decimal(basis)


def year_fraction_float(
    start: date,
    end: date,
    convention: DayCount | str,
) -> float:
    """Return the year fraction from *start* to *end* as a float."""
    return float(year_fraction(start, end, convention))
