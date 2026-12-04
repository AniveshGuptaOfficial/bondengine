"""Property-based invariants for log-linear demand models."""

from decimal import Decimal, localcontext

from hypothesis import assume, given, settings, strategies as st

from bondengine.demand import (
    LogLinearDemand,
    fit_log_linear_demand,
    log_linear_elasticity,
)

PRICE_STRATEGY = st.decimals(
    min_value=Decimal("0.01"),
    max_value=Decimal("1000"),
    places=4,
)
QUANTITY_STRATEGY = st.decimals(
    min_value=Decimal("0.01"),
    max_value=Decimal("10000"),
    places=4,
)
POSITIVE_ELASTICITY_STRATEGY = st.decimals(
    min_value=Decimal("0.1"),
    max_value=Decimal("3"),
    places=4,
)
ELASTICITY_STRATEGY = st.decimals(
    min_value=Decimal("-2"),
    max_value=Decimal("3"),
    places=4,
)


@given(
    reference_price=PRICE_STRATEGY,
    reference_quantity=QUANTITY_STRATEGY,
    elasticity=ELASTICITY_STRATEGY,
    first_price=PRICE_STRATEGY,
    second_price=PRICE_STRATEGY,
)
@settings(max_examples=120, deadline=None)
def test_log_quantity_changes_at_constant_elasticity(
    reference_price: Decimal,
    reference_quantity: Decimal,
    elasticity: Decimal,
    first_price: Decimal,
    second_price: Decimal,
) -> None:
    assume(first_price != second_price)
    model = LogLinearDemand.from_point_elasticity(
        reference_price,
        reference_quantity,
        elasticity,
    )

    with localcontext() as context:
        context.prec = 28
        log_quantity_change = (
            model.log_quantity(second_price)
            - model.log_quantity(first_price)
        )
        log_price_change = second_price.ln() - first_price.ln()
        assert abs(
            log_quantity_change
            + elasticity * log_price_change
        ) <= Decimal("1e-22")


@given(
    reference_price=PRICE_STRATEGY,
    reference_quantity=QUANTITY_STRATEGY,
    elasticity=POSITIVE_ELASTICITY_STRATEGY,
    price=PRICE_STRATEGY,
)
@settings(max_examples=120, deadline=None)
def test_quantity_and_price_are_inverse(
    reference_price: Decimal,
    reference_quantity: Decimal,
    elasticity: Decimal,
    price: Decimal,
) -> None:
    model = LogLinearDemand.from_point_elasticity(
        reference_price,
        reference_quantity,
        elasticity,
    )

    quantity = model.quantity(price)
    recovered_price = model.price(quantity)

    assert abs(recovered_price / price - 1) <= Decimal("1e-20")


@given(
    reference_price=PRICE_STRATEGY,
    reference_quantity=QUANTITY_STRATEGY,
    elasticity=POSITIVE_ELASTICITY_STRATEGY,
)
@settings(max_examples=100, deadline=None)
def test_fit_recovers_exact_log_linear_data(
    reference_price: Decimal,
    reference_quantity: Decimal,
    elasticity: Decimal,
) -> None:
    original = LogLinearDemand.from_point_elasticity(
        reference_price,
        reference_quantity,
        elasticity,
    )
    prices = [
        Decimal("50"),
        Decimal("75"),
        Decimal("100"),
        Decimal("150"),
        Decimal("200"),
    ]
    quantities = [original.quantity(price) for price in prices]

    fitted = fit_log_linear_demand(prices, quantities)

    assert abs(fitted.elasticity - elasticity) <= Decimal("1e-20")
    assert abs(
        fitted.log_intercept - original.log_intercept
    ) <= Decimal("1e-20")
    assert abs(fitted.r_squared - 1) <= Decimal("1e-20")
    assert fitted.observations == len(prices)


@given(
    first_price=PRICE_STRATEGY,
    second_price=PRICE_STRATEGY,
    first_quantity=QUANTITY_STRATEGY,
    second_quantity=QUANTITY_STRATEGY,
)
@settings(max_examples=120, deadline=None)
def test_two_point_fit_reproduces_observations(
    first_price: Decimal,
    second_price: Decimal,
    first_quantity: Decimal,
    second_quantity: Decimal,
) -> None:
    assume(first_price != second_price)
    model = LogLinearDemand.from_two_points(
        first_price,
        first_quantity,
        second_price,
        second_quantity,
    )
    direct_elasticity = log_linear_elasticity(
        first_price,
        first_quantity,
        second_price,
        second_quantity,
    )

    assert abs(model.elasticity - direct_elasticity) <= Decimal(
        "1e-22"
    )
    assert abs(
        model.quantity(first_price) / first_quantity - 1
    ) <= Decimal("1e-20")
    assert abs(
        model.quantity(second_price) / second_quantity - 1
    ) <= Decimal("1e-20")


@given(
    first_price=PRICE_STRATEGY,
    second_price=PRICE_STRATEGY,
    elasticity=POSITIVE_ELASTICITY_STRATEGY,
)
@settings(max_examples=100, deadline=None)
def test_downward_sloping_demand_is_strictly_monotone(
    first_price: Decimal,
    second_price: Decimal,
    elasticity: Decimal,
) -> None:
    assume(first_price < second_price)
    model = LogLinearDemand.from_point_elasticity(
        Decimal("100"), Decimal("100"), elasticity
    )

    assert model.quantity(first_price) > model.quantity(second_price)
