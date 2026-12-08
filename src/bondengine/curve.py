"""Zero-coupon yield curves, forwards, and direct curve-based pricing.

Curve nodes are annual zero rates expressed as decimal fractions. Interpolation
can be linear in zero rates or log-linear in discount factors (equivalent to
piecewise-constant forward rates). Both are flat-extrapolated in zero-rate
space beyond the supplied nodes.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, DecimalException, localcontext
from enum import Enum
from typing import Any, Iterable

from .daycount import DECIMAL_PRECISION
from .daycount import year_fraction as calculate_year_fraction
from .models import DayCount
from .pricing import (
    Compounding,
    FixedRateBond,
    PricedCashFlow,
    accrued_interest,
    build_cash_flows,
)
from .validation import (
    BondEngineError,
    InvalidDateRangeError,
    UnknownConventionError,
    require_date,
    require_decimal,
)


def _normalise_name(value: str) -> str:
    return " ".join(value.strip().upper().replace("_", " ").split())


class CurveError(BondEngineError):
    """Raised when a curve cannot be constructed or evaluated."""


class InterpolationMethod(str, Enum):
    """Supported one-dimensional curve interpolation schemes."""

    LINEAR_ZERO = "Linear Zero"
    LOG_LINEAR_DISCOUNT = "Log-Linear Discount"

    def __str__(self) -> str:
        return self.value

    @classmethod
    def parse(cls, value: Any) -> InterpolationMethod:
        """Parse an interpolation method name."""
        if isinstance(value, cls):
            return value
        if not isinstance(value, str):
            raise UnknownConventionError(
                f"unknown interpolation method {value!r}; "
                f"accepted values: {', '.join(member.value for member in cls)}"
            )

        try:
            return _INTERPOLATION_ALIASES[_normalise_name(value)]
        except KeyError:
            raise UnknownConventionError(
                f"unknown interpolation method {value!r}; "
                f"accepted values: {', '.join(member.value for member in cls)}"
            ) from None


_INTERPOLATION_ALIASES: dict[str, InterpolationMethod] = {
    _normalise_name(member.value): member for member in InterpolationMethod
}

_INTERPOLATION_ALIASES.update(
    {
        "LINEAR": InterpolationMethod.LINEAR_ZERO,
        "ZERO": InterpolationMethod.LINEAR_ZERO,
        "LINEAR RATE": InterpolationMethod.LINEAR_ZERO,
        "LOG LINEAR DF": InterpolationMethod.LOG_LINEAR_DISCOUNT,
        "LOG LINEAR DISCOUNT FACTOR": InterpolationMethod.LOG_LINEAR_DISCOUNT,
        "FLAT FORWARD": InterpolationMethod.LOG_LINEAR_DISCOUNT,
        "PIECEWISE FLAT FORWARD": InterpolationMethod.LOG_LINEAR_DISCOUNT,
    }
)


def _discount_factor_from_zero_rate(
    zero_rate: Decimal,
    tenor_years: Decimal,
    compounding: Compounding,
) -> Decimal:
    try:
        if compounding is Compounding.CONTINUOUS:
            discount_factor = (-zero_rate * tenor_years).exp()
        else:
            periods_per_year = compounding.periods_per_year
            assert periods_per_year is not None
            periods = Decimal(periods_per_year)
            base = Decimal(1) + zero_rate / periods
            if base <= 0:
                raise CurveError(
                    "zero rate is outside the selected compounding domain"
                )
            discount_factor = base ** (-periods * tenor_years)
    except DecimalException as exc:
        raise CurveError("could not calculate discount factor") from exc

    if not discount_factor.is_finite() or discount_factor <= 0:
        raise CurveError("curve produced a non-positive discount factor")
    return discount_factor


def _zero_rate_from_discount_factor(
    discount_factor: Decimal,
    tenor_years: Decimal,
    compounding: Compounding,
) -> Decimal:
    if tenor_years <= 0:
        raise ValueError("tenor_years must be positive")
    if not discount_factor.is_finite() or discount_factor <= 0:
        raise CurveError("discount factors must be finite and positive")

    try:
        if compounding is Compounding.CONTINUOUS:
            return -discount_factor.ln() / tenor_years

        periods_per_year = compounding.periods_per_year
        assert periods_per_year is not None
        periods = Decimal(periods_per_year)
        return periods * (
            discount_factor ** (-Decimal(1) / (periods * tenor_years))
            - Decimal(1)
        )
    except DecimalException as exc:
        raise CurveError("could not convert discount factor to zero rate") from exc


def _linear_interpolate(
    value: Decimal,
    xs: tuple[Decimal, ...],
    ys: tuple[Decimal, ...],
) -> Decimal:
    if value <= xs[0]:
        return ys[0]
    if value >= xs[-1]:
        return ys[-1]

    index = bisect_right(xs, value) - 1
    if xs[index] == value:
        return ys[index]

    width = xs[index + 1] - xs[index]
    weight = (value - xs[index]) / width
    return ys[index] + (ys[index + 1] - ys[index]) * weight


@dataclass(frozen=True, slots=True)
class CurvePoint:
    """One zero-rate node, with tenor expressed in years."""

    tenor_years: Decimal
    zero_rate: Decimal

    def __post_init__(self) -> None:
        tenor = require_decimal(self.tenor_years, name="tenor_years")
        rate = require_decimal(self.zero_rate, name="zero_rate")
        if tenor <= 0:
            raise CurveError("tenor_years must be positive")
        object.__setattr__(self, "tenor_years", tenor)
        object.__setattr__(self, "zero_rate", rate)


@dataclass(frozen=True, slots=True)
class ZeroCurve:
    """An immutable zero-rate curve anchored to a reference date.

    Tenors are measured from ``reference_date`` using ``day_count``. Values
    outside the node range are extrapolated flat in zero-rate space.
    """

    reference_date: date
    points: tuple[CurvePoint, ...]
    compounding: Compounding = Compounding.CONTINUOUS
    day_count: DayCount = DayCount.ACT_365F
    interpolation: InterpolationMethod = InterpolationMethod.LINEAR_ZERO
    _tenors: tuple[Decimal, ...] = field(
        init=False, repr=False, compare=False
    )
    _rates: tuple[Decimal, ...] = field(
        init=False, repr=False, compare=False
    )
    _discounts: tuple[Decimal, ...] = field(
        init=False, repr=False, compare=False
    )
    _log_discounts: tuple[Decimal, ...] = field(
        init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        reference = require_date(
            self.reference_date, name="reference_date"
        )
        compounding = Compounding.parse(self.compounding)
        day_count = DayCount.parse(self.day_count)
        interpolation = InterpolationMethod.parse(self.interpolation)

        raw_points = tuple(self.points)
        if not raw_points:
            raise CurveError("at least one curve point is required")

        normalised_points = []
        for index, point in enumerate(raw_points):
            if isinstance(point, CurvePoint):
                normalised_points.append(point)
            elif isinstance(point, (tuple, list)) and len(point) == 2:
                normalised_points.append(
                    CurvePoint(point[0], point[1])
                )
            else:
                raise TypeError(
                    f"curve point {index} must be a CurvePoint or a "
                    f"two-item pair"
                )

        normalised_points.sort(key=lambda point: point.tenor_years)
        for previous, current in zip(
            normalised_points, normalised_points[1:]
        ):
            if current.tenor_years == previous.tenor_years:
                raise CurveError(
                    "curve tenors must be unique; duplicate tenor "
                    f"{current.tenor_years}"
                )

        tenors = tuple(point.tenor_years for point in normalised_points)
        rates = tuple(point.zero_rate for point in normalised_points)

        with localcontext() as context:
            context.prec = DECIMAL_PRECISION
            try:
                discounts = tuple(
                    _discount_factor_from_zero_rate(
                        rate, tenor, compounding
                    )
                    for tenor, rate in zip(tenors, rates)
                )
                log_discounts = tuple(
                    discount_factor.ln() for discount_factor in discounts
                )
            except DecimalException as exc:
                raise CurveError("could not construct curve discounts") from exc

        object.__setattr__(self, "reference_date", reference)
        object.__setattr__(self, "compounding", compounding)
        object.__setattr__(self, "day_count", day_count)
        object.__setattr__(self, "interpolation", interpolation)
        object.__setattr__(self, "points", tuple(normalised_points))
        object.__setattr__(self, "_tenors", tenors)
        object.__setattr__(self, "_rates", rates)
        object.__setattr__(self, "_discounts", discounts)
        object.__setattr__(self, "_log_discounts", log_discounts)

    def __len__(self) -> int:
        return len(self.points)

    def __iter__(self):
        return iter(self.points)

    @property
    def tenors(self) -> tuple[Decimal, ...]:
        return self._tenors

    @property
    def zero_rates(self) -> tuple[Decimal, ...]:
        return self._rates

    @classmethod
    def from_rates(
        cls,
        reference_date: date,
        rates: Iterable[tuple[Decimal | int | float | str, Decimal | int | float | str]],
        *,
        compounding: Compounding | str = Compounding.CONTINUOUS,
        day_count: DayCount | str = DayCount.ACT_365F,
        interpolation: InterpolationMethod | str = (
            InterpolationMethod.LINEAR_ZERO
        ),
    ) -> ZeroCurve:
        """Build a curve from ``(tenor_years, zero_rate)`` pairs."""
        return cls(
            reference_date=reference_date,
            points=tuple(
                CurvePoint(tenor, zero_rate)
                for tenor, zero_rate in rates
            ),
            compounding=compounding,
            day_count=day_count,
            interpolation=interpolation,
        )

    @classmethod
    def from_dated_rates(
        cls,
        reference_date: date,
        rates: Iterable[tuple[date, Decimal | int | float | str]],
        *,
        compounding: Compounding | str = Compounding.CONTINUOUS,
        day_count: DayCount | str = DayCount.ACT_365F,
        interpolation: InterpolationMethod | str = (
            InterpolationMethod.LINEAR_ZERO
        ),
    ) -> ZeroCurve:
        """Build a curve from ``(date, zero_rate)`` pairs."""
        reference = require_date(
            reference_date, name="reference_date"
        )
        day_count_value = DayCount.parse(day_count)
        points = []
        for point_date, zero_rate in rates:
            curve_date = require_date(point_date, name="date")
            tenor = calculate_year_fraction(
                reference, curve_date, day_count_value
            )
            points.append(CurvePoint(tenor, zero_rate))

        return cls(
            reference_date=reference,
            points=tuple(points),
            compounding=compounding,
            day_count=day_count_value,
            interpolation=interpolation,
        )

    @classmethod
    def from_discount_factors(
        cls,
        reference_date: date,
        discount_factors: Iterable[
            tuple[Decimal | int | float | str, Decimal | int | float | str]
        ],
        *,
        compounding: Compounding | str = Compounding.CONTINUOUS,
        day_count: DayCount | str = DayCount.ACT_365F,
        interpolation: InterpolationMethod | str = (
            InterpolationMethod.LINEAR_ZERO
        ),
    ) -> ZeroCurve:
        """Build a curve from ``(tenor_years, discount_factor)`` pairs."""
        compounding_value = Compounding.parse(compounding)
        points = []
        with localcontext() as context:
            context.prec = DECIMAL_PRECISION
            for tenor_value, discount_factor in discount_factors:
                tenor = require_decimal(tenor_value, name="tenor_years")
                discount = require_decimal(
                    discount_factor, name="discount_factor"
                )
                if tenor <= 0:
                    raise CurveError("tenor_years must be positive")
                points.append(
                    CurvePoint(
                        tenor,
                        _zero_rate_from_discount_factor(
                            discount, tenor, compounding_value
                        ),
                    )
                )

        return cls(
            reference_date=reference_date,
            points=tuple(points),
            compounding=compounding_value,
            day_count=day_count,
            interpolation=interpolation,
        )

    @classmethod
    def flat(
        cls,
        reference_date: date,
        zero_rate: Decimal | int | float | str,
        *,
        compounding: Compounding | str = Compounding.CONTINUOUS,
        day_count: DayCount | str = DayCount.ACT_365F,
        interpolation: InterpolationMethod | str = (
            InterpolationMethod.LINEAR_ZERO
        ),
    ) -> ZeroCurve:
        """Build a flat zero curve."""
        return cls(
            reference_date=reference_date,
            points=(CurvePoint(Decimal(1), zero_rate),),
            compounding=compounding,
            day_count=day_count,
            interpolation=interpolation,
        )

    def _exact_node_index(self, tenor_years: Decimal) -> int | None:
        index = bisect_left(self._tenors, tenor_years)
        if index < len(self._tenors) and self._tenors[index] == tenor_years:
            return index
        return None

    def tenor_on(self, value: date) -> Decimal:
        """Return the curve tenor for a calendar date."""
        curve_date = require_date(value, name="date")
        if curve_date < self.reference_date:
            raise InvalidDateRangeError(
                "date must not be earlier than curve reference_date"
            )
        return calculate_year_fraction(
            self.reference_date, curve_date, self.day_count
        )

    def zero_rate_at(
        self, tenor_years: Decimal | int | float | str
    ) -> Decimal:
        """Return the interpolated zero rate for a tenor in years.

        At exactly zero tenor the shortest node rate is returned, matching the
        flat extrapolation used below the first node.
        """
        tenor = require_decimal(tenor_years, name="tenor_years")
        if tenor < 0:
            raise ValueError("tenor_years must not be negative")
        if tenor == 0:
            return self._rates[0]

        exact_index = self._exact_node_index(tenor)
        if exact_index is not None:
            return self._rates[exact_index]

        with localcontext() as context:
            context.prec = DECIMAL_PRECISION

            if self.interpolation is InterpolationMethod.LINEAR_ZERO:
                return _linear_interpolate(
                    tenor, self._tenors, self._rates
                )

            discount_factor = self.discount_factor_at(tenor)
            return _zero_rate_from_discount_factor(
                discount_factor, tenor, self.compounding
            )

    def zero_rate_on(self, value: date) -> Decimal:
        """Return the interpolated zero rate for a calendar date."""
        return self.zero_rate_at(self.tenor_on(value))

    def discount_factor_at(
        self, tenor_years: Decimal | int | float | str
    ) -> Decimal:
        """Return the discount factor to a tenor in years."""
        tenor = require_decimal(tenor_years, name="tenor_years")
        if tenor < 0:
            raise ValueError("tenor_years must not be negative")
        if tenor == 0:
            return Decimal(1)

        exact_index = self._exact_node_index(tenor)
        if exact_index is not None:
            return self._discounts[exact_index]

        with localcontext() as context:
            context.prec = DECIMAL_PRECISION

            if self.interpolation is InterpolationMethod.LINEAR_ZERO:
                rate = self.zero_rate_at(tenor)
                return _discount_factor_from_zero_rate(
                    rate, tenor, self.compounding
                )

            if tenor <= self._tenors[0]:
                return _discount_factor_from_zero_rate(
                    self._rates[0], tenor, self.compounding
                )
            if tenor >= self._tenors[-1]:
                return _discount_factor_from_zero_rate(
                    self._rates[-1], tenor, self.compounding
                )

            log_discount = _linear_interpolate(
                tenor, self._tenors, self._log_discounts
            )
            try:
                discount_factor = log_discount.exp()
            except DecimalException as exc:
                raise CurveError("could not calculate discount factor") from exc
            if not discount_factor.is_finite() or discount_factor <= 0:
                raise CurveError(
                    "curve produced a non-positive discount factor"
                )
            return discount_factor

    def discount_factor_on(self, value: date) -> Decimal:
        """Return the discount factor to a calendar date."""
        return self.discount_factor_at(self.tenor_on(value))

    def forward_discount_factor_at(
        self,
        start_years: Decimal | int | float | str,
        end_years: Decimal | int | float | str,
    ) -> Decimal:
        """Return the discount factor from one tenor to a later tenor."""
        start = require_decimal(start_years, name="start_years")
        end = require_decimal(end_years, name="end_years")
        if start < 0 or end < 0:
            raise ValueError("tenors must not be negative")
        if end < start:
            raise ValueError("end_years must not be earlier than start_years")
        if end == start:
            return Decimal(1)

        with localcontext() as context:
            context.prec = DECIMAL_PRECISION
            start_discount = self.discount_factor_at(start)
            end_discount = self.discount_factor_at(end)
            return end_discount / start_discount

    def forward_discount_factor_on(
        self, start: date, end: date
    ) -> Decimal:
        """Return the discount factor between two calendar dates."""
        start_date = require_date(start, name="start")
        end_date = require_date(end, name="end")
        if end_date < start_date:
            raise InvalidDateRangeError(
                "end must not be earlier than start"
            )
        return self.forward_discount_factor_at(
            self.tenor_on(start_date), self.tenor_on(end_date)
        )

    def forward_rate_at(
        self,
        start_years: Decimal | int | float | str,
        end_years: Decimal | int | float | str,
    ) -> Decimal:
        """Return the forward zero rate between two tenors.

        The result uses the curve's compounding convention.
        """
        start = require_decimal(start_years, name="start_years")
        end = require_decimal(end_years, name="end_years")
        if start < 0 or end < 0:
            raise ValueError("tenors must not be negative")
        if end <= start:
            raise ValueError("end_years must be later than start_years")

        with localcontext() as context:
            context.prec = DECIMAL_PRECISION
            start_discount = self.discount_factor_at(start)
            end_discount = self.discount_factor_at(end)
            growth = start_discount / end_discount
            period = end - start
            if growth <= 0 or not growth.is_finite():
                raise CurveError("invalid forward discount factor")

            try:
                if self.compounding is Compounding.CONTINUOUS:
                    return growth.ln() / period

                periods_per_year = self.compounding.periods_per_year
                assert periods_per_year is not None
                periods = Decimal(periods_per_year)
                return periods * (
                    growth ** (Decimal(1) / (periods * period))
                    - Decimal(1)
                )
            except DecimalException as exc:
                raise CurveError(
                    "could not calculate forward rate"
                ) from exc

    def forward_rate_on(self, start: date, end: date) -> Decimal:
        """Return the forward zero rate between two calendar dates."""
        start_date = require_date(start, name="start")
        end_date = require_date(end, name="end")
        if end_date <= start_date:
            raise InvalidDateRangeError(
                "end must be later than start"
            )
        return self.forward_rate_at(
            self.tenor_on(start_date), self.tenor_on(end_date)
        )


@dataclass(frozen=True, slots=True)
class CurvePriceResult:
    """Clean, dirty, and component values for curve-based bond pricing."""

    settlement: date
    face_value: Decimal
    curve_reference_date: date
    accrued_interest: Decimal
    dirty_price: Decimal
    clean_price: Decimal
    present_value_coupons: Decimal
    present_value_principal: Decimal
    cash_flows: tuple[PricedCashFlow, ...]
    spread: Decimal = Decimal(0)

    @property
    def price(self) -> Decimal:
        return self.clean_price

    @property
    def clean_price_per_100(self) -> Decimal:
        return self.clean_price / self.face_value * Decimal(100)

    @property
    def dirty_price_per_100(self) -> Decimal:
        return self.dirty_price / self.face_value * Decimal(100)

    @property
    def accrued_interest_per_100(self) -> Decimal:
        return self.accrued_interest / self.face_value * Decimal(100)


def price_from_curve(
    bond: FixedRateBond,
    settlement: date,
    curve: ZeroCurve,
    spread: Decimal | int | float | str = Decimal(0),
) -> CurvePriceResult:
    """Price a bond by discounting each cash flow on ``curve``.

    ``spread`` is a parallel continuous zero-rate spread (in decimal units,
    e.g. ``Decimal("0.01")`` for 100 bps) applied over the curve's day-count
    period from ``settlement`` to each payment date.
    """
    if not isinstance(curve, ZeroCurve):
        raise TypeError("curve must be a ZeroCurve")
    settlement_date = require_date(settlement, name="settlement")
    spread_value = require_decimal(spread, name="spread")
    if settlement_date < curve.reference_date:
        raise InvalidDateRangeError(
            "settlement must not be earlier than curve reference_date"
        )

    with localcontext() as context:
        context.prec = DECIMAL_PRECISION

        undiscounted_flows = build_cash_flows(bond, settlement_date)
        priced_flows = []
        present_value_coupons = Decimal(0)
        present_value_principal = Decimal(0)
        settlement_tenor = curve.tenor_on(settlement_date)

        for flow in undiscounted_flows:
            years = calculate_year_fraction(
                settlement_date, flow.payment_date, bond.day_count
            )
            discount_factor = curve.forward_discount_factor_on(
                settlement_date, flow.payment_date
            )
            if spread_value != 0:
                curve_period = (
                    curve.tenor_on(flow.payment_date) - settlement_tenor
                )
                try:
                    discount_factor *= (-spread_value * curve_period).exp()
                except DecimalException as exc:
                    raise CurveError(
                        "could not apply spread to discount factor"
                    ) from exc
                if not discount_factor.is_finite() or discount_factor <= 0:
                    raise CurveError(
                        "curve produced a non-positive discount factor"
                    )
            coupon_value = flow.coupon * discount_factor
            principal_value = flow.principal * discount_factor
            present_value = coupon_value + principal_value

            present_value_coupons += coupon_value
            present_value_principal += principal_value
            priced_flows.append(
                PricedCashFlow(
                    payment_date=flow.payment_date,
                    amount=flow.amount,
                    time_to_payment=years,
                    discount_factor=discount_factor,
                    present_value=present_value,
                )
            )

        dirty_price = present_value_coupons + present_value_principal
        accrued = accrued_interest(bond, settlement_date)
        clean_price = dirty_price - accrued

        return CurvePriceResult(
            settlement=settlement_date,
            face_value=bond.face_value,
            curve_reference_date=curve.reference_date,
            accrued_interest=accrued,
            dirty_price=dirty_price,
            clean_price=clean_price,
            present_value_coupons=present_value_coupons,
            present_value_principal=present_value_principal,
            cash_flows=tuple(priced_flows),
            spread=spread_value,
        )
