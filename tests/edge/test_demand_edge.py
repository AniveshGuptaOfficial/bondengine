"""Edge-case tests for log-linear demand models."""

from decimal import Decimal

import pytest

from bondengine.demand import (
    DemandModelError,
    LogLinearDemand,
    fit_log_linear_demand,
    log_linear_elasticity,
)


def make_model() -> LogLinearDemand:
    return LogLinearDemand.from_point_elasticity(
        100, 100, Decimal("1.5")
    )


@pytest.mark.parametrize(
    ("prices", "quantities"),
    [
        ([], []),
        ([100], [100]),
    ],
)
def test_too_few_observations_are_rejected(
    prices: list[int], quantities: list[int]
) -> None:
    with pytest.raises(ValueError):
        fit_log_linear_demand(prices, quantities)


def test_mismatched_observation_lengths_are_rejected() -> None:
    with pytest.raises(ValueError):
        fit_log_linear_demand([100, 80], [100])


def test_duplicate_prices_are_rejected() -> None:
    with pytest.raises(DemandModelError):
        fit_log_linear_demand([100, 100], [100, 120])


@pytest.mark.parametrize("price", [0, -1, "NaN", "Infinity", True])
def test_invalid_fit_prices_are_rejected(price: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        fit_log_linear_demand([price, 50], [100, 120])


@pytest.mark.parametrize("quantity", [0, -1, "NaN", "Infinity", True])
def test_invalid_fit_quantities_are_rejected(quantity: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        fit_log_linear_demand([100, 50], [quantity, 120])


@pytest.mark.parametrize("price", [0, -1, "NaN", True])
def test_invalid_reference_price_is_rejected(price: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        LogLinearDemand.from_point_elasticity(price, 100, 1)


@pytest.mark.parametrize("quantity", [0, -1, "Infinity", True])
def test_invalid_reference_quantity_is_rejected(
    quantity: object,
) -> None:
    with pytest.raises((TypeError, ValueError)):
        LogLinearDemand.from_point_elasticity(100, quantity, 1)


def test_invalid_reference_elasticity_is_rejected() -> None:
    with pytest.raises(ValueError):
        LogLinearDemand.from_point_elasticity(100, 100, "NaN")


@pytest.mark.parametrize("r_squared", [Decimal("-0.1"), Decimal("1.1")])
def test_r_squared_outside_unit_interval_is_rejected(
    r_squared: Decimal,
) -> None:
    with pytest.raises(ValueError):
        LogLinearDemand(
            log_intercept=Decimal(1),
            elasticity=Decimal(1),
            r_squared=r_squared,
        )


@pytest.mark.parametrize("observations", [True, 1.5, "2"])
def test_invalid_observation_count_type_is_rejected(
    observations: object,
) -> None:
    with pytest.raises(TypeError):
        LogLinearDemand(
            log_intercept=Decimal(1),
            elasticity=Decimal(1),
            observations=observations,
        )


def test_negative_observation_count_is_rejected() -> None:
    with pytest.raises(ValueError):
        LogLinearDemand(
            log_intercept=Decimal(1),
            elasticity=Decimal(1),
            observations=-1,
        )


def test_invalid_model_parameters_are_rejected() -> None:
    with pytest.raises(ValueError):
        LogLinearDemand(
            log_intercept=Decimal("NaN"),
            elasticity=Decimal(1),
        )
    with pytest.raises(ValueError):
        LogLinearDemand(
            log_intercept=Decimal(1),
            elasticity=Decimal("Infinity"),
        )


def test_zero_quantity_has_no_inverse_price() -> None:
    with pytest.raises(ValueError):
        make_model().price(0)


def test_invalid_lookup_prices_are_rejected() -> None:
    model = make_model()

    with pytest.raises(ValueError):
        model.quantity(0)
    with pytest.raises(ValueError):
        model.log_quantity(-1)
    with pytest.raises(ValueError):
        model.revenue("NaN")
    with pytest.raises(ValueError):
        model.elasticity_at(0)


def test_negative_unit_cost_is_rejected() -> None:
    with pytest.raises(ValueError):
        make_model().profit(100, unit_cost=-1)


def test_elasticity_requires_distinct_prices() -> None:
    with pytest.raises(DemandModelError):
        log_linear_elasticity(100, 100, 100, 120)


@pytest.mark.parametrize(
    "point",
    [
        (0, 100, 100, 120),
        (100, 0, 100, 120),
        (100, 100, 0, 120),
        (100, 100, 50, 0),
    ],
)
def test_elasticity_requires_positive_inputs(
    point: tuple[int, int, int, int],
) -> None:
    with pytest.raises(ValueError):
        log_linear_elasticity(*point)


def test_from_two_points_requires_distinct_prices() -> None:
    with pytest.raises(DemandModelError):
        LogLinearDemand.from_two_points(100, 100, 100, 120)


def test_single_distinct_price_is_rejected() -> None:
    with pytest.raises(DemandModelError):
        fit_log_linear_demand(
            [100, 100, 100], [100, 120, 140]
        )


def test_extreme_log_intercept_can_raise_domain_error() -> None:
    model = LogLinearDemand(
        log_intercept=Decimal("1e100"),
        elasticity=Decimal(1),
    )

    with pytest.raises(DemandModelError):
        _ = model.scale


def test_fit_accepts_string_inputs() -> None:
    model = fit_log_linear_demand(
        ["100", "50"], ["100", "200"]
    )

    assert abs(model.elasticity - 1) < Decimal("1e-24")


def test_extreme_negative_log_intercept_raises_domain_error() -> None:
    model = LogLinearDemand(
        log_intercept=Decimal("-1e100"),
        elasticity=Decimal(1),
    )

    with pytest.raises(DemandModelError):
        model.quantity(1)
