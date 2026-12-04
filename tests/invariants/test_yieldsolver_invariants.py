"""Property-based invariants for yield solving."""

from datetime import date
from decimal import Decimal

from hypothesis import given, settings, strategies as st

from bondengine.models import DayCount, Frequency
from bondengine.pricing import Compounding, FixedRateBond, price_from_yield
from bondengine.yieldsolver import PriceType, yield_from_price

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
PRICE_TYPE_STRATEGY = st.sampled_from(list(PriceType))
INITIAL_GUESS_STRATEGY = st.one_of(
    st.none(),
    st.decimals(
        min_value=Decimal("-0.02"),
        max_value=Decimal("0.25"),
        places=4,
    ),
)
YIELD_TOLERANCE = Decimal("1e-14")
PRICE_TOLERANCE = Decimal("1e-12")


@given(
    settlement=SETTLEMENT_STRATEGY,
    true_yield=YIELD_STRATEGY,
    price_type=PRICE_TYPE_STRATEGY,
    initial_guess=INITIAL_GUESS_STRATEGY,
)
@settings(max_examples=150, deadline=None)
def test_yield_round_trip(
    settlement: date,
    true_yield: Decimal,
    price_type: PriceType,
    initial_guess: Decimal | None,
) -> None:
    priced = price_from_yield(BOND, settlement, true_yield)
    target = (
        priced.clean_price
        if price_type is PriceType.CLEAN
        else priced.dirty_price
    )

    solved = yield_from_price(
        BOND,
        settlement,
        target,
        price_type=price_type,
        initial_guess=initial_guess,
    )

    assert abs(solved.yield_rate - true_yield) <= YIELD_TOLERANCE
    assert solved.iterations <= 100
    assert abs(solved.price_residual) <= PRICE_TOLERANCE
    if price_type is PriceType.CLEAN:
        assert abs(solved.price.clean_price - target) <= PRICE_TOLERANCE
    else:
        assert abs(solved.price.dirty_price - target) <= PRICE_TOLERANCE


@given(
    settlement=SETTLEMENT_STRATEGY,
    true_yield=YIELD_STRATEGY,
    initial_guess=INITIAL_GUESS_STRATEGY,
)
@settings(max_examples=100, deadline=None)
def test_continuous_yield_round_trip(
    settlement: date,
    true_yield: Decimal,
    initial_guess: Decimal | None,
) -> None:
    priced = price_from_yield(
        BOND,
        settlement,
        true_yield,
        compounding=Compounding.CONTINUOUS,
    )

    solved = yield_from_price(
        BOND,
        settlement,
        priced.clean_price,
        compounding=Compounding.CONTINUOUS,
        initial_guess=initial_guess,
    )

    assert abs(solved.yield_rate - true_yield) <= YIELD_TOLERANCE
    assert solved.iterations <= 100
    assert solved.price.compounding is Compounding.CONTINUOUS
