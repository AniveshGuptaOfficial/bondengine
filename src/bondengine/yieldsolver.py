"""High-precision yield solving for fixed-rate bonds.

The solver is a safeguarded Newton iteration. Every trial price is produced by
the Decimal pricing path, and bracket expansion guarantees a valid root even
when the initial yield estimate is far from the answer.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from enum import Enum
from typing import Any

from .daycount import DECIMAL_PRECISION
from .pricing import (
    BondPriceResult,
    Compounding,
    FixedRateBond,
    accrued_interest,
    price_from_yield,
)
from .validation import BondEngineError, require_date, require_decimal


class PriceType(str, Enum):
    """Whether a supplied bond price is clean or dirty."""

    CLEAN = "Clean"
    DIRTY = "Dirty"

    def __str__(self) -> str:
        return self.value

    @classmethod
    def parse(cls, value: Any) -> PriceType:
        """Parse a clean/dirty price selector."""
        if isinstance(value, cls):
            return value
        if isinstance(value, str):
            key = " ".join(value.strip().upper().split())
            if key == "CLEAN":
                return cls.CLEAN
            if key == "DIRTY":
                return cls.DIRTY
        raise ValueError(
            f"unknown price type {value!r}; expected 'Clean' or 'Dirty'"
        )


class YieldSolverError(BondEngineError):
    """Raised when a yield cannot be bracketed or does not converge."""


@dataclass(frozen=True, slots=True)
class YieldResult:
    """A solved yield and the corresponding bond-price result."""

    yield_rate: Decimal
    price: BondPriceResult
    target_price: Decimal
    price_type: PriceType
    iterations: int
    price_residual: Decimal

    @property
    def converged(self) -> bool:
        return True


def _minimum_yield(compounding: Compounding) -> Decimal | None:
    periods_per_year = compounding.periods_per_year
    if periods_per_year is None:
        return None
    return -Decimal(periods_per_year)


def _find_bracket(
    evaluate,
    target_dirty: Decimal,
    initial_guess: Decimal,
    minimum_yield: Decimal | None,
) -> tuple[Decimal, Decimal]:
    guess_price = evaluate(initial_guess)
    step = max(abs(initial_guess) * Decimal("0.5"), Decimal("0.01"))

    if guess_price < target_dirty:
        # Price is too low, so the yield must move lower.
        high = initial_guess
        low = initial_guess

        for _ in range(200):
            if minimum_yield is None:
                candidate = low - step
            else:
                candidate = low - step
                if candidate <= minimum_yield:
                    candidate = (low + minimum_yield) / 2

            if candidate == low:
                break
            if evaluate(candidate) >= target_dirty:
                return candidate, high

            high = candidate
            low = candidate
            step *= 2
    else:
        # Price is too high, so the yield must move higher.
        low = initial_guess
        high = initial_guess

        for _ in range(200):
            high += step
            step *= 2
            if evaluate(high) <= target_dirty:
                return low, high
            low = high

    raise YieldSolverError(
        "could not bracket a yield for the supplied price"
    )


def yield_from_price(
    bond: FixedRateBond,
    settlement: date,
    price: Decimal | int | float | str,
    *,
    price_type: PriceType | str = PriceType.CLEAN,
    compounding: Compounding | str | None = None,
    initial_guess: Decimal | int | float | str | None = None,
    relative_tolerance: Decimal | int | float | str = Decimal("1e-18"),
    absolute_tolerance: Decimal | int | float | str = Decimal("1e-24"),
    max_iterations: int = 100,
) -> YieldResult:
    """Solve for the yield that reproduces a clean or dirty bond price."""
    settlement_date = require_date(settlement, name="settlement")
    target_price = require_decimal(price, name="price")
    parsed_price_type = PriceType.parse(price_type)
    compounding_value = (
        Compounding.from_frequency(bond.frequency)
        if compounding is None
        else Compounding.parse(compounding)
    )
    relative_tol = require_decimal(
        relative_tolerance, name="relative_tolerance"
    )
    absolute_tol = require_decimal(
        absolute_tolerance, name="absolute_tolerance"
    )

    if target_price <= 0:
        raise ValueError("price must be positive")
    if relative_tol < 0 or absolute_tol < 0:
        raise ValueError("tolerances must not be negative")
    if isinstance(max_iterations, bool) or not isinstance(
        max_iterations, int
    ):
        raise TypeError("max_iterations must be an integer")
    if max_iterations < 1:
        raise ValueError("max_iterations must be at least 1")

    accrued = accrued_interest(bond, settlement_date)
    target_dirty = (
        target_price + accrued
        if parsed_price_type is PriceType.CLEAN
        else target_price
    )
    if target_dirty <= 0:
        raise ValueError("dirty price must be positive")

    minimum_yield = _minimum_yield(compounding_value)
    if initial_guess is None:
        guess = bond.coupon_rate
    else:
        guess = require_decimal(initial_guess, name="initial_guess")

    if minimum_yield is not None and guess <= minimum_yield:
        raise ValueError(
            "initial_guess is outside the compounding domain"
        )

    with localcontext() as context:
        context.prec = DECIMAL_PRECISION

        def evaluate(yield_rate: Decimal) -> Decimal:
            return price_from_yield(
                bond,
                settlement_date,
                yield_rate,
                compounding=compounding_value,
            ).dirty_price

        tolerance = max(
            absolute_tol, abs(target_dirty) * relative_tol
        )
        initial_price = evaluate(guess)
        initial_residual = initial_price - target_dirty

        if abs(initial_residual) <= tolerance:
            final_price = price_from_yield(
                bond,
                settlement_date,
                guess,
                compounding=compounding_value,
            )
            return YieldResult(
                yield_rate=guess,
                price=final_price,
                target_price=target_price,
                price_type=parsed_price_type,
                iterations=0,
                price_residual=initial_residual,
            )

        low, high = _find_bracket(
            evaluate,
            target_dirty,
            guess,
            minimum_yield,
        )
        current = (low + high) / 2
        best_residual = None

        for iteration in range(1, max_iterations + 1):
            result = price_from_yield(
                bond,
                settlement_date,
                current,
                compounding=compounding_value,
            )
            residual = result.dirty_price - target_dirty

            if best_residual is None or abs(residual) < abs(best_residual):
                best_residual = residual

            if abs(residual) <= tolerance:
                return YieldResult(
                    yield_rate=current,
                    price=result,
                    target_price=target_price,
                    price_type=parsed_price_type,
                    iterations=iteration,
                    price_residual=residual,
                )

            if residual > 0:
                low = current
            else:
                high = current

            sum_pv_time = sum(
                (
                    flow.present_value * flow.time_to_payment
                    for flow in result.cash_flows
                ),
                start=Decimal(0),
            )
            if compounding_value is Compounding.CONTINUOUS:
                derivative = -sum_pv_time
            else:
                periods = Decimal(compounding_value.periods_per_year)
                base = Decimal(1) + current / periods
                derivative = -sum_pv_time / base

            if derivative == 0 or not derivative.is_finite():
                candidate = (low + high) / 2
            else:
                candidate = current - residual / derivative

            if (
                not candidate.is_finite()
                or candidate <= low
                or candidate >= high
            ):
                candidate = (low + high) / 2

            if candidate == current:
                break
            current = candidate

    assert best_residual is not None
    raise YieldSolverError(
        "yield solver did not converge after "
        f"{max_iterations} iterations; best price residual was "
        f"{best_residual}"
    )
