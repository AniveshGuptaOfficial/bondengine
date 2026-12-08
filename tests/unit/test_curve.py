"""Unit tests for zero curves, forwards, and curve-based pricing."""

from datetime import date
from decimal import Decimal

import pytest

from bondengine.curve import (
    CurveError,
    CurvePriceResult,
    InterpolationMethod,
    ZeroCurve,
    price_from_curve,
)
from bondengine.models import DayCount, Frequency
from bondengine.pricing import Compounding, FixedRateBond, price_from_yield


def make_bond() -> FixedRateBond:
    return FixedRateBond(
        issue_date=date(2022, 1, 1),
        maturity_date=date(2024, 1, 1),
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.SEMIANNUAL,
        day_count=DayCount.ACT_365F,
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Linear Zero", InterpolationMethod.LINEAR_ZERO),
        ("linear", InterpolationMethod.LINEAR_ZERO),
        ("zero", InterpolationMethod.LINEAR_ZERO),
        ("Flat Forward", InterpolationMethod.LOG_LINEAR_DISCOUNT),
        (
            "log-linear discount",
            InterpolationMethod.LOG_LINEAR_DISCOUNT,
        ),
    ],
)
def test_interpolation_method_parse(
    text: str, expected: InterpolationMethod
) -> None:
    assert InterpolationMethod.parse(text) is expected


@pytest.mark.parametrize("member", list(InterpolationMethod))
def test_interpolation_method_string(member: InterpolationMethod) -> None:
    assert str(member) == member.value
    assert InterpolationMethod.parse(member) is member


def test_linear_zero_interpolation_and_flat_extrapolation() -> None:
    curve = ZeroCurve.from_rates(
        date(2024, 1, 1),
        [(Decimal(1), Decimal("0.04")), (2, "0.05"), (5, "0.06")],
    )

    assert curve.zero_rate_at("0.5") == Decimal("0.04")
    assert curve.zero_rate_at(1) == Decimal("0.04")
    assert curve.zero_rate_at("1.5") == Decimal("0.045")
    assert curve.zero_rate_at(2) == Decimal("0.05")
    assert curve.zero_rate_at(10) == Decimal("0.06")
    assert curve.zero_rate_at(0) == Decimal("0.04")


def test_curve_points_are_sorted_and_exposed() -> None:
    curve = ZeroCurve.from_rates(
        date(2024, 1, 1),
        [(5, "0.06"), (1, "0.04"), (2, "0.05")],
    )

    assert curve.tenors == (
        Decimal(1),
        Decimal(2),
        Decimal(5),
    )
    assert curve.zero_rates == (
        Decimal("0.04"),
        Decimal("0.05"),
        Decimal("0.06"),
    )
    assert len(curve) == 3
    assert tuple(curve) == curve.points


def test_continuous_discount_factor_formula() -> None:
    curve = ZeroCurve.flat(date(2024, 1, 1), Decimal("0.05"))

    assert curve.discount_factor_at(0) == Decimal(1)
    assert curve.discount_factor_at(1) == (-Decimal("0.05")).exp()
    assert curve.discount_factor_at("2.5") == (
        -Decimal("0.125")
    ).exp()


def test_curve_tenor_and_date_lookup() -> None:
    curve = ZeroCurve.from_dated_rates(
        date(2023, 1, 1),
        [
            (date(2023, 7, 1), Decimal("0.04")),
            (date(2024, 1, 1), Decimal("0.05")),
        ],
    )

    first_tenor = Decimal(181) / Decimal(365)
    assert curve.tenors[0] == first_tenor
    assert curve.zero_rate_on(date(2023, 7, 1)) == Decimal("0.04")
    assert curve.discount_factor_on(date(2023, 7, 1)) == (
        -Decimal("0.04") * first_tenor
    ).exp()


def test_from_discount_factors_round_trip() -> None:
    curve = ZeroCurve.from_discount_factors(
        date(2024, 1, 1),
        [(1, Decimal("0.96")), (2, Decimal("0.90"))],
    )

    assert abs(curve.discount_factor_at(1) - Decimal("0.96")) < Decimal(
        "1e-26"
    )
    assert abs(curve.discount_factor_at(2) - Decimal("0.90")) < Decimal(
        "1e-26"
    )
    assert abs(
        curve.zero_rate_at(1) - (-Decimal("0.96").ln())
    ) < Decimal("1e-26")


