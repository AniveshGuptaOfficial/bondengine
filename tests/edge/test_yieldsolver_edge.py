"""Edge-case tests for yield solving."""

from datetime import date
from decimal import Decimal

import pytest

from bondengine.models import DayCount, Frequency
from bondengine.pricing import Compounding, FixedRateBond, price_from_yield
from bondengine.validation import InvalidDateRangeError, UnknownConventionError
from bondengine.yieldsolver import (
    PriceType,
    YieldSolverError,
    yield_from_price,
)


def make_bond() -> FixedRateBond:
    return FixedRateBond(
        issue_date=date(2022, 1, 1),
        maturity_date=date(2024, 1, 1),
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.SEMIANNUAL,
        day_count=DayCount.THIRTY_360_BOND,
    )


@pytest.mark.parametrize("price", [Decimal(0), Decimal("-1")])
def test_price_must_be_positive(price: Decimal) -> None:
    with pytest.raises(ValueError):
        yield_from_price(make_bond(), date(2022, 1, 1), price)


@pytest.mark.parametrize("price", [Decimal("NaN"), "not-a-price"])
def test_price_must_be_a_valid_decimal(price: object) -> None:
    with pytest.raises(ValueError):
        yield_from_price(make_bond(), date(2022, 1, 1), price)


@pytest.mark.parametrize("price_type", ["Mid", "", None, 1])
def test_invalid_price_type_is_rejected(price_type: object) -> None:
    with pytest.raises(ValueError):
        yield_from_price(
            make_bond(),
            date(2022, 1, 1),
            Decimal(100),
            price_type=price_type,
        )


@pytest.mark.parametrize("tolerance", [Decimal("-1e-18"), "-0.1"])
def test_negative_tolerance_is_rejected(tolerance: object) -> None:
    with pytest.raises(ValueError):
        yield_from_price(
            make_bond(),
            date(2022, 1, 1),
            Decimal(100),
            relative_tolerance=tolerance,
        )


@pytest.mark.parametrize("max_iterations", [True, 0, -1, 1.5])
def test_invalid_iteration_limits_are_rejected(
    max_iterations: object,
) -> None:
    with pytest.raises((TypeError, ValueError)):
        yield_from_price(
            make_bond(),
            date(2022, 1, 1),
            Decimal(100),
            max_iterations=max_iterations,
        )


def test_non_convergence_raises_typed_error() -> None:
    with pytest.raises(YieldSolverError):
        yield_from_price(
            make_bond(),
            date(2022, 4, 1),
            Decimal("96.50"),
            max_iterations=1,
        )


def test_initial_guess_outside_compounding_domain_is_rejected() -> None:
    with pytest.raises(ValueError):
        yield_from_price(
            make_bond(),
            date(2022, 1, 1),
            Decimal(100),
            initial_guess=Decimal("-2"),
        )


def test_initial_guess_just_above_domain_is_accepted() -> None:
    result = yield_from_price(
        make_bond(),
        date(2022, 4, 1),
        Decimal("98"),
        initial_guess=Decimal("-1.999"),
    )

    assert result.price.clean_price > 0


def test_settlement_outside_bond_is_rejected() -> None:
    with pytest.raises(InvalidDateRangeError):
        yield_from_price(
            make_bond(), date(2024, 1, 1), Decimal(100)
        )


def test_unknown_compounding_is_rejected() -> None:
    with pytest.raises(UnknownConventionError):
        yield_from_price(
            make_bond(),
            date(2022, 1, 1),
            Decimal(100),
            compounding="Simple",
        )


def test_explicit_annual_compounding_round_trip() -> None:
    bond = make_bond()
    settlement = date(2022, 4, 1)
    target = price_from_yield(
        bond,
        settlement,
        Decimal("0.065"),
        compounding=Compounding.ANNUAL,
    ).clean_price

    result = yield_from_price(
        bond,
        settlement,
        target,
        compounding=Compounding.ANNUAL,
    )

    assert abs(result.yield_rate - Decimal("0.065")) < Decimal("1e-18")


def test_high_price_requires_negative_yield() -> None:
    result = yield_from_price(
        make_bond(), date(2022, 1, 1), Decimal(150)
    )

    assert result.yield_rate < 0
    assert abs(result.price.clean_price - Decimal(150)) < Decimal(
        "1e-14"
    )


def test_very_low_price_requires_high_yield() -> None:
    result = yield_from_price(
        make_bond(), date(2022, 1, 1), Decimal(1)
    )

    assert result.yield_rate > Decimal(1)
    assert abs(result.price.clean_price - Decimal(1)) < Decimal(
        "1e-14"
    )


def test_price_type_member_is_accepted() -> None:
    target = price_from_yield(
        make_bond(), date(2022, 1, 1), Decimal("0.06")
    ).dirty_price

    result = yield_from_price(
        make_bond(),
        date(2022, 1, 1),
        target,
        price_type=PriceType.DIRTY,
    )

    assert abs(result.yield_rate - Decimal("0.06")) < Decimal("1e-18")
