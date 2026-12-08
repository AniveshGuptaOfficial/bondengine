"""Edge-case tests for zero curves and curve-based pricing."""

from datetime import date
from decimal import Decimal

import pytest

from bondengine.curve import (
    CurveError,
    CurvePoint,
    InterpolationMethod,
    ZeroCurve,
    price_from_curve,
)
from bondengine.models import DayCount, Frequency
from bondengine.pricing import Compounding, FixedRateBond
from bondengine.validation import (
    InvalidDateRangeError,
    UnknownConventionError,
)


def make_bond() -> FixedRateBond:
    return FixedRateBond(
        issue_date=date(2022, 1, 1),
        maturity_date=date(2024, 1, 1),
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.SEMIANNUAL,
        day_count=DayCount.ACT_365F,
    )


def test_empty_curve_is_rejected() -> None:
    with pytest.raises(CurveError):
        ZeroCurve.from_rates(date(2024, 1, 1), [])


@pytest.mark.parametrize("tenor", [Decimal(0), Decimal("-1")])
def test_nonpositive_tenor_is_rejected(tenor: Decimal) -> None:
    with pytest.raises(CurveError):
        CurvePoint(tenor, Decimal("0.05"))


@pytest.mark.parametrize("rate", [Decimal("NaN"), "Infinity", "-Infinity"])
def test_nonfinite_rate_is_rejected(rate: object) -> None:
    with pytest.raises(ValueError):
        CurvePoint(Decimal(1), rate)


def test_duplicate_tenors_are_rejected() -> None:
    with pytest.raises(CurveError):
        ZeroCurve.from_rates(
            date(2024, 1, 1),
            [(1, "0.04"), (1, "0.05")],
        )


def test_invalid_point_shape_is_rejected() -> None:
    with pytest.raises(TypeError):
        ZeroCurve(
            reference_date=date(2024, 1, 1),
            points=[("1", "0.04", "extra")],  # type: ignore[list-item]
        )


def test_unknown_interpolation_is_rejected() -> None:
    with pytest.raises(UnknownConventionError):
        ZeroCurve.from_rates(
            date(2024, 1, 1),
            [(1, "0.04")],
            interpolation="Cubic",
        )


def test_unknown_compounding_is_rejected() -> None:
    with pytest.raises(UnknownConventionError):
        ZeroCurve.from_rates(
            date(2024, 1, 1),
            [(1, "0.04")],
            compounding="Simple",
        )


def test_unknown_day_count_is_rejected() -> None:
    with pytest.raises(UnknownConventionError):
        ZeroCurve.from_rates(
            date(2024, 1, 1),
            [(1, "0.04")],
            day_count="Bogus/365",
        )


def test_discrete_rate_outside_domain_is_rejected() -> None:
    with pytest.raises(CurveError):
        ZeroCurve.from_rates(
            date(2024, 1, 1),
            [(1, "-2")],
            compounding=Compounding.SEMIANNUAL,
        )


def test_date_before_reference_is_rejected() -> None:
    curve = ZeroCurve.flat(date(2024, 1, 1), "0.05")

    with pytest.raises(InvalidDateRangeError):
        curve.tenor_on(date(2023, 12, 31))
    with pytest.raises(InvalidDateRangeError):
        curve.zero_rate_on(date(2023, 12, 31))
    with pytest.raises(InvalidDateRangeError):
        curve.discount_factor_on(date(2023, 12, 31))


def test_reference_date_itself_is_valid() -> None:
    curve = ZeroCurve.flat(date(2024, 1, 1), "0.05")

    assert curve.tenor_on(date(2024, 1, 1)) == 0
    assert curve.discount_factor_on(date(2024, 1, 1)) == 1
    assert curve.zero_rate_on(date(2024, 1, 1)) == Decimal("0.05")


def test_dated_curve_rejects_reference_or_earlier_dates() -> None:
    with pytest.raises(InvalidDateRangeError):
        ZeroCurve.from_dated_rates(
            date(2024, 1, 1),
            [(date(2023, 12, 31), "0.04")],
        )
    with pytest.raises(CurveError):
        ZeroCurve.from_dated_rates(
            date(2024, 1, 1),
            [(date(2024, 1, 1), "0.04")],
        )


@pytest.mark.parametrize("tenor", [Decimal("-1"), -0.1])
def test_negative_lookup_tenor_is_rejected(tenor: object) -> None:
    curve = ZeroCurve.flat(date(2024, 1, 1), "0.05")

    with pytest.raises(ValueError):
        curve.zero_rate_at(tenor)
    with pytest.raises(ValueError):
        curve.discount_factor_at(tenor)


def test_invalid_forward_intervals_are_rejected() -> None:
    curve = ZeroCurve.flat(date(2024, 1, 1), "0.05")

    with pytest.raises(ValueError):
        curve.forward_rate_at(1, 1)
    with pytest.raises(ValueError):
        curve.forward_rate_at(2, 1)
    with pytest.raises(ValueError):
        curve.forward_discount_factor_at(2, 1)
    with pytest.raises(InvalidDateRangeError):
        curve.forward_rate_on(date(2025, 1, 1), date(2025, 1, 1))
    with pytest.raises(InvalidDateRangeError):
        curve.forward_discount_factor_on(
            date(2025, 1, 1), date(2024, 1, 1)
        )


