"""Unit tests for shared validation helpers."""

from datetime import date, datetime
from decimal import Decimal

import pytest

from bondengine.validation import (
    BondEngineError,
    InvalidDateRangeError,
    UnknownConventionError,
    require_date,
    require_date_range,
    require_decimal,
)


def test_require_date_accepts_date_and_normalises_datetime() -> None:
    value = date(2024, 1, 2)

    assert require_date(value) is value
    normalised = require_date(datetime(2024, 1, 2, 15, 30))
    assert normalised == value
    assert type(normalised) is date


@pytest.mark.parametrize("value", ["2024-01-02", 20240102, None])
def test_require_date_rejects_non_dates(value: object) -> None:
    with pytest.raises(TypeError):
        require_date(value)


def test_require_date_range_accepts_equal_dates_by_default() -> None:
    start, end = require_date_range(
        date(2024, 1, 1), date(2024, 1, 1)
    )

    assert start == end == date(2024, 1, 1)


def test_require_date_range_rejects_reversed_and_equal_when_disallowed() -> None:
    with pytest.raises(InvalidDateRangeError):
        require_date_range(date(2024, 1, 2), date(2024, 1, 1))
    with pytest.raises(InvalidDateRangeError):
        require_date_range(
            date(2024, 1, 1),
            date(2024, 1, 1),
            allow_equal=False,
        )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("0.05"), Decimal("0.05")),
        (5, Decimal(5)),
        (0.1, Decimal("0.1")),
        ("0.1", Decimal("0.1")),
    ],
)
def test_require_decimal_converts_supported_values(
    value: object, expected: Decimal
) -> None:
    assert require_decimal(value) == expected


@pytest.mark.parametrize("value", [True, False, None, object()])
def test_require_decimal_rejects_unsupported_types(value: object) -> None:
    with pytest.raises(TypeError):
        require_decimal(value)


@pytest.mark.parametrize(
    "value", ["not-a-number", Decimal("NaN"), Decimal("Infinity")]
)
def test_require_decimal_rejects_invalid_numbers(value: object) -> None:
    with pytest.raises(ValueError):
        require_decimal(value)


def test_domain_errors_share_a_base_class() -> None:
    assert issubclass(InvalidDateRangeError, BondEngineError)
    assert issubclass(UnknownConventionError, BondEngineError)
