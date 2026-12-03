"""Unit tests for yield solving."""

from datetime import date
from decimal import Decimal

import pytest

from bondengine.models import DayCount, Frequency
from bondengine.pricing import Compounding, FixedRateBond, price_from_yield
from bondengine.yieldsolver import (
    PriceType,
    YieldResult,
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


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Clean", PriceType.CLEAN),
        ("clean", PriceType.CLEAN),
        ("Dirty", PriceType.DIRTY),
        ("dirty", PriceType.DIRTY),
    ],
)
def test_price_type_parse(text: str, expected: PriceType) -> None:
    assert PriceType.parse(text) is expected


@pytest.mark.parametrize("member", list(PriceType))
def test_price_type_string(member: PriceType) -> None:
    assert str(member) == member.value
    assert PriceType.parse(member) is member


def test_solve_yield_from_mid_period_clean_price() -> None:
    bond = make_bond()
    settlement = date(2022, 4, 1)
    target = price_from_yield(
        bond, settlement, Decimal("0.07")
    ).clean_price

    result = yield_from_price(bond, settlement, target)

    assert isinstance(result, YieldResult)
    assert abs(result.yield_rate - Decimal("0.07")) < Decimal("1e-20")
    assert result.iterations <= 20
    assert result.price_type is PriceType.CLEAN
    assert result.converged
    assert result.price.yield_rate == result.yield_rate


def test_solve_yield_from_mid_period_dirty_price() -> None:
    bond = make_bond()
    settlement = date(2022, 4, 1)
    target = price_from_yield(
        bond, settlement, Decimal("0.07")
    ).dirty_price

    result = yield_from_price(
        bond, settlement, target, price_type=PriceType.DIRTY
    )

    assert abs(result.yield_rate - Decimal("0.07")) < Decimal("1e-20")
    assert result.price_type is PriceType.DIRTY


def test_solve_yield_from_par_price() -> None:
    result = yield_from_price(
        make_bond(), date(2022, 1, 1), Decimal(100)
    )

    assert result.yield_rate == Decimal("0.05")
    assert result.iterations == 0
    assert result.price_residual == Decimal(0)


def test_continuous_yield_round_trip() -> None:
    bond = make_bond()
    settlement = date(2022, 4, 1)
    target = price_from_yield(
        bond,
        settlement,
        Decimal("0.07"),
        compounding=Compounding.CONTINUOUS,
    ).clean_price

    result = yield_from_price(
        bond,
        settlement,
        target,
        compounding=Compounding.CONTINUOUS,
    )

    assert abs(result.yield_rate - Decimal("0.07")) < Decimal("1e-20")
    assert result.price.compounding is Compounding.CONTINUOUS


def test_initial_guess_far_from_root_still_converges() -> None:
    bond = make_bond()
    settlement = date(2022, 1, 1)
    target = price_from_yield(
        bond, settlement, Decimal("0.07")
    ).clean_price

    result = yield_from_price(
        bond,
        settlement,
        target,
        initial_guess=Decimal("0.50"),
    )

    assert abs(result.yield_rate - Decimal("0.07")) < Decimal("1e-20")
    assert result.iterations <= 20


def test_zero_coupon_yield() -> None:
    bond = FixedRateBond(
        issue_date=date(2023, 1, 1),
        maturity_date=date(2024, 1, 1),
        coupon_rate=Decimal(0),
        frequency=Frequency.ANNUAL,
        day_count=DayCount.ACT_365F,
    )

    result = yield_from_price(
        bond, date(2023, 1, 1), Decimal("90")
    )

    expected = Decimal(100) / Decimal(90) - Decimal(1)
    assert abs(result.yield_rate - expected) < Decimal("1e-18")


def test_negative_yield_is_supported() -> None:
    bond = make_bond()
    settlement = date(2022, 1, 1)
    target = price_from_yield(
        bond, settlement, Decimal("-0.01")
    ).clean_price

    result = yield_from_price(bond, settlement, target)

    assert abs(result.yield_rate - Decimal("-0.01")) < Decimal("1e-20")
    assert result.yield_rate < 0


def test_high_yield_is_supported() -> None:
    bond = make_bond()
    settlement = date(2022, 1, 1)
    target = price_from_yield(
        bond, settlement, Decimal("0.30")
    ).clean_price

    result = yield_from_price(bond, settlement, target)

    assert abs(result.yield_rate - Decimal("0.30")) < Decimal("1e-18")


def test_result_exposes_range_and_residual() -> None:
    bond = make_bond()
    settlement = date(2022, 4, 1)
    target = Decimal("96.50")

    result = yield_from_price(
        bond,
        settlement,
        target,
        relative_tolerance=Decimal("1e-16"),
        absolute_tolerance=Decimal("1e-20"),
    )

    assert result.target_price == target
    assert result.price.clean_price == pytest.approx(
        target, abs=Decimal("1e-14")
    )
    assert abs(result.price_residual) <= Decimal("1e-14")

    repriced = price_from_yield(
        bond, settlement, result.yield_rate
    )
    assert repriced.clean_price == result.price.clean_price