@pytest.mark.parametrize(
    "discount_factor", [Decimal(0), Decimal("-0.5")]
)
def test_invalid_discount_factor_input_is_rejected(
    discount_factor: Decimal,
) -> None:
    with pytest.raises(CurveError):
        ZeroCurve.from_discount_factors(
            date(2024, 1, 1),
            [(1, discount_factor)],
        )


def test_discount_factor_zero_tenor_is_rejected() -> None:
    with pytest.raises(CurveError):
        ZeroCurve.from_discount_factors(
            date(2024, 1, 1),
            [(0, "0.95")],
        )


def test_log_linear_curve_supports_zero_tenor_lookup() -> None:
    curve = ZeroCurve.from_rates(
        date(2024, 1, 1),
        [(1, "0.04"), (2, "0.05")],
        interpolation=InterpolationMethod.LOG_LINEAR_DISCOUNT,
    )

    assert curve.zero_rate_at(0) == Decimal("0.04")
    assert curve.discount_factor_at(0) == 1


def test_price_with_curve_reference_after_settlement_is_rejected() -> None:
    bond = make_bond()
    curve = ZeroCurve.flat(date(2022, 4, 2), "0.05")

    with pytest.raises(InvalidDateRangeError):
        price_from_curve(bond, date(2022, 4, 1), curve)


@pytest.mark.parametrize(
    "settlement",
    [date(2021, 12, 31), date(2024, 1, 1), date(2024, 1, 2)],
)
def test_price_with_invalid_settlement_is_rejected(
    settlement: date,
) -> None:
    curve = ZeroCurve.flat(settlement, "0.05")

    with pytest.raises(InvalidDateRangeError):
        price_from_curve(make_bond(), settlement, curve)


def test_price_from_curve_requires_curve_instance() -> None:
    with pytest.raises(TypeError):
        price_from_curve(
            make_bond(),
            date(2022, 4, 1),
            {"zero_rate": "0.05"},  # type: ignore[arg-type]
        )


def test_pair_inputs_are_accepted_directly() -> None:
    curve = ZeroCurve(
        reference_date=date(2024, 1, 1),
        points=[(1, "0.04"), (2, "0.05")],
    )

    assert len(curve) == 2
    assert curve.zero_rate_at("1.5") == Decimal("0.045")


def test_one_point_curve_is_valid() -> None:
    curve = ZeroCurve.from_rates(
        date(2024, 1, 1), [(5, "0.06")]
    )

    assert curve.zero_rate_at(1) == Decimal("0.06")
    assert curve.zero_rate_at(30) == Decimal("0.06")


@pytest.mark.parametrize("value", [None, 1, object()])
def test_interpolation_parse_rejects_non_strings(value: object) -> None:
    with pytest.raises(UnknownConventionError):
        InterpolationMethod.parse(value)


def test_discrete_discount_factor_curve_round_trip() -> None:
    curve = ZeroCurve.from_discount_factors(
        date(2024, 1, 1),
        [(1, "0.95")],
        compounding=Compounding.SEMIANNUAL,
    )

    expected_rate = Decimal(2) * (
        Decimal("0.95") ** (-Decimal(1) / Decimal(2)) - Decimal(1)
    )
    assert abs(curve.zero_rate_at(1) - expected_rate) < Decimal("1e-26")


def test_forward_tenors_must_be_nonnegative() -> None:
    curve = ZeroCurve.flat(date(2024, 1, 1), "0.05")

    with pytest.raises(ValueError):
        curve.forward_discount_factor_at(-1, 1)
    with pytest.raises(ValueError):
        curve.forward_rate_at(-1, 1)


def test_equal_forward_dates_have_unit_discount_factor() -> None:
    curve = ZeroCurve.flat(date(2024, 1, 1), "0.05")

    assert curve.forward_discount_factor_on(
        date(2025, 1, 1), date(2025, 1, 1)
    ) == Decimal(1)


def test_curve_price_per_100_properties() -> None:
    bond = FixedRateBond(
        issue_date=date(2022, 1, 1),
        maturity_date=date(2024, 1, 1),
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.SEMIANNUAL,
        day_count=DayCount.ACT_365F,
        face_value=Decimal("50"),
    )
    curve = ZeroCurve.flat(date(2022, 1, 1), "0.05")
    result = price_from_curve(bond, date(2022, 1, 1), curve)

    assert result.price == result.clean_price
    assert result.clean_price_per_100 == (
        result.clean_price / Decimal(50) * Decimal(100)
    )
    assert result.dirty_price_per_100 == (
        result.dirty_price / Decimal(50) * Decimal(100)
    )
    assert result.accrued_interest_per_100 == (
        result.accrued_interest / Decimal(50) * Decimal(100)
    )


@pytest.mark.parametrize(
    "bad_spread",
    ["nan", "inf", "-inf", True, "not-a-number", None],
)
def test_price_from_curve_rejects_invalid_spread(bad_spread: object) -> None:
    bond = make_bond()
    curve = ZeroCurve.flat(date(2022, 1, 1), "0.05")

    with pytest.raises((TypeError, ValueError)):
        price_from_curve(
            bond, date(2022, 4, 1), curve, spread=bad_spread  # type: ignore[arg-type]
        )


def test_price_from_curve_rejects_overflowing_negative_spread() -> None:
    bond = make_bond()
    curve = ZeroCurve.flat(date(2022, 1, 1), "0.05")

    with pytest.raises(CurveError):
        price_from_curve(bond, date(2022, 4, 1), curve, spread="-1e12")

