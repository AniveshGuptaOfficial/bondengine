"""Property-based invariants for vectorised batch pricing."""

from datetime import date
from decimal import Decimal

import numpy as np
from hypothesis import assume, given, settings, strategies as st

from bondengine.batch import BatchPricer
from bondengine.curve import (
    InterpolationMethod,
    ZeroCurve,
    price_from_curve,
)
from bondengine.models import DayCount, Frequency
from bondengine.pricing import Compounding, FixedRateBond, price_from_yield

BONDS = (
    FixedRateBond(
        issue_date=date(2020, 1, 1),
        maturity_date=date(2030, 1, 1),
        coupon_rate=Decimal("0.06"),
        frequency=Frequency.SEMIANNUAL,
        day_count=DayCount.THIRTY_360_BOND,
    ),
    FixedRateBond(
        issue_date=date(2021, 3, 15),
        maturity_date=date(2028, 3, 15),
        coupon_rate=Decimal("0.03"),
        frequency=Frequency.ANNUAL,
        day_count=DayCount.ACT_365F,
    ),
    FixedRateBond(
        issue_date=date(2022, 6, 30),
        maturity_date=date(2027, 6, 30),
        coupon_rate=Decimal("0.08"),
        frequency=Frequency.QUARTERLY,
        day_count=DayCount.ACT_360,
    ),
)
SETTLEMENT_STRATEGY = st.dates(
    min_value=date(2022, 7, 1),
    max_value=date(2027, 6, 29),
)
YIELD_STRATEGY = st.decimals(
    min_value=Decimal("-0.05"),
    max_value=Decimal("0.30"),
    places=6,
)
SCENARIO_STRATEGY = st.lists(
    YIELD_STRATEGY, min_size=1, max_size=4
)
CURVE = ZeroCurve.from_rates(
    date(2020, 1, 1),
    [(1, "0.03"), (3, "0.05"), (10, "0.06")],
    interpolation=InterpolationMethod.LOG_LINEAR_DISCOUNT,
    compounding=Compounding.CONTINUOUS,
)


def assert_price_close(actual: float, expected: Decimal) -> None:
    expected_float = float(expected)
    assert abs(actual - expected_float) <= max(
        1e-9, abs(expected_float) * 1e-11
    )


@given(
    settlement=SETTLEMENT_STRATEGY,
    yields=st.lists(
        YIELD_STRATEGY, min_size=len(BONDS), max_size=len(BONDS)
    ),
)
@settings(max_examples=100, deadline=None)
def test_batch_matches_decimal_reference(
    settlement: date,
    yields: list[Decimal],
) -> None:
    pricer = BatchPricer(BONDS, settlement)
    result = pricer.price_from_yields(yields)

    assert result.shape == (len(BONDS),)
    for index, (bond, yield_rate) in enumerate(zip(BONDS, yields)):
        exact = price_from_yield(bond, settlement, yield_rate)
        assert_price_close(
            result.clean_prices[index], exact.clean_price
        )
        assert_price_close(
            result.dirty_prices[index], exact.dirty_price
        )
        assert abs(
            result.accrued_interest[index]
            - float(exact.accrued_interest)
        ) <= 1e-10


@given(
    settlement=SETTLEMENT_STRATEGY,
    scenarios=SCENARIO_STRATEGY,
)
@settings(max_examples=80, deadline=None)
def test_scenario_matrix_matches_separate_pricing(
    settlement: date,
    scenarios: list[Decimal],
) -> None:
    pricer = BatchPricer(BONDS, settlement)
    matrix = pricer.price_scenarios(scenarios)

    assert matrix.shape == (len(BONDS), len(scenarios))
    for column, yield_rate in enumerate(scenarios):
        column_result = pricer.price_from_yields(yield_rate)
        np.testing.assert_allclose(
            matrix.clean_prices[:, column],
            column_result.clean_prices,
            rtol=0.0,
            atol=1e-12,
        )


@given(
    settlement=SETTLEMENT_STRATEGY,
    first_yield=YIELD_STRATEGY,
    second_yield=YIELD_STRATEGY,
)
@settings(max_examples=100, deadline=None)
def test_prices_are_monotonically_decreasing_in_yield(
    settlement: date,
    first_yield: Decimal,
    second_yield: Decimal,
) -> None:
    lower_yield, higher_yield = sorted((first_yield, second_yield))
    assume(lower_yield < higher_yield)

    result = BatchPricer(BONDS, settlement).price_scenarios(
        [lower_yield, higher_yield]
    )

    assert np.all(
        result.clean_prices[:, 0] >= result.clean_prices[:, 1]
    )
    assert np.all(
        result.dirty_prices[:, 0] >= result.dirty_prices[:, 1]
    )


@given(settlement=SETTLEMENT_STRATEGY)
@settings(max_examples=80, deadline=None)
def test_curve_batch_matches_decimal_reference(
    settlement: date,
) -> None:
    result = BatchPricer(BONDS, settlement).price_from_curve(CURVE)

    assert result.shape == (len(BONDS),)
    assert result.yields is None
    for index, bond in enumerate(BONDS):
        exact = price_from_curve(bond, settlement, CURVE)
        assert_price_close(
            result.clean_prices[index], exact.clean_price
        )
        assert_price_close(
            result.dirty_prices[index], exact.dirty_price
        )


@given(
    settlement=SETTLEMENT_STRATEGY,
    face_scale=st.decimals(
        min_value=Decimal("0.1"),
        max_value=Decimal("10"),
        places=2,
    ),
)
@settings(max_examples=60, deadline=None)
def test_price_scales_linearly_with_face_value(
    settlement: date,
    face_scale: Decimal,
) -> None:
    scaled_bonds = tuple(
        FixedRateBond(
            issue_date=bond.issue_date,
            maturity_date=bond.maturity_date,
            coupon_rate=bond.coupon_rate,
            frequency=bond.frequency,
            day_count=bond.day_count,
            face_value=bond.face_value * face_scale,
        )
        for bond in BONDS
    )
    base = BatchPricer(BONDS, settlement).price_from_yields(
        Decimal("0.05")
    )
    scaled = BatchPricer(
        scaled_bonds, settlement
    ).price_from_yields(Decimal("0.05"))

    np.testing.assert_allclose(
        scaled.clean_prices,
        base.clean_prices * float(face_scale),
        rtol=1e-12,
        atol=1e-10,
    )


@given(
    settlement=SETTLEMENT_STRATEGY,
    spreads=st.lists(
        st.decimals(
            min_value=Decimal("-0.02"),
            max_value=Decimal("0.06"),
            places=4,
        ),
        min_size=len(BONDS),
        max_size=len(BONDS),
    ),
)
@settings(max_examples=80, deadline=None)
def test_curve_batch_with_spread_matches_decimal_reference(
    settlement: date,
    spreads: list[Decimal],
) -> None:
    result = BatchPricer(BONDS, settlement).price_from_curve(
        CURVE, spread=spreads
    )

    assert result.shape == (len(BONDS),)
    for index, (bond, spread) in enumerate(zip(BONDS, spreads)):
        exact = price_from_curve(bond, settlement, CURVE, spread=spread)
        assert_price_close(result.clean_prices[index], exact.clean_price)
        assert_price_close(result.dirty_prices[index], exact.dirty_price)
