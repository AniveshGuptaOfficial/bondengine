"""Log-linear demand modelling and constant-elasticity calculations.

The fitted model is ``ln(Q) = a - e * ln(P)``, where ``e`` is the positive
price elasticity of demand when demand slopes downward. The same mathematical
form can be applied to any positive price-like variable, including a bond
yield or spread.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, DecimalException, localcontext
from typing import Iterable

from .daycount import DECIMAL_PRECISION
from .validation import BondEngineError, require_decimal


class DemandModelError(BondEngineError):
    """Raised when a log-linear demand model cannot be fitted or evaluated."""


def _require_positive(value: object, *, name: str) -> Decimal:
    number = require_decimal(value, name=name)
    if number <= 0:
        raise ValueError(f"{name} must be positive")
    return number


def _exp(value: Decimal) -> Decimal:
    try:
        result = value.exp()
    except DecimalException as exc:
        raise DemandModelError("could not evaluate exponential") from exc
    if not result.is_finite() or result <= 0:
        raise DemandModelError("demand calculation produced a non-positive value")
    return result


@dataclass(frozen=True, slots=True)
class LogLinearDemand:
    """A constant-elasticity demand curve in log-linear form.

    ``log_intercept`` is the natural logarithm of the scale parameter.
    ``elasticity`` is ``-d ln(Q) / d ln(P)``. Positive values describe standard
    downward-sloping demand; negative values describe upward-sloping demand.
    """

    log_intercept: Decimal
    elasticity: Decimal
    r_squared: Decimal | None = None
    observations: int = 0

    def __post_init__(self) -> None:
        intercept = require_decimal(
            self.log_intercept, name="log_intercept"
        )
        elasticity = require_decimal(
            self.elasticity, name="elasticity"
        )
        if self.r_squared is not None:
            r_squared = require_decimal(
                self.r_squared, name="r_squared"
            )
            if r_squared < 0 or r_squared > 1:
                raise ValueError("r_squared must be between 0 and 1")
            object.__setattr__(self, "r_squared", r_squared)
        if isinstance(self.observations, bool) or not isinstance(
            self.observations, int
        ):
            raise TypeError("observations must be an integer")
        if self.observations < 0:
            raise ValueError("observations must not be negative")

        object.__setattr__(self, "log_intercept", intercept)
        object.__setattr__(self, "elasticity", elasticity)

    @property
    def scale(self) -> Decimal:
        """Return ``exp(log_intercept)``."""
        with localcontext() as context:
            context.prec = DECIMAL_PRECISION
            return _exp(self.log_intercept)

    @property
    def slope(self) -> Decimal:
        """Return the coefficient on ``ln(P)``, equal to ``-elasticity``."""
        return -self.elasticity

    @property
    def is_downward_sloping(self) -> bool:
        """Whether the elasticity is positive."""
        return self.elasticity > 0

    def log_quantity(
        self, price: Decimal | int | float | str
    ) -> Decimal:
        """Return natural-log quantity demanded at a positive price."""
        price_value = _require_positive(price, name="price")
        with localcontext() as context:
            context.prec = DECIMAL_PRECISION
            return self.log_intercept - self.elasticity * price_value.ln()

    def quantity(
        self, price: Decimal | int | float | str
    ) -> Decimal:
        """Return quantity demanded at a positive price."""
        with localcontext() as context:
            context.prec = DECIMAL_PRECISION
            return _exp(self.log_quantity(price))

    def price(
        self, quantity: Decimal | int | float | str
    ) -> Decimal:
        """Return the price required to clear a positive quantity."""
        quantity_value = _require_positive(quantity, name="quantity")
        if self.elasticity == 0:
            raise DemandModelError(
                "price is undefined when elasticity is zero"
            )

        with localcontext() as context:
            context.prec = DECIMAL_PRECISION
            log_price = (
                self.log_intercept - quantity_value.ln()
            ) / self.elasticity
            return _exp(log_price)

    def price_for_quantity(
        self, quantity: Decimal | int | float | str
    ) -> Decimal:
        """Alias for :meth:`price`."""
        return self.price(quantity)

    def elasticity_at(
        self, price: Decimal | int | float | str
    ) -> Decimal:
        """Return the point elasticity at a positive price."""
        _require_positive(price, name="price")
        return self.elasticity

    def revenue(
        self, price: Decimal | int | float | str
    ) -> Decimal:
        """Return price times quantity demanded."""
        price_value = _require_positive(price, name="price")
        with localcontext() as context:
            context.prec = DECIMAL_PRECISION
            return price_value * self.quantity(price_value)

    def profit(
        self,
        price: Decimal | int | float | str,
        unit_cost: Decimal | int | float | str = Decimal(0),
    ) -> Decimal:
        """Return contribution profit at a price and non-negative unit cost."""
        price_value = _require_positive(price, name="price")
        cost = require_decimal(unit_cost, name="unit_cost")
        if cost < 0:
            raise ValueError("unit_cost must not be negative")

        with localcontext() as context:
            context.prec = DECIMAL_PRECISION
            return (price_value - cost) * self.quantity(price_value)

    @classmethod
    def fit(
        cls,
        prices: Iterable[Decimal | int | float | str],
        quantities: Iterable[Decimal | int | float | str],
    ) -> LogLinearDemand:
        """Fit ``ln(Q) = a - e * ln(P)`` by ordinary least squares."""
        price_values = tuple(prices)
        quantity_values = tuple(quantities)
        if len(price_values) != len(quantity_values):
            raise ValueError("prices and quantities must have equal length")
        if len(price_values) < 2:
            raise ValueError("at least two observations are required")

        with localcontext() as context:
            context.prec = DECIMAL_PRECISION

            log_prices = tuple(
                _require_positive(price, name="price").ln()
                for price in price_values
            )
            log_quantities = tuple(
                _require_positive(quantity, name="quantity").ln()
                for quantity in quantity_values
            )
            if all(
                value == log_prices[0] for value in log_prices
            ):
                raise DemandModelError(
                    "at least two distinct prices are required"
                )

            count = Decimal(len(log_prices))
            mean_log_price = sum(log_prices, Decimal(0)) / count
            mean_log_quantity = sum(log_quantities, Decimal(0)) / count

            centered_prices = tuple(
                value - mean_log_price for value in log_prices
            )
            centered_quantities = tuple(
                value - mean_log_quantity for value in log_quantities
            )
            sum_squares_price = sum(
                (value * value for value in centered_prices),
                Decimal(0),
            )
            if sum_squares_price == 0:
                raise DemandModelError(
                    "at least two distinct prices are required"
                )

            constant_quantity = all(
                value == log_quantities[0]
                for value in log_quantities
            )
            if constant_quantity:
                slope = Decimal(0)
                log_intercept = mean_log_quantity
            else:
                slope = (
                    sum(
                        (
                            price * quantity
                            for price, quantity in zip(
                                centered_prices, centered_quantities
                            )
                        ),
                        Decimal(0),
                    )
                    / sum_squares_price
                )
                log_intercept = (
                    mean_log_quantity - slope * mean_log_price
                )
            elasticity = -slope

            if constant_quantity:
                r_squared = Decimal(1)
            else:
                residual_sum = sum(
                    (
                        (
                            log_intercept
                            + slope * log_price
                            - log_quantity
                        )
                        ** 2
                        for log_price, log_quantity in zip(
                            log_prices, log_quantities
                        )
                    ),
                    Decimal(0),
                )
                total_sum = sum(
                    (
                        value * value
                        for value in centered_quantities
                    ),
                    Decimal(0),
                )
                if total_sum == 0:
                    r_squared = (
                        Decimal(1) if residual_sum == 0 else Decimal(0)
                    )
                else:
                    r_squared = (
                        Decimal(1) - residual_sum / total_sum
                    )
                    r_squared = max(
                        Decimal(0), min(Decimal(1), r_squared)
                    )

        return cls(
            log_intercept=log_intercept,
            elasticity=elasticity,
            r_squared=r_squared,
            observations=len(log_prices),
        )

    @classmethod
    def from_point_elasticity(
        cls,
        reference_price: Decimal | int | float | str,
        reference_quantity: Decimal | int | float | str,
        elasticity: Decimal | int | float | str,
    ) -> LogLinearDemand:
        """Build a curve from a reference point and constant elasticity."""
        price = _require_positive(
            reference_price, name="reference_price"
        )
        quantity = _require_positive(
            reference_quantity, name="reference_quantity"
        )
        elasticity_value = require_decimal(
            elasticity, name="elasticity"
        )

        with localcontext() as context:
            context.prec = DECIMAL_PRECISION
            log_intercept = (
                quantity.ln() + elasticity_value * price.ln()
            )

        return cls(
            log_intercept=log_intercept,
            elasticity=elasticity_value,
            r_squared=None,
            observations=0,
        )

    @classmethod
    def from_two_points(
        cls,
        price_1: Decimal | int | float | str,
        quantity_1: Decimal | int | float | str,
        price_2: Decimal | int | float | str,
        quantity_2: Decimal | int | float | str,
    ) -> LogLinearDemand:
        """Fit the unique log-linear demand curve through two points."""
        return cls.fit(
            (price_1, price_2),
            (quantity_1, quantity_2),
        )


def fit_log_linear_demand(
    prices: Iterable[Decimal | int | float | str],
    quantities: Iterable[Decimal | int | float | str],
) -> LogLinearDemand:
    """Fit a log-linear demand curve by ordinary least squares."""
    return LogLinearDemand.fit(prices, quantities)


def log_linear_elasticity(
    price_1: Decimal | int | float | str,
    quantity_1: Decimal | int | float | str,
    price_2: Decimal | int | float | str,
    quantity_2: Decimal | int | float | str,
) -> Decimal:
    """Return constant elasticity from two positive price/quantity points."""
    first_price = _require_positive(price_1, name="price_1")
    first_quantity = _require_positive(quantity_1, name="quantity_1")
    second_price = _require_positive(price_2, name="price_2")
    second_quantity = _require_positive(quantity_2, name="quantity_2")

    with localcontext() as context:
        context.prec = DECIMAL_PRECISION
        log_price_change = second_price.ln() - first_price.ln()
        if log_price_change == 0:
            raise DemandModelError("prices must be distinct")
        log_quantity_change = (
            second_quantity.ln() - first_quantity.ln()
        )
        return -log_quantity_change / log_price_change
