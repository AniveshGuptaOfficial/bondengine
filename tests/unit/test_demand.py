"""Unit tests for log-linear demand models."""

from decimal import Decimal

import pytest

from bondengine.demand import (
    DemandModelError,
    LogLinearDemand,
    fit_log_linear_demand,
    log_linear_elasticity,
)


def test_elasticity_from_two_points() -> None:
    elasticity = log_linear_elasticity(
        Decimal(100),
        Decimal(100),
        Decimal(50),
        Decimal(200),
    )

    assert abs(elasticity - Decimal(1)) < Decimal("1e-26")


def test_zero_elasticity_from_constant_quantity() -> None:
    assert log_linear_elasticity(100, 100, 50, 100) == 0


def test_two_point_model_reproduces_both_observations() -> None:
    model = LogLinearDemand.from_two_points(
        100, 100, 50, 200
    )

    assert abs(model.elasticity - Decimal(1)) < Decimal("1e-24")
    assert model.observations == 2
    assert model.r_squared == 1
    assert abs(model.quantity(100) - Decimal(100)) < Decimal("1e-20")
    assert abs(model.quantity(50) - Decimal(200)) < Decimal("1e-20")
    assert abs(model.price(200) - Decimal(50)) < Decimal("1e-20")


def test_fit_recovers_known_log_linear_model() -> None:
    original = LogLinearDemand.from_point_elasticity(
        100, 100, Decimal("1.5")
    )
    prices = [50, 80, 100, 125, 200]
    quantities = [original.quantity(price) for price in prices]

    fitted = fit_log_linear_demand(prices, quantities)

    assert abs(fitted.elasticity - Decimal("1.5")) < Decimal("1e-22")
    assert abs(
        fitted.log_intercept - original.log_intercept
    ) < Decimal("1e-22")
    assert abs(fitted.r_squared - 1) < Decimal("1e-22")
    assert fitted.observations == len(prices)


def test_least_squares_fit_has_expected_statistics() -> None:
    fitted = LogLinearDemand.fit(
        [100, 80, 60, 50],
        [100, 130, 180, 220],
    )

    assert fitted.observations == 4
    assert fitted.r_squared is not None
    assert 0 <= fitted.r_squared <= 1
    assert fitted.elasticity > 0
    assert fitted.is_downward_sloping


def test_model_helpers_and_revenue() -> None:
    model = LogLinearDemand.from_point_elasticity(
        100, 100, Decimal("1.5")
    )

    assert abs(model.quantity(100) - 100) < Decimal("1e-20")
    assert abs(model.revenue(100) - 10000) < Decimal("1e-16")
    assert abs(
        model.profit(100, unit_cost=40) - 6000
    ) < Decimal("1e-16")
    assert model.elasticity_at(75) == Decimal("1.5")
    assert model.slope == -Decimal("1.5")
    assert model.scale == model.log_intercept.exp()
    assert model.price_for_quantity(150) == model.price(150)


def test_price_and_quantity_are_inverse() -> None:
    model = LogLinearDemand.from_point_elasticity(
        250, 400, Decimal("0.8")
    )
    quantity = model.quantity(175)

    assert abs(model.price(quantity) - 175) < Decimal("1e-20")


def test_zero_elasticity_has_constant_quantity() -> None:
    model = LogLinearDemand.from_point_elasticity(
        100, 250, Decimal(0)
    )

    assert model.quantity(50) == model.quantity(500) == Decimal(250)
    assert not model.is_downward_sloping
    with pytest.raises(DemandModelError):
        model.price(250)


def test_upward_sloping_demand_supports_inverse_price() -> None:
    model = LogLinearDemand.from_point_elasticity(
        100, 100, Decimal("-0.5")
    )
    quantity = model.quantity(200)

    assert quantity > 100
    assert abs(model.price(quantity) - 200) < Decimal("1e-20")
    assert model.elasticity < 0
    assert not model.is_downward_sloping


def test_perfect_fit_with_constant_quantity_has_r_squared_one() -> None:
    model = LogLinearDemand.fit([100, 80, 60], [100, 100, 100])

    assert model.elasticity == 0
    assert model.r_squared == 1


def test_model_accepts_string_and_float_inputs() -> None:
    model = LogLinearDemand(
        log_intercept="9.210340371976182736071965822",
        elasticity=1.0,
    )

    assert abs(model.quantity("100") - 100) < Decimal("1e-18")
    assert abs(model.price(100.0) - 100) < Decimal("1e-18")


def test_from_point_elasticity_preserves_reference_point() -> None:
    model = LogLinearDemand.from_point_elasticity(
        "125.5", "80.25", "2.25"
    )

    assert model.r_squared is None
    assert model.observations == 0
    assert abs(
        model.log_quantity("125.5") - Decimal("80.25").ln()
    ) < Decimal("1e-26")


def test_profit_can_be_negative_when_price_is_below_cost() -> None:
    model = LogLinearDemand.from_point_elasticity(
        100, 100, Decimal("1")
    )

    assert model.profit(50, unit_cost=80) < 0
