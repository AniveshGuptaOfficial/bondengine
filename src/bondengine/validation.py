"""Validation helpers and typed exceptions for the bond engine.

All domain-specific failures should derive from BondEngineError so callers can
distinguish engine errors from unrelated Python or numerical-library errors.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any


class BondEngineError(Exception):
    """Base class for all bond-engine domain errors."""


class InvalidDateRangeError(BondEngineError):
    """Raised when a date range is reversed or otherwise invalid."""


class UnknownConventionError(BondEngineError):
    """Raised when a day-count convention cannot be recognised."""


def require_date(value: Any, *, name: str = "date") -> date:
    """Return *value* as a :class:`datetime.date`.

    ``datetime`` instances are normalised to their calendar date. Other types
    are rejected rather than silently coerced, because ambiguous date strings
    are a common source of financial-calculation errors.
    """
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raise TypeError(
        f"{name} must be a datetime.date, got {type(value).__name__}"
    )


def require_date_range(
    start: Any,
    end: Any,
    *,
    start_name: str = "start_date",
    end_name: str = "end_date",
    allow_equal: bool = True,
) -> tuple[date, date]:
    """Validate and normalise two dates, returning them as calendar dates.

    Reversed ranges raise :class:`InvalidDateRangeError`. Set
    ``allow_equal=False`` when a strictly positive range is required.
    """
    start_date = require_date(start, name=start_name)
    end_date = require_date(end, name=end_name)

    if end_date < start_date:
        raise InvalidDateRangeError(
            f"{end_name} ({end_date.isoformat()}) must not be earlier than "
            f"{start_name} ({start_date.isoformat()})"
        )
    if not allow_equal and end_date == start_date:
        raise InvalidDateRangeError(
            f"{end_name} ({end_date.isoformat()}) must be later than "
            f"{start_name} ({start_date.isoformat()})"
        )

    return start_date, end_date
