"""Edge-case tests for day-count calculations."""

from datetime import date, datetime
from decimal import Decimal

import pytest

from bondengine.daycount import day_count, year_fraction, year_fraction_float
from bondengine.models import DayCount
from bondengine.validation import (
    InvalidDateRangeError,
    UnknownConventionError,
    require_date,
    require_date_range,
)


@pytest.mark.parametrize("convention", list(DayCount))
def test_same_date_has_zero_day_count_and_year_fraction(
    convention: DayCount,
) -> None:
    value = date(2024, 2, 29)

    assert day_count(value, value, convention) == 0
    assert year_fraction(value, value, convention) == Decimal(0)
    assert year_fraction_float(value, value, convention) == 0.0


@pytest.mark.parametrize("convention", list(DayCount))
def test_reversed_range_is_rejected(convention: DayCount) -> None:
    with pytest.raises(InvalidDateRangeError):
        day_count(date(2024, 1, 2), date(2024, 1, 1), convention)


@pytest.mark.parametrize("convention", list(DayCount))
def test_reversed_range_is_rejected_by_year_fraction(
    convention: DayCount,
) -> None:
    with pytest.raises(InvalidDateRangeError):
        year_fraction(date(2024, 1, 2), date(2024, 1, 1), convention)


def test_bond_basis_has_no_nasd_end_of_february_adjustment() -> None:
    # The NASD/SIA variant would move 28 Feb to 30 Feb and return 30 days.
    start = date(2023, 1, 31)
    end = date(2023, 2, 28)

    assert day_count(start, end, DayCount.THIRTY_360_BOND) == 28


def test_bond_basis_has_no_leap_february_end_adjustment() -> None:
    start = date(2024, 1, 31)
    end = date(2024, 2, 29)

    assert day_count(start, end, DayCount.THIRTY_360_BOND) == 29


def test_bond_basis_adjusts_end_31_only_after_day_30_or_31_start() -> None:
    assert (
        day_count(
            date(2023, 1, 15),
            date(2023, 3, 31),
            DayCount.THIRTY_360_BOND,
        )
        == 76
    )
    assert (
        day_count(
            date(2023, 1, 31),
            date(2023, 3, 31),
            DayCount.THIRTY_360_BOND,
        )
        == 60
    )


def test_30e_360_always_adjusts_end_day_31() -> None:
    start = date(2023, 1, 15)
    end = date(2023, 3, 31)

    assert day_count(start, end, DayCount.THIRTY_E_360) == 75
    assert day_count(start, end, DayCount.THIRTY_360_BOND) == 76


def test_act_act_isda_uses_leap_year_denominator() -> None:
    start = date(2024, 2, 28)
    end = date(2024, 3, 1)

    assert year_fraction(start, end, DayCount.ACT_ACT_ISDA) == (
        Decimal(2) / Decimal(366)
    )


def test_act_act_isda_splits_at_calendar_year_boundary() -> None:
    start = date(2023, 12, 31)
    end = date(2024, 1, 2)

    expected = Decimal(1) / Decimal(365) + Decimal(1) / Decimal(366)
    assert year_fraction(start, end, DayCount.ACT_ACT_ISDA) == expected


def test_act_act_isda_full_leap_year_is_exactly_one() -> None:
    assert (
        year_fraction(
            date(2024, 1, 1),
            date(2025, 1, 1),
            DayCount.ACT_ACT_ISDA,
        )
        == Decimal(1)
    )


def test_datetime_with_time_component_is_accepted() -> None:
    start = datetime(2023, 12, 31, 18, 30)
    end = datetime(2024, 1, 2, 6, 15)

    assert day_count(start, end, DayCount.ACT_360) == 2


@pytest.mark.parametrize(
    "value",
    ["", "ACT/365A", "30/360 NASD", "ACT/ACT ICMA", None, 360],
)
def test_unknown_conventions_raise_typed_error(value: object) -> None:
    with pytest.raises(UnknownConventionError):
        DayCount.parse(value)


@pytest.mark.parametrize("value", ["2023-01-01", 20230101, None])
def test_require_date_rejects_non_date_values(value: object) -> None:
    with pytest.raises(TypeError):
        require_date(value)


def test_require_date_range_can_reject_equal_dates() -> None:
    value = date(2024, 1, 1)

    with pytest.raises(InvalidDateRangeError):
        require_date_range(value, value, allow_equal=False)


def test_require_date_normalises_datetime() -> None:
    result = require_date(datetime(2024, 2, 29, 12, 0))

    assert result == date(2024, 2, 29)
    assert type(result) is date
