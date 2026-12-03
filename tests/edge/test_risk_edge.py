"""Edge-case tests for analytical bond risk metrics."""

from datetime import date
from decimal import Decimal

import pytest

from bondengine.models import DayCount, Frequency
from bondengine.pricing import Compounding, FixedRateBond
from bondengine.risk import risk_metrics
from bondengine.validation import InvalidDateRangeError, UnknownConventionError


def make_bond(**overrides: object) -> FixedRateBond:
    values = {
        "issue_date": date(2022, 1, 1),
        "maturity_date": date(2024, 1, 1),
        "coupon_rate": Decimal("0.05"),
        "frequency": Frequency.SEMIANNUAL,
        "day_count": DayCount.THIRTY_360_BOND,
    }
    values.update(overrides)
    return FixedRateBond(**values)


@pytest.mark.parametrize(
    "settlement",
    [date(2021, 12, 31), date(2024, 1, 1), date(2024, 1, 2)],
)
def test_invalid_settlement_is_rejected(settlement: date) -> None:
    with pytest.raises(InvalidDateRangeError):
        risk_metrics(make_bond(), settlement, Decimal("0.05"))


def test_yield_outside_compounding_domain_is_rejected() -> None:
    with pytest.raises(ValueError):
        risk_metrics(
            make_bond(), date(2022, 1, 1), Decimal("-2")
        )


def test_unknown_compounding_is_rejected() -> None:
    with pytest.raises(UnknownConventionError):
        risk_metrics(
            make_bond(),
            date(2022, 1, 1),
            Decimal("0.05"),
            compounding="Simple",
        )


def test_negative_yield_produces_valid_positive_risk_measures() -> None:
    result = risk_metrics(
        make_bond(), date(2022, 4, 1), Decimal("-0.01")
    )

    assert result.macaulay_duration > 0
    assert result.modified_duration > result.macaulay_duration
    assert result.convexity > 0
    assert result.dv01 > 0


def test_one_day_bond_risk() -> None:
    bond = FixedRateBond(
        issue_date=date(2024, 1, 1),
        maturity_date=date(2024, 1, 2),
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.ANNUAL,
        day_count=DayCount.THIRTY_360_BOND,
    )

    result = risk_metrics(
        bond, date(2024, 1, 1), Decimal("0.05")
    )

    assert result.macaulay_duration == Decimal(1) / Decimal(360)
    assert result.convexity > 0
    assert result.dv01 > 0


def test_zero_coupon_negative_yield_risk() -> None:
    bond = FixedRateBond(
        issue_date=date(2023, 1, 1),
        maturity_date=date(2024, 1, 1),
        coupon_rate=Decimal(0),
        frequency=Frequency.ANNUAL,
        day_count=DayCount.ACT_365F,
    )

    result = risk_metrics(
        bond, date(2023, 1, 1), Decimal("-0.02")
    )

    assert result.macaulay_duration == Decimal(1)
    assert result.modified_duration > Decimal(1)
    assert result.convexity > 0


def test_explicit_annual_compounding() -> None:
    result = risk_metrics(
        make_bond(),
        date(2022, 4, 1),
        Decimal("0.05"),
        compounding=Compounding.ANNUAL,
    )

    assert result.price.compounding is Compounding.ANNUAL
    assert result.modified_duration == (
        result.macaulay_duration
        / (Decimal(1) + Decimal("0.05"))
    )


def test_very_high_yield_has_small_positive_dv01() -> None:
    result = risk_metrics(
        make_bond(), date(2022, 1, 1), Decimal("5")
    )

    assert result.dv01 > 0
    assert result.modified_duration > 0
    assert result.convexity > 0