def test_log_linear_discount_interpolation() -> None:
    curve = ZeroCurve.from_rates(
        date(2024, 1, 1),
        [(1, Decimal("0.04")), (2, Decimal("0.05"))],
        interpolation=InterpolationMethod.LOG_LINEAR_DISCOUNT,
    )

    expected_discount = (-Decimal("0.07")).exp()
    assert abs(
        curve.discount_factor_at("1.5") - expected_discount
    ) < Decimal("1e-26")
    assert abs(curve.forward_rate_at(1, 2) - Decimal("0.06")) < Decimal(
        "1e-26"
    )
    assert abs(
        curve.zero_rate_at("1.5")
        - Decimal("0.07") / Decimal("1.5")
    ) < Decimal("1e-26")


def test_flat_curve_forward_rate_equals_zero_rate() -> None:
    curve = ZeroCurve.flat(date(2024, 1, 1), Decimal("0.05"))

    assert abs(curve.forward_rate_at(1, 2) - Decimal("0.05")) < Decimal(
        "1e-26"
    )
    assert abs(
        curve.forward_rate_at("0.25", "7.5") - Decimal("0.05")
    ) < Decimal("1e-26")


def test_forward_rate_for_discrete_compounding() -> None:
    curve = ZeroCurve.from_rates(
        date(2024, 1, 1),
        [(1, Decimal("0.04")), (2, Decimal("0.05"))],
        compounding=Compounding.SEMIANNUAL,
    )

    first_discount = (Decimal(1) + Decimal("0.02")) ** -2
    second_discount = (Decimal(1) + Decimal("0.025")) ** -4
    growth = first_discount / second_discount
    expected = Decimal(2) * (growth ** (Decimal(1) / Decimal(2)) - 1)

    assert abs(curve.forward_rate_at(1, 2) - expected) < Decimal("1e-26")


def test_forward_discount_factor_between_tenors_and_dates() -> None:
    curve = ZeroCurve.from_rates(
        date(2025, 1, 1),
        [(1, Decimal("0.04")), (2, Decimal("0.05"))],
    )

    expected = curve.discount_factor_at(2) / curve.discount_factor_at(1)
    assert curve.forward_discount_factor_at(1, 2) == expected
    assert curve.forward_discount_factor_at("1.5", "1.5") == Decimal(1)
    assert curve.forward_discount_factor_on(
        date(2026, 1, 1), date(2027, 1, 1)
    ) == expected


def test_curve_price_matches_flat_continuous_yield() -> None:
    bond = make_bond()
    settlement = date(2022, 4, 1)
    curve = ZeroCurve.flat(settlement, Decimal("0.07"))

    curve_price = price_from_curve(bond, settlement, curve)
    yield_price = price_from_yield(
        bond,
        settlement,
        Decimal("0.07"),
        compounding=Compounding.CONTINUOUS,
    )

    assert abs(curve_price.clean_price - yield_price.clean_price) < (
        Decimal("1e-24")
    )
    assert abs(curve_price.dirty_price - yield_price.dirty_price) < (
        Decimal("1e-24")
    )
    assert curve_price.accrued_interest == yield_price.accrued_interest


def test_curve_price_matches_flat_discrete_yield() -> None:
    bond = make_bond()
    settlement = date(2022, 4, 1)
    curve = ZeroCurve.flat(
        settlement,
        Decimal("0.05"),
        compounding=Compounding.SEMIANNUAL,
    )

    curve_price = price_from_curve(bond, settlement, curve)
    yield_price = price_from_yield(
        bond,
        settlement,
        Decimal("0.05"),
        compounding=Compounding.SEMIANNUAL,
    )

    assert abs(curve_price.dirty_price - yield_price.dirty_price) < (
        Decimal("1e-24")
    )


