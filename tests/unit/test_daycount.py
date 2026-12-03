"""Unit tests for day-count conventions and convention parsing."""

from datetime import date, datetime
from decimal import Decimal

import pytest

from bondengine.daycount import day_count, year_fraction, year_fraction_float
from bondengine.models import DayCount

ACTUAL_CONVENTIONS = (
    DayCount.ACT_360,
    DayCount.ACT_365F,
    DayCount.ACT_ACT_ISDA,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("30/360 Bond Basis", DayCount.THIRTY_360_BOND),
        ("30/360", DayCount.THIRTY_360_BOND),
        ("  bond basis  ", DayCount.THIRTY_360_BOND),
        ("30E/360", DayCount.THIRTY_E_360),
        ("European 30/360", DayCount.THIRTY_E_360),
        ("ACT/360", DayCount.ACT_360),
        ("act / 360", DayCount.ACT_360),
        ("ACT/365F", DayCount.ACT_365F),
        ("ACT/365", DayCount.ACT_365F),
        ("ACT/ACT ISDA", DayCount.ACT_ACT_ISDA),
        ("ACT/ACT (ISDA)", DayCount.ACT_ACT_ISDA),
    ],
)
def test_parse_accepts_canonical_names_and_aliases(
    text: str, expected: DayCount
) -> None:
    assert DayCount.parse(text) is expected


@pytest.mark.parametrize("member", list(DayCount))
def test_parse_returns_member_unchanged(member: DayCount) -> None:
    assert DayCount.parse(member) is member


@pytest.mark.parametrize("member", list(DayCount))
def test_string_representation_is_canonical(member: DayCount) -> None:
    assert str(member) == member.value


def test_hand_worked_30_360_example() -> None:
    start = date(2023, 1, 31)
    end = date(2023, 3, 31)

    assert day_count(start, end, DayCount.THIRTY_360_BOND) == 60
    assert year_fraction(start, end, DayCount.THIRTY_360_BOND) == (
        Decimal(60) / Decimal(360)
    )


@pytest.mark.parametrize("convention", ACTUAL_CONVENTIONS)
def test_hand_worked_actual_day_count(convention: DayCount) -> None:
    start = date(2023, 1, 31)
    end = date(2023, 3, 31)

    assert day_count(start, end, convention) == 59


@pytest.mark.parametrize(
    ("convention", "basis"),
    [
        (DayCount.ACT_360, 360),
        (DayCount.ACT_365F, 365),
        (DayCount.ACT_ACT_ISDA, 365),
    ],
)
def test_actual_year_fraction_uses_expected_basis(
    convention: DayCount, basis: int
) -> None:
    start = date(2023, 1, 1)
    end = date(2023, 1, 2)

    assert year_fraction(start, end, convention) == (
        Decimal(1) / Decimal(basis)
    )


def test_30_360_full_coupon_year_is_exactly_one() -> None:
    start = date(2023, 1, 31)
    end = date(2024, 1, 31)

    assert day_count(start, end, DayCount.THIRTY_360_BOND) == 360
    assert year_fraction(start, end, DayCount.THIRTY_360_BOND) == Decimal(1)


@pytest.mark.parametrize(
    ("year", "expected_days"),
    [(2023, 365), (2024, 366)],
)
def test_act_act_isda_full_calendar_year_is_exactly_one(
    year: int, expected_days: int
) -> None:
    start = date(year, 1, 1)
    end = date(year + 1, 1, 1)

    assert day_count(start, end, DayCount.ACT_ACT_ISDA) == expected_days
    assert year_fraction(start, end, DayCount.ACT_ACT_ISDA) == Decimal(1)


def test_float_year_fraction_matches_decimal_path() -> None:
    start = date(2023, 1, 31)
    end = date(2023, 3, 31)

    decimal_value = year_fraction(start, end, DayCount.ACT_360)
    float_value = year_fraction_float(start, end, DayCount.ACT_360)

    assert float_value == pytest.approx(float(decimal_value))


def test_datetime_inputs_are_normalised_to_dates() -> None:
    start = datetime(2023, 1, 31, 23, 59, 59, 999999)
    end = datetime(2023, 3, 31, 0, 0, 0, 1)

    assert day_count(start, end, DayCount.ACT_360) == 59
