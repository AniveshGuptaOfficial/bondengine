"""Property-based invariants for fixed-rate bond pricing."""

from datetime import date
from decimal import Decimal

from hypothesis import assume, given, settings, strategies as st

from bondengine.models import DayCount, Frequency
from bondengine.pricing import (
    Compounding,
    FixedRateBond,
    build_cash_flows,
    price_from_yield,
)

BOND = FixedRateBond(
    issue_date=date(2020, 1, 1),
    maturity_date=date(2030, 1, 1),
    coupon_rate=Decimal("0.06"),
    frequency=Frequency.SEMIANNUAL,
    day_count=DayCount.THIRTY_360_BOND,
)
SETTLEMENT_STRATEGY = st.dates(
    min_value=date(2020, 1, 1),
    max_value=date(2029, 12, 31),
)
YIELD_STRATEGY = st.decimals(
    min_value=Decimal("-0.05"),
    max_value=Decimal("0.30"),
    places=6,
)
PRICE_TOLERANCE = Decimal("1e-24")


@given(settlement=SETTLEMENT_STRATEGY, yield_rate=YIELD_STRATEGY)
@settings(max_examples=200, deadline=None)
def test_price_components_are_consistent(
    settlement: date, yield_rate: Decimal
) -> None:
    result = price_from_yield(BOND, settlement, yield_rate)

    assert result.dirty_price == (
        result.present_value_coupons + result.present_value_principal
    )
    assert result.clean_price == (
        result.dirty_price - result.accrued_interest
    )
    assert result.accrued_interest >= 0
    summed_present_values = sum(
        (flow.present_value for flow in result.cash_flows),
        start=Decimal(0),
    )
    assert (
        abs(summed_present_values - result.dirty_price)
        <= PRICE_TOLERANCE
    )

    for flow in result.cash_flows:
        assert flow.time_to_payment > 0
        assert flow.discount_factor > 0
        assert flow.present_value >= 0


@given(
    settlement=SETTLEMENT_STRATEGY,
    first_yield=YIELD_STRATEGY,
    second_yield=YIELD_STRATEGY,
)
@settings(max_examples=150, deadline=None)
def test_price_is_monotonically_decreasing_in_yield(
    settlement: date,
    first_yield: Decimal,
    second_yield: Decimal,
) -> None:
    lower_yield, higher_yield = sorted((first_yield, second_yield))
    assume(lower_yield < higher_yield)

    lower_result = price_from_yield(BOND, settlement, lower_yield)
    higher_result = price_from_yield(BOND, settlement, higher_yield)

    assert lower_result.dirty_price >= higher_result.dirty_price


@given(settlement=SETTLEMENT_STRATEGY)
@settings(max_examples=100, deadline=None)
def test_zero_yield_equals_undiscounted_cash_flows(
    settlement: date,
) -> None:
    result = price_from_yield(BOND, settlement, Decimal(0))
    undiscounted = build_cash_flows(BOND, settlement)

    assert result.dirty_price == sum(
        (flow.amount for flow in undiscounted), start=Decimal(0)
    )
    assert all(
        flow.discount_factor == Decimal(1)
        for flow in result.cash_flows
    )


@given(
    settlement=SETTLEMENT_STRATEGY,
    first_yield=YIELD_STRATEGY,
    second_yield=YIELD_STRATEGY,
)
@settings(max_examples=100, deadline=None)
def test_continuous_compounding_is_also_monotonic(
    settlement: date,
    first_yield: Decimal,
    second_yield: Decimal,
) -> None:
    lower_yield, higher_yield = sorted((first_yield, second_yield))
    assume(lower_yield < higher_yield)

    lower_result = price_from_yield(
        BOND,
        settlement,
        lower_yield,
        compounding=Compounding.CONTINUOUS,
    )
    higher_result = price_from_yield(
        BOND,
        settlement,
        higher_yield,
        compounding=Compounding.CONTINUOUS,
    )

    assert lower_result.dirty_price >= higher_result.dirty_price
