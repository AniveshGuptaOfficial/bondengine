"""Analytical interest-rate risk metrics for fixed-rate bonds."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from .daycount import DECIMAL_PRECISION
from .pricing import (
    BondPriceResult,
    Compounding,
    FixedRateBond,
    price_from_yield,
)
from .validation import require_decimal

ONE_BASIS_POINT = Decimal("0.0001")


@dataclass(frozen=True, slots=True)
class RiskMetrics:
    """Duration, convexity, and DV01 for a bond at one yield.

    Durations are in years. Convexity is in years squared. DV01 is reported as
    a positive currency amount: the magnitude of the first-order dirty-price
    change for a one-basis-point yield move.
    """

    macaulay_duration: Decimal
    modified_duration: Decimal
    convexity: Decimal
    dv01: Decimal
    price: BondPriceResult

    @property
    def price_change_1bp_up(self) -> Decimal:
        """First-order dirty-price change for a one-basis-point yield rise."""
        return -self.dv01

    @property
    def price_change_1bp_down(self) -> Decimal:
        """First-order dirty-price change for a one-basis-point yield fall."""
        return self.dv01


def risk_metrics(
    bond: FixedRateBond,
    settlement: date,
    yield_rate: Decimal | int | float | str,
    *,
    compounding: Compounding | str | None = None,
) -> RiskMetrics:
    """Calculate Macaulay/modified duration, convexity, and DV01.

    The calculation uses the dirty price and discounted cash flows from the
    Decimal pricing path. If ``compounding`` is omitted, the bond's coupon
    frequency is used.
    """
    yield_value = require_decimal(yield_rate, name="yield_rate")
    compounding_value = (
        Compounding.from_frequency(bond.frequency)
        if compounding is None
        else Compounding.parse(compounding)
    )
    price = price_from_yield(
        bond,
        settlement,
        yield_value,
        compounding=compounding_value,
    )

    with localcontext() as context:
        context.prec = DECIMAL_PRECISION

        dirty_price = price.dirty_price
        weighted_time = sum(
            (
                flow.present_value * flow.time_to_payment
                for flow in price.cash_flows
            ),
            start=Decimal(0),
        )
        macaulay_duration = weighted_time / dirty_price

        if compounding_value is Compounding.CONTINUOUS:
            modified_duration = macaulay_duration
            weighted_convexity = sum(
                (
                    flow.present_value
                    * flow.time_to_payment
                    * flow.time_to_payment
                    for flow in price.cash_flows
                ),
                start=Decimal(0),
            )
        else:
            periods = Decimal(compounding_value.periods_per_year)
            base = Decimal(1) + yield_value / periods
            modified_duration = macaulay_duration / base
            weighted_convexity = sum(
                (
                    flow.present_value
                    * flow.time_to_payment
                    * (flow.time_to_payment + Decimal(1) / periods)
                    / (base * base)
                    for flow in price.cash_flows
                ),
                start=Decimal(0),
            )

        convexity = weighted_convexity / dirty_price
        dv01 = modified_duration * dirty_price * ONE_BASIS_POINT

        return RiskMetrics(
            macaulay_duration=macaulay_duration,
            modified_duration=modified_duration,
            convexity=convexity,
            dv01=dv01,
            price=price,
        )
