"""Unit tests for analytical bond risk metrics."""

from datetime import date
from decimal import Decimal

import pytest

from bondengine.models import DayCount, Frequency
from bondengine.pricing import Compounding, FixedRateBond, price_from_yield
from bondengine.risk import RiskMetrics, risk_metrics


def zero_coupon_bond() -> FixedRateBond:
    return FixedRateBond(
        issue_date=date(2023, 1, 1),
        maturity_date=date(2024, 1, 1),
        coupon_rate=Decimal(0),
        frequency=Frequency.ANNUAL,
        day_count=DayCount.ACT_365F,
    )


def coupon_bond(
    face_value: Decimal = Decimal("100"),
) -> FixedRateBond:
    return FixedRateBond(
        issue_date=date(2022, 1, 1),
        maturity_date=date(2024, 1, 1),
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.SEMIANNUAL,
        day_count=DayCount.THIRTY_360_BOND,
        face_value=face_value,
    )


def test_zero_coupon_risk_metrics_have_closed_form() -> None:
    result = risk_metrics(
        zero_coupon_bond(), date(2023, 1, 1), Decimal("0.05")
    )
    base = Decimal("1.05")

    assert result.macaulay_duration == Decimal(1)
    assert result.modified_duration == Decimal(1) / base
    assert abs(result.convexity - Decimal(2) / (base * base)) < Decimal(
        "1e-26"
    )
    assert result.dv01 == (
        result.modified_duration
        * result.price.dirty_price
        * Decimal("0.0001")
    )


def test_continuous_zero_coupon_risk_metrics() -> None:
    result = risk_metrics(
        zero_coupon_bond(),
        date(2023, 1, 1),
        Decimal("0.05"),
        compounding=Compounding.CONTINUOUS,
    )

    assert result.macaulay_duration == Decimal(1)
    assert result.modified_duration == Decimal(1)
    assert result.convexity == Decimal(1)
    assert result.price.compounding is Compounding.CONTINUOUS


def test_coupon_bond_metrics_match_finite_differences() -> None:
    bond = coupon_bond()
    settlement = date(2022, 4, 1)
    yield_rate = Decimal("0.07")
    shift = Decimal("0.0001")

    result = risk_metrics(bond, settlement, yield_rate)
    base_price = price_from_yield(bond, settlement, yield_rate)
    up = price_from_yield(bond, settlement, yield_rate + shift)
    down = price_from_yield(bond, settlement, yield_rate - shift)

    finite_difference_duration = -(
        up.dirty_price - down.dirty_price
    ) / (
        Decimal(2) * shift * base_price.dirty_price
    )
    finite_difference_convexity = (
        up.dirty_price
        - Decimal(2) * base_price.dirty_price
        + down.dirty_price
    ) / (shift * shift * base_price.dirty_price)

    assert abs(
        result.modified_duration - finite_difference_duration
    ) < Decimal("1e-6")
    assert abs(
        result.convexity - finite_difference_convexity
    ) < Decimal("1e-6")


def test_dv01_approximates_one_basis_point_price_change() -> None:
    bond = coupon_bond()
    settlement = date(2022, 4, 1)
    yield_rate = Decimal("0.07")

    result = risk_metrics(bond, settlement, yield_rate)
    base = price_from_yield(bond, settlement, yield_rate)
    up = price_from_yield(
        bond, settlement, yield_rate + Decimal("0.0001")
    )

    assert abs((base.dirty_price - up.dirty_price) - result.dv01) < (
        Decimal("1e-5")
    )
    assert result.price_change_1bp_up == -result.dv01
    assert result.price_change_1bp_down == result.dv01


def test_risk_metrics_contain_price_result() -> None:
    result = risk_metrics(
        coupon_bond(), date(2022, 4, 1), Decimal("0.07")
    )
    direct = price_from_yield(
        coupon_bond(), date(2022, 4, 1), Decimal("0.07")
    )

    assert isinstance(result, RiskMetrics)
    assert result.price.clean_price == direct.clean_price
    assert result.price.dirty_price == direct.dirty_price
    assert result.price.yield_rate == Decimal("0.07")


def test_durations_and_convexity_are_face_value_invariant() -> None:
    small = risk_metrics(
        coupon_bond(Decimal("100")),
        date(2022, 4, 1),
        Decimal("0.07"),
    )
    large = risk_metrics(
        coupon_bond(Decimal("1000")),
        date(2022, 4, 1),
        Decimal("0.07"),
    )

    assert small.macaulay_duration == large.macaulay_duration
    assert small.modified_duration == large.modified_duration
    assert small.convexity == large.convexity
    assert large.dv01 == small.dv01 * 10


def test_float_and_string_yield_inputs() -> None:
    decimal_result = risk_metrics(
        coupon_bond(), date(2022, 4, 1), Decimal("0.07")
    )
    float_result = risk_metrics(
        coupon_bond(), date(2022, 4, 1), 0.07
    )
    string_result = risk_metrics(
        coupon_bond(), date(2022, 4, 1), "0.07"
    )

    assert float_result.macaulay_duration == decimal_result.macaulay_duration
    assert string_result.modified_duration == (
        decimal_result.modified_duration
    )


def test_higher_yield_reduces_duration_for_positive_yields() -> None:
    low = risk_metrics(
        coupon_bond(), date(2022, 4, 1), Decimal("0.03")
    )
    high = risk_metrics(
        coupon_bond(), date(2022, 4, 1), Decimal("0.10")
    )

    assert high.macaulay_duration < low.macaulay_duration
    assert high.modified_duration < low.modified_duration
    assert high.convexity < low.convexity
