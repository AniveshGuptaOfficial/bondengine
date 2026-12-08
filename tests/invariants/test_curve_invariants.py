"""Property-based invariants for zero curves and curve pricing."""

from datetime import date
from decimal import Decimal, localcontext

from hypothesis import given, settings, strategies as st

from bondengine.curve import (
    InterpolationMethod,
    ZeroCurve,
    price_from_curve,
)
from bondengine.models import DayCount, Frequency
from bondengine.pricing import Compounding, FixedRateBond, price_from_yield

BOND = FixedRateBond(
    issue_date=date(2020, 1, 1),
    maturity_date=date(2030, 1, 1),
    coupon_rate=Decimal("0.06"),
    frequency=Frequency.SEMIANNUAL,
    day_count=DayCount.ACT_365F,
)
REFERENCE_DATE = date(2024, 1, 1)
RATE_STRATEGY = st.decimals(
    min_value=Decimal("-0.02"),
    max_value=Decimal("0.12"),
    places=4,
)
POSITIVE_RATE_STRATEGY = st.decimals(
    min_value=Decimal("0.001"),
    max_value=Decimal("0.12"),
    places=4,
)
INTERPOLATION_STRATEGY = st.sampled_from(list(InterpolationMethod))
COMPOUNDING_STRATEGY = st.sampled_from(
    [
        Compounding.ANNUAL,
        Compounding.SEMIANNUAL,
        Compounding.QUARTERLY,
        Compounding.CONTINUOUS,
    ]
)
SETTLEMENT_STRATEGY = st.dates(
    min_value=date(2020, 1, 1),
    max_value=date(2029, 12, 31),
)
TENOR_STRATEGY = st.decimals(
    min_value=Decimal("0.1"),
    max_value=Decimal("8"),
    places=3,
)
PERIOD_STRATEGY = st.decimals(
    min_value=Decimal("0.01"),
    max_value=Decimal("5"),
    places=3,
)


@given(
    rates=st.lists(
        POSITIVE_RATE_STRATEGY, min_size=3, max_size=3
    ),
    interpolation=INTERPOLATION_STRATEGY,
    compounding=COMPOUNDING_STRATEGY,
)
@settings(max_examples=100, deadline=None)
def test_curve_nodes_are_reproduced_exactly(
    rates: list[Decimal],
    interpolation: InterpolationMethod,
    compounding: Compounding,
) -> None:
    tenors = [Decimal(1), Decimal(2), Decimal(5)]
    curve = ZeroCurve.from_rates(
        REFERENCE_DATE,
        zip(tenors, rates),
        compounding=compounding,
        interpolation=interpolation,
    )

    with localcontext() as context:
        context.prec = 28
        for tenor, rate in zip(tenors, rates):
            assert curve.zero_rate_at(tenor) == rate
            if compounding is Compounding.CONTINUOUS:
                expected = (-rate * tenor).exp()
            else:
                periods = Decimal(compounding.periods_per_year)
                expected = (
                    Decimal(1) + rate / periods
                ) ** (-periods * tenor)
            assert abs(
                curve.discount_factor_at(tenor) - expected
            ) <= Decimal("1e-25")
            assert curve.discount_factor_at(tenor) > 0


@given(interpolation=INTERPOLATION_STRATEGY)
@settings(max_examples=80, deadline=None)
def test_discount_factors_decrease_for_positive_rates(
    interpolation: InterpolationMethod,
) -> None:
    curve = ZeroCurve.from_rates(
        REFERENCE_DATE,
        [(1, "0.04"), (2, "0.05"), (5, "0.06")],
        interpolation=interpolation,
    )

    assert curve.discount_factor_at(Decimal("0.5")) > (
        curve.discount_factor_at(2)
    )
    assert curve.discount_factor_at(2) > curve.discount_factor_at(10)


