"""Property-based invariants for analytical bond risk metrics."""

from datetime import date
from decimal import Decimal

from hypothesis import given, settings, strategies as st

from bondengine.models import DayCount, Frequency
from bondengine.pricing import Compounding, FixedRateBond, price_from_yield
from bondengine.risk import risk_metrics

BOND = FixedRateBond(
    issue_date=date(2020, 1, 1),
    maturity_date=date(2030, 1, 1),
    coupon_rate=Decimal("0.06"),
    frequency=Frequency.SEMIANNUAL,
    day_count=DayCount.THIRTY_360_BOND,
)
ZERO_COUPON_BOND = FixedRateBond(
    issue_date=date(2020, 1, 1),
    maturity_date=date(2030, 1, 1),
    coupon_rate=Decimal(0),
    frequency=Frequency.ANNUAL,
    day_count=DayCount.ACT_365F,
)
SETTLEMENT_STRATEGY = st.dates(
    min_value=date(2020, 1, 1),
    max_value=date(2029, 12, 31),
)
POSITIVE_YIELD_STRATEGY = st.decimals(
    min_value=Decimal("0"),
    max_value=Decimal("0.25"),
    places=5,
)
YIELD_STRATEGY = st.decimals(
    min_value=Decimal("-0.05"),
    max_value=Decimal("0.25"),
    places=5,
)
COMPOUNDING_STRATEGY = st.sampled_from(
    [
        Compounding.ANNUAL,
        Compounding.SEMIANNUAL,
        Compounding.QUARTERLY,
        Compounding.CONTINUOUS,
    ]
)
ONE_BASIS_POINT = Decimal("0.0001")
FINITE_DIFFERENCE_SHIFT = Decimal("0.00001")
FINITE_DIFFERENCE_TOLERANCE = Decimal("1e-6")


@given(
    settlement=SETTLEMENT_STRATEGY,
    yield_rate=YIELD_STRATEGY,
    compounding=COMPOUNDING_STRATEGY,
)
@settings(max_examples=150, deadline=None)
def test_risk_measures_are_positive_and_internally_consistent(
    settlement: date,
    yield_rate: Decimal,
    compounding: Compounding,
) -> None:
    result = risk_metrics(
        BOND, settlement, yield_rate, compounding=compounding
    )

    assert result.macaulay_duration > 0
    assert result.modified_duration > 0
    assert result.convexity >= 0
    assert result.dv01 > 0
    assert result.dv01 == (
        result.modified_duration
        * result.price.dirty_price
        * ONE_BASIS_POINT
    )

    if compounding is Compounding.CONTINUOUS:
        assert result.modified_duration == result.macaulay_duration
    else:
        periods = Decimal(compounding.periods_per_year)
        base = Decimal(1) + yield_rate / periods
        assert result.modified_duration == (
            result.macaulay_duration / base
        )


@given(
    settlement=SETTLEMENT_STRATEGY,
    yield_rate=POSITIVE_YIELD_STRATEGY,
    compounding=COMPOUNDING_STRATEGY,
)
@settings(max_examples=120, deadline=None)
def test_duration_and_convexity_match_finite_differences(
    settlement: date,
    yield_rate: Decimal,
    compounding: Compounding,
) -> None:
    shift = FINITE_DIFFERENCE_SHIFT
    result = risk_metrics(
        BOND, settlement, yield_rate, compounding=compounding
    )
    base = price_from_yield(
        BOND,
        settlement,
        yield_rate,
        compounding=compounding,
    )
    up = price_from_yield(
        BOND,
        settlement,
        yield_rate + shift,
        compounding=compounding,
    )
    down = price_from_yield(
        BOND,
        settlement,
        yield_rate - shift,
        compounding=compounding,
    )

    finite_difference_duration = -(
        up.dirty_price - down.dirty_price
    ) / (Decimal(2) * shift * base.dirty_price)
    finite_difference_convexity = (
        up.dirty_price
        - Decimal(2) * base.dirty_price
        + down.dirty_price
    ) / (shift * shift * base.dirty_price)

    assert abs(
        result.modified_duration - finite_difference_duration
    ) <= FINITE_DIFFERENCE_TOLERANCE
    assert abs(
        result.convexity - finite_difference_convexity
    ) <= FINITE_DIFFERENCE_TOLERANCE


@given(
    settlement=SETTLEMENT_STRATEGY,
    yield_rate=YIELD_STRATEGY,
    face_multiple=st.integers(min_value=2, max_value=10),
)
@settings(max_examples=80, deadline=None)
def test_risk_measures_scale_with_face_value(
    settlement: date,
    yield_rate: Decimal,
    face_multiple: int,
) -> None:
    scaled_bond = FixedRateBond(
        issue_date=BOND.issue_date,
        maturity_date=BOND.maturity_date,
        coupon_rate=BOND.coupon_rate,
        frequency=BOND.frequency,
        day_count=BOND.day_count,
        face_value=BOND.face_value * face_multiple,
    )
    base = risk_metrics(BOND, settlement, yield_rate)
    scaled = risk_metrics(scaled_bond, settlement, yield_rate)

    assert abs(
        base.macaulay_duration - scaled.macaulay_duration
    ) <= Decimal("1e-24")
    assert abs(
        base.modified_duration - scaled.modified_duration
    ) <= Decimal("1e-24")
    assert abs(base.convexity - scaled.convexity) <= Decimal("1e-24")
    assert abs(
        scaled.dv01 - base.dv01 * face_multiple
    ) <= Decimal("1e-20")


@given(settlement=SETTLEMENT_STRATEGY)
@settings(max_examples=80, deadline=None)
def test_continuous_zero_coupon_closed_form(
    settlement: date,
) -> None:
    result = risk_metrics(
        ZERO_COUPON_BOND,
        settlement,
        Decimal("0.04"),
        compounding=Compounding.CONTINUOUS,
    )
    time_to_payment = max(
        flow.time_to_payment for flow in result.price.cash_flows
    )

    assert abs(result.macaulay_duration - time_to_payment) <= Decimal(
        "1e-26"
    )
    assert abs(result.modified_duration - time_to_payment) <= Decimal(
        "1e-26"
    )
    assert abs(
        result.convexity - time_to_payment * time_to_payment
    ) <= Decimal("1e-24")