def test_curve_with_earlier_reference_date_rolls_to_settlement() -> None:
    bond = make_bond()
    settlement = date(2022, 4, 1)
    early_curve = ZeroCurve.flat(date(2022, 1, 1), Decimal("0.07"))
    settlement_curve = ZeroCurve.flat(settlement, Decimal("0.07"))

    early_price = price_from_curve(bond, settlement, early_curve)
    settlement_price = price_from_curve(bond, settlement, settlement_curve)

    assert abs(
        early_price.dirty_price - settlement_price.dirty_price
    ) < Decimal("1e-24")


def test_curve_price_result_components_and_per_100_values() -> None:
    bond = make_bond()
    settlement = date(2022, 4, 1)
    result = price_from_curve(
        bond,
        settlement,
        ZeroCurve.from_rates(
            settlement,
            [(1, "0.04"), (2, "0.05"), (3, "0.055")],
        ),
    )

    assert isinstance(result, CurvePriceResult)
    assert abs(
        result.clean_price
        + result.accrued_interest
        - result.dirty_price
    ) <= Decimal("1e-24")
    assert (
        result.present_value_coupons
        + result.present_value_principal
        == result.dirty_price
    )
    assert result.price == result.clean_price
    assert result.clean_price_per_100 == (
        result.clean_price / result.face_value * 100
    )
    assert result.cash_flows


def test_zero_coupon_curve_price() -> None:
    bond = FixedRateBond(
        issue_date=date(2023, 1, 1),
        maturity_date=date(2024, 1, 1),
        coupon_rate=Decimal(0),
        frequency=Frequency.ANNUAL,
        day_count=DayCount.ACT_365F,
    )
    settlement = date(2023, 1, 1)
    result = price_from_curve(
        bond,
        settlement,
        ZeroCurve.flat(settlement, Decimal("0.05")),
    )

    expected = Decimal(100) * (-Decimal("0.05")).exp()
    assert abs(result.clean_price - expected) < Decimal("1e-24")
    assert result.accrued_interest == 0


def test_negative_continuous_rates_produce_discounts_above_one() -> None:
    curve = ZeroCurve.flat(date(2024, 1, 1), Decimal("-0.01"))

    assert curve.discount_factor_at(1) > 1
    assert curve.forward_rate_at(1, 2) < 0


def test_flat_curve_constructor_accepts_string_rate() -> None:
    curve = ZeroCurve.flat(date(2024, 1, 1), "0.0525")

    assert curve.zero_rate_at(10) == Decimal("0.0525")
    assert len(curve) == 1


def test_curve_error_is_domain_error() -> None:
    with pytest.raises(CurveError):
        ZeroCurve.from_rates(date(2024, 1, 1), [])


def test_price_from_curve_with_spread_matches_shifted_continuous_curve() -> None:
    bond = make_bond()
    settlement = date(2022, 4, 1)
    base_curve = ZeroCurve.from_rates(
        date(2022, 1, 1),
        [(1, "0.04"), (2, "0.05"), (3, "0.055")],
    )
    spread = Decimal("0.015")
    shifted_curve = ZeroCurve.from_rates(
        date(2022, 1, 1),
        [(1, "0.055"), (2, "0.065"), (3, "0.070")],
    )

    spread_result = price_from_curve(bond, settlement, base_curve, spread=spread)
    shifted_result = price_from_curve(bond, settlement, shifted_curve)

    assert spread_result.spread == spread
    assert abs(
        spread_result.clean_price - shifted_result.clean_price
    ) < Decimal("1e-24")
    assert abs(
        spread_result.dirty_price - shifted_result.dirty_price
    ) < Decimal("1e-24")
    assert spread_result.accrued_interest == shifted_result.accrued_interest


def test_price_from_curve_zero_spread_matches_default() -> None:
    bond = make_bond()
    settlement = date(2022, 4, 1)
    curve = ZeroCurve.flat(date(2022, 1, 1), Decimal("0.05"))

    default_result = price_from_curve(bond, settlement, curve)
    zero_spread_result = price_from_curve(
        bond, settlement, curve, spread=Decimal(0)
    )

    assert zero_spread_result == default_result