@given(
    interpolation=INTERPOLATION_STRATEGY,
    compounding=COMPOUNDING_STRATEGY,
    start=TENOR_STRATEGY,
    period=PERIOD_STRATEGY,
)
@settings(max_examples=120, deadline=None)
def test_forward_rates_reproduce_forward_discount_factors(
    interpolation: InterpolationMethod,
    compounding: Compounding,
    start: Decimal,
    period: Decimal,
) -> None:
    curve = ZeroCurve.from_rates(
        REFERENCE_DATE,
        [(1, "0.04"), (2, "0.05"), (5, "0.06")],
        compounding=compounding,
        interpolation=interpolation,
    )
    end = start + period

    forward_discount = curve.forward_discount_factor_at(start, end)
    forward_rate = curve.forward_rate_at(start, end)

    with localcontext() as context:
        context.prec = 28
        if compounding is Compounding.CONTINUOUS:
            reconstructed = (
                forward_discount * (forward_rate * period).exp()
            )
        else:
            periods = Decimal(compounding.periods_per_year)
            reconstructed = forward_discount * (
                Decimal(1) + forward_rate / periods
            ) ** (periods * period)

    assert abs(reconstructed - 1) <= Decimal("1e-22")


@given(
    settlement=SETTLEMENT_STRATEGY,
    zero_rate=RATE_STRATEGY,
    compounding=COMPOUNDING_STRATEGY,
)
@settings(max_examples=100, deadline=None)
def test_flat_curve_price_matches_yield_price(
    settlement: date,
    zero_rate: Decimal,
    compounding: Compounding,
) -> None:
    curve = ZeroCurve.flat(
        settlement,
        zero_rate,
        compounding=compounding,
        day_count=BOND.day_count,
    )

    curve_price = price_from_curve(BOND, settlement, curve)
    yield_price = price_from_yield(
        BOND,
        settlement,
        zero_rate,
        compounding=compounding,
    )

    assert abs(
        curve_price.dirty_price - yield_price.dirty_price
    ) <= Decimal("1e-23")
    assert abs(
        curve_price.clean_price - yield_price.clean_price
    ) <= Decimal("1e-23")
    assert abs(
        curve_price.accrued_interest - yield_price.accrued_interest
    ) <= Decimal("1e-23")


@given(
    settlement=st.dates(
        min_value=REFERENCE_DATE, max_value=date(2029, 12, 31)
    ),
    rates=st.lists(
        POSITIVE_RATE_STRATEGY, min_size=3, max_size=3
    ),
)
@settings(max_examples=80, deadline=None)
def test_curve_price_components_and_date_lookups(
    settlement: date,
    rates: list[Decimal],
) -> None:
    curve = ZeroCurve.from_rates(
        REFERENCE_DATE,
        zip([Decimal(1), Decimal(3), Decimal(7)], rates),
    )
    result = price_from_curve(BOND, settlement, curve)

    assert result.dirty_price > 0
    assert (
        result.present_value_coupons
        + result.present_value_principal
        == result.dirty_price
    )
    assert result.clean_price > 0
    assert abs(
        result.clean_price
        + result.accrued_interest
        - result.dirty_price
    ) <= Decimal("1e-24")
    assert result.curve_reference_date == REFERENCE_DATE

    lookup_date = settlement
    tenor = curve.tenor_on(lookup_date)
    assert curve.zero_rate_on(lookup_date) == curve.zero_rate_at(
        tenor
    )
    assert curve.discount_factor_on(
        lookup_date
    ) == curve.discount_factor_at(tenor)


@given(
    settlement=st.dates(
        min_value=REFERENCE_DATE, max_value=date(2029, 12, 31)
    ),
    low_spread=st.decimals(
        min_value=Decimal("-0.02"), max_value=Decimal("0.04"), places=4
    ),
    delta_spread=st.decimals(
        min_value=Decimal("0.0001"), max_value=Decimal("0.05"), places=4
    ),
)
@settings(max_examples=80, deadline=None)
def test_price_from_curve_decreases_strictly_with_spread(
    settlement: date,
    low_spread: Decimal,
    delta_spread: Decimal,
) -> None:
    curve = ZeroCurve.from_rates(
        REFERENCE_DATE,
        [(1, "0.04"), (3, "0.05"), (7, "0.06")],
    )
    high_spread = low_spread + delta_spread

    low_result = price_from_curve(BOND, settlement, curve, spread=low_spread)
    high_result = price_from_curve(BOND, settlement, curve, spread=high_spread)

    assert high_result.dirty_price < low_result.dirty_price
    assert high_result.clean_price < low_result.clean_price
    assert high_result.accrued_interest == low_result.accrued_interest
