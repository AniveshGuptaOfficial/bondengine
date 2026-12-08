"""Vectorised batch pricing for fixed-rate bonds.

The exact reference path in :mod:`bondengine.pricing` remains Decimal based.
This module compiles each bond's future cash flows once, converts the
resulting times and amounts to ``float64``, and uses NumPy to price many bonds
or many yield scenarios together. Results are therefore approximate at roughly
double-precision accuracy and should be checked against the Decimal path when
exactness is required.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Iterable, Sequence

import numpy as np

from .curve import (
    CurveError,
    InterpolationMethod,
    ZeroCurve,
)
from .daycount import year_fraction
from .models import DayCount
from .pricing import (
    Compounding,
    FixedRateBond,
    accrued_interest,
    build_cash_flows,
)
from .validation import InvalidDateRangeError, require_date


@dataclass(frozen=True, slots=True)
class BatchPriceResult:
    """Vectorised clean/dirty prices and their components.

    ``clean_prices``, ``dirty_prices``, ``present_value_coupons``, and
    ``present_value_principal`` have shape ``(bonds,)`` for a single yield per
    bond, or ``(bonds, scenarios)`` for a scenario matrix. ``accrued_interest``
    and ``face_values`` are always one-dimensional with one entry per bond.
    """

    clean_prices: np.ndarray
    dirty_prices: np.ndarray
    accrued_interest: np.ndarray
    present_value_coupons: np.ndarray
    present_value_principal: np.ndarray
    yields: np.ndarray | None
    settlements: tuple[date, ...]
    face_values: np.ndarray
    compounding: tuple[Compounding, ...]
    curve_reference_date: date | None = None

    def __post_init__(self) -> None:
        price_fields = (
            "clean_prices",
            "dirty_prices",
            "present_value_coupons",
            "present_value_principal",
        )
        for name in price_fields:
            value = getattr(self, name)
            if not isinstance(value, np.ndarray):
                object.__setattr__(self, name, np.asarray(value))
        for name in ("accrued_interest", "face_values"):
            value = getattr(self, name)
            if not isinstance(value, np.ndarray):
                object.__setattr__(self, name, np.asarray(value))
        if self.yields is not None and not isinstance(
            self.yields, np.ndarray
        ):
            object.__setattr__(self, "yields", np.asarray(self.yields))

        if self.clean_prices.ndim not in (1, 2):
            raise ValueError("price arrays must be one- or two-dimensional")
        if self.clean_prices.shape != self.dirty_prices.shape:
            raise ValueError("clean and dirty price shapes must match")
        if self.clean_prices.shape != self.present_value_coupons.shape:
            raise ValueError("price and coupon-value shapes must match")
        if self.clean_prices.shape != self.present_value_principal.shape:
            raise ValueError("price and principal-value shapes must match")
        if (
            self.yields is not None
            and self.clean_prices.shape != self.yields.shape
        ):
            raise ValueError("price and yield shapes must match")

        bond_count = self.clean_prices.shape[0]
        if self.accrued_interest.shape != (bond_count,):
            raise ValueError("accrued_interest must have one value per bond")
        if self.face_values.shape != (bond_count,):
            raise ValueError("face_values must have one value per bond")
        if len(self.settlements) != bond_count:
            raise ValueError("settlements must have one value per bond")
        if len(self.compounding) != bond_count:
            raise ValueError("compounding must have one value per bond")

    @property
    def price(self) -> np.ndarray:
        """Alias for the clean-price array."""
        return self.clean_prices

    @property
    def shape(self) -> tuple[int, ...]:
        return self.clean_prices.shape

    @property
    def bond_count(self) -> int:
        return self.clean_prices.shape[0]

    @property
    def scenario_count(self) -> int:
        if self.clean_prices.ndim == 1:
            return 1
        return self.clean_prices.shape[1]

    def __len__(self) -> int:
        return self.bond_count

    def _per_100(self, values: np.ndarray) -> np.ndarray:
        reshape = (self.bond_count,) + (1,) * (values.ndim - 1)
        return values / self.face_values.reshape(reshape) * 100.0

    @property
    def clean_prices_per_100(self) -> np.ndarray:
        return self._per_100(self.clean_prices)

    @property
    def dirty_prices_per_100(self) -> np.ndarray:
        return self._per_100(self.dirty_prices)

    @property
    def accrued_interest_per_100(self) -> np.ndarray:
        return self.accrued_interest / self.face_values * 100.0


@dataclass(frozen=True, slots=True)
class _FloatCurve:
    """Float mirror of a :class:`ZeroCurve` for vectorised discounting."""

    reference_date: date
    day_count: DayCount
    tenors: np.ndarray
    rates: np.ndarray
    log_discounts: np.ndarray
    interpolation: InterpolationMethod
    continuous: bool
    periods_per_year: float

    @classmethod
    def from_curve(cls, curve: ZeroCurve) -> _FloatCurve:
        tenors = np.array(
            [float(tenor) for tenor in curve.tenors],
            dtype=np.float64,
        )
        rates = np.array(
            [float(rate) for rate in curve.zero_rates],
            dtype=np.float64,
        )
        log_discounts = np.array(
            [
                float(curve.discount_factor_at(tenor).ln())
                for tenor in curve.tenors
            ],
            dtype=np.float64,
        )
        periods_per_year = curve.compounding.periods_per_year
        return cls(
            reference_date=curve.reference_date,
            day_count=curve.day_count,
            tenors=tenors,
            rates=rates,
            log_discounts=log_discounts,
            interpolation=curve.interpolation,
            continuous=curve.compounding is Compounding.CONTINUOUS,
            periods_per_year=(
                0.0
                if periods_per_year is None
                else float(periods_per_year)
            ),
        )

    def _from_rates(
        self, rates: np.ndarray, tenors: np.ndarray
    ) -> np.ndarray:
        if self.continuous:
            return np.exp(-rates * tenors)
        base = 1.0 + rates / self.periods_per_year
        if np.any(base <= 0):
            raise CurveError(
                "curve rate is outside the selected compounding domain"
            )
        return np.power(base, -self.periods_per_year * tenors)

    def discount_factors(self, tenors: object) -> np.ndarray:
        """Return discount factors for an array of curve tenors."""
        values = np.asarray(tenors, dtype=np.float64)
        original_shape = values.shape
        flat = values.reshape(-1)
        if flat.size == 0:
            return np.empty_like(values)
        if np.any(flat < 0):
            raise ValueError("curve tenors must not be negative")

        if self.interpolation is InterpolationMethod.LINEAR_ZERO:
            rates = np.interp(flat, self.tenors, self.rates)
            result = self._from_rates(rates, flat)
        else:
            result = np.empty_like(flat)
            below = flat <= self.tenors[0]
            above = flat >= self.tenors[-1]
            inside = ~(below | above)
            if np.any(below):
                result[below] = self._from_rates(
                    np.full(np.count_nonzero(below), self.rates[0]),
                    flat[below],
                )
            if np.any(above):
                result[above] = self._from_rates(
                    np.full(np.count_nonzero(above), self.rates[-1]),
                    flat[above],
                )
            if np.any(inside):
                result[inside] = np.exp(
                    np.interp(
                        flat[inside],
                        self.tenors,
                        self.log_discounts,
                    )
                )

        return result.reshape(original_shape)


@dataclass(frozen=True, slots=True)
class _CompiledBond:
    bond: FixedRateBond
    settlement: date
    accrued_interest: float
    face_value: float
    times: np.ndarray
    coupons: np.ndarray
    principals: np.ndarray
    payment_dates: tuple[date, ...]
    periods_per_year: float
    compounding: Compounding


def _parse_compounding(
    bonds: tuple[FixedRateBond, ...],
    compounding: Compounding | str | Sequence[Compounding | str] | None,
) -> tuple[Compounding, ...]:
    if compounding is None:
        return tuple(
            Compounding.from_frequency(bond.frequency) for bond in bonds
        )
    if isinstance(compounding, (str, Compounding)):
        parsed = Compounding.parse(compounding)
        return (parsed,) * len(bonds)

    values = tuple(compounding)
    if len(values) != len(bonds):
        raise ValueError(
            "compounding must provide one convention per bond"
        )
    return tuple(Compounding.parse(value) for value in values)


def _compile_bond(
    bond: FixedRateBond,
    settlement: date,
    compounding: Compounding,
) -> _CompiledBond:
    flows = build_cash_flows(bond, settlement)
    times = np.fromiter(
        (
            float(
                year_fraction(
                    settlement, flow.payment_date, bond.day_count
                )
            )
            for flow in flows
        ),
        dtype=np.float64,
        count=len(flows),
    )
    coupons = np.fromiter(
        (float(flow.coupon) for flow in flows),
        dtype=np.float64,
        count=len(flows),
    )
    principals = np.fromiter(
        (float(flow.principal) for flow in flows),
        dtype=np.float64,
        count=len(flows),
    )
    periods_per_year = compounding.periods_per_year
    return _CompiledBond(
        bond=bond,
        settlement=settlement,
        accrued_interest=float(accrued_interest(bond, settlement)),
        face_value=float(bond.face_value),
        times=times,
        coupons=coupons,
        principals=principals,
        payment_dates=tuple(flow.payment_date for flow in flows),
        periods_per_year=(
            0.0
            if periods_per_year is None
            else float(periods_per_year)
        ),
        compounding=compounding,
    )


class BatchPricer:
    """Compile a set of bonds and price them with vectorised float arithmetic.

    ``settlements`` may be one date (broadcast to every bond) or one date per
    bond. ``compounding`` may be omitted, a single convention for every bond,
    or one convention per bond.
    """

    def __init__(
        self,
        bonds: Iterable[FixedRateBond],
        settlements: date | Iterable[date],
        *,
        compounding: (
            Compounding | str | Sequence[Compounding | str] | None
        ) = None,
    ) -> None:
        bond_values = tuple(bonds)
        if any(not isinstance(bond, FixedRateBond) for bond in bond_values):
            raise TypeError("every bond must be a FixedRateBond")

        bond_count = len(bond_values)
        if isinstance(settlements, date):
            settlement_values = (require_date(settlements),) * bond_count
        else:
            settlement_values = tuple(settlements)
            if len(settlement_values) != bond_count:
                raise ValueError(
                    "settlements must provide one date per bond"
                )
            settlement_values = tuple(
                require_date(value, name="settlement")
                for value in settlement_values
            )

        compounding_values = _parse_compounding(
            bond_values, compounding
        )
        compile_cache: dict[
            tuple[FixedRateBond, date, Compounding], _CompiledBond
        ] = {}
        compiled_list: list[_CompiledBond] = []
        for bond, settlement, convention in zip(
            bond_values, settlement_values, compounding_values
        ):
            cache_key = (bond, settlement, convention)
            item = compile_cache.get(cache_key)
            if item is None:
                item = _compile_bond(bond, settlement, convention)
                compile_cache[cache_key] = item
            compiled_list.append(item)
        compiled = tuple(compiled_list)

        max_cash_flows = max(
            (len(item.times) for item in compiled), default=0
        )
        times = np.zeros((bond_count, max_cash_flows), dtype=np.float64)
        coupons = np.zeros_like(times)
        principals = np.zeros_like(times)
        mask = np.zeros((bond_count, max_cash_flows), dtype=bool)
        for index, item in enumerate(compiled):
            count = len(item.times)
            times[index, :count] = item.times
            coupons[index, :count] = item.coupons
            principals[index, :count] = item.principals
            mask[index, :count] = True

        self._bonds = bond_values
        self._settlements = settlement_values
        self._compounding = compounding_values
        self._compiled = compiled
        self._times = times
        self._coupons = coupons
        self._principals = principals
        self._mask = mask
        self._accrued = np.fromiter(
            (item.accrued_interest for item in compiled),
            dtype=np.float64,
            count=bond_count,
        )
        self._face_values = np.fromiter(
            (item.face_value for item in compiled),
            dtype=np.float64,
            count=bond_count,
        )
        self._periods_per_year = np.fromiter(
            (item.periods_per_year for item in compiled),
            dtype=np.float64,
            count=bond_count,
        )
        self._continuous = self._periods_per_year == 0.0

    @property
    def bonds(self) -> tuple[FixedRateBond, ...]:
        return self._bonds

    @property
    def settlements(self) -> tuple[date, ...]:
        return self._settlements

    @property
    def compounding(self) -> tuple[Compounding, ...]:
        return self._compounding

    @property
    def max_cash_flows(self) -> int:
        return self._times.shape[1]

    def __len__(self) -> int:
        return len(self._bonds)

    def _prepare_yields(
        self,
        yields: object,
        *,
        scenarios: bool,
    ) -> tuple[np.ndarray, bool]:
        try:
            array = np.asarray(yields, dtype=np.float64)
        except (TypeError, ValueError):
            try:
                array = np.asarray(tuple(yields), dtype=np.float64)
            except (TypeError, ValueError) as exc:
                raise TypeError(
                    "yields must be numeric values"
                ) from exc

        bond_count = len(self._bonds)
        squeeze = False
        if array.ndim == 0:
            value = float(array)
            if scenarios:
                array = np.full((bond_count, 1), value, dtype=np.float64)
            else:
                array = np.full((bond_count,), value, dtype=np.float64)
                squeeze = True
        elif array.ndim == 1:
            if scenarios:
                array = np.broadcast_to(
                    array.reshape(1, -1),
                    (bond_count, array.size),
                ).astype(np.float64, copy=True)
            else:
                if array.size != bond_count:
                    raise ValueError(
                        "a one-dimensional yield array must have one "
                        "value per bond"
                    )
                squeeze = True
        elif array.ndim == 2:
            if array.shape[0] == 1:
                array = np.broadcast_to(
                    array, (bond_count, array.shape[1])
                ).astype(np.float64, copy=True)
            elif array.shape[0] != bond_count:
                raise ValueError(
                    "a two-dimensional yield array must have one row "
                    "per bond"
                )
        else:
            raise ValueError("yields must be a scalar, vector, or matrix")

        if not np.all(np.isfinite(array)):
            raise ValueError("yields must be finite")
        return array, squeeze

    def _price_matrix(
        self,
        yields: np.ndarray,
        *,
        squeeze: bool,
    ) -> BatchPriceResult:
        if yields.ndim == 1:
            yield_matrix = yields[:, None]
        else:
            yield_matrix = yields

        bond_count, scenario_count = yield_matrix.shape
        periods = self._periods_per_year[:, None]
        continuous = self._continuous[:, None]
        times = self._times

        discrete = ~self._continuous
        if bond_count:
            outside_domain = discrete[:, None] & (
                yield_matrix <= -periods
            )
            if np.any(outside_domain):
                row = int(np.argwhere(outside_domain)[0, 0])
                raise ValueError(
                    "yield for bond "
                    f"{row} is at or below the compounding domain limit"
                )

        present_value_coupons = np.empty(
            (bond_count, scenario_count), dtype=np.float64
        )
        present_value_principal = np.empty_like(
            present_value_coupons
        )

        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            for scenario in range(scenario_count):
                scenario_yields = yield_matrix[:, scenario]
                if np.all(self._continuous):
                    discount_factors = np.exp(
                        -scenario_yields[:, None] * times
                    )
                elif not np.any(self._continuous):
                    base = 1.0 + scenario_yields[:, None] / periods
                    discount_factors = np.power(
                        base, -periods * times
                    )
                else:
                    safe_periods = np.where(
                        self._continuous, 1.0, self._periods_per_year
                    )[:, None]
                    base = (
                        1.0
                        + scenario_yields[:, None] / safe_periods
                    )
                    base = np.where(continuous, 1.0, base)
                    discount_factors = np.where(
                        continuous,
                        np.exp(-scenario_yields[:, None] * times),
                        np.power(base, -periods * times),
                    )

                present_value_coupons[:, scenario] = np.sum(
                    np.where(
                        self._mask,
                        self._coupons * discount_factors,
                        0.0,
                    ),
                    axis=1,
                )
                present_value_principal[:, scenario] = np.sum(
                    np.where(
                        self._mask,
                        self._principals * discount_factors,
                        0.0,
                    ),
                    axis=1,
                )

        dirty_prices = (
            present_value_coupons + present_value_principal
        )
        if not np.all(np.isfinite(dirty_prices)):
            raise ValueError("batch pricing produced non-finite prices")

        clean_prices = dirty_prices - self._accrued[:, None]

        if squeeze:
            present_value_coupons = present_value_coupons[:, 0]
            present_value_principal = present_value_principal[:, 0]
            dirty_prices = dirty_prices[:, 0]
            clean_prices = clean_prices[:, 0]
            output_yields = yield_matrix[:, 0]
        else:
            output_yields = yield_matrix

        return BatchPriceResult(
            clean_prices=clean_prices,
            dirty_prices=dirty_prices,
            accrued_interest=self._accrued,
            present_value_coupons=present_value_coupons,
            present_value_principal=present_value_principal,
            yields=output_yields,
            settlements=self._settlements,
            face_values=self._face_values,
            compounding=self._compounding,
        )

    def price_from_yields(self, yields: object) -> BatchPriceResult:
        """Price every bond at a scalar or one yield per bond.

        A scalar is broadcast to all bonds. A one-dimensional array must have
        one value per bond. A two-dimensional array must have one row per bond
        and is treated as a scenario matrix, preserving its second dimension.
        """
        prepared, squeeze = self._prepare_yields(
            yields, scenarios=False
        )
        return self._price_matrix(prepared, squeeze=squeeze)

    def price_scenarios(self, yields: object) -> BatchPriceResult:
        """Price every bond at every supplied scenario yield.

        A scalar or one-dimensional array is broadcast across all bonds. A
        two-dimensional array may have one row per bond, or one row that is
        broadcast to every bond.
        """
        prepared, _ = self._prepare_yields(yields, scenarios=True)
        return self._price_matrix(prepared, squeeze=False)

    def _prepare_spreads(self, spread: object) -> np.ndarray:
        if isinstance(spread, (bool, np.bool_)):
            raise TypeError("spread must be numeric values")
        if isinstance(spread, np.ndarray):
            if np.issubdtype(spread.dtype, np.bool_):
                raise TypeError("spread must be numeric values")
            try:
                array = np.asarray(spread, dtype=np.float64)
            except (TypeError, ValueError) as exc:
                raise TypeError("spread must be numeric values") from exc
        elif isinstance(spread, (str, bytes)):
            try:
                array = np.asarray(float(spread), dtype=np.float64)
            except (TypeError, ValueError) as exc:
                raise TypeError("spread must be numeric values") from exc
        elif hasattr(spread, "__iter__"):
            spread_items = tuple(spread)
            if any(
                isinstance(item, (bool, np.bool_)) for item in spread_items
            ):
                raise TypeError("spread must be numeric values")
            try:
                array = np.asarray(spread_items, dtype=np.float64)
            except (TypeError, ValueError) as exc:
                raise TypeError("spread must be numeric values") from exc
        else:
            try:
                array = np.asarray(spread, dtype=np.float64)
            except (TypeError, ValueError) as exc:
                raise TypeError("spread must be numeric values") from exc

        bond_count = len(self._bonds)
        if array.ndim == 0:
            array = np.full((bond_count,), float(array), dtype=np.float64)
        elif array.ndim == 1:
            if array.size != bond_count:
                raise ValueError(
                    "a one-dimensional spread array must have one "
                    "value per bond"
                )
        else:
            raise ValueError(
                "spread must be a scalar or one-dimensional array"
            )

        if not np.all(np.isfinite(array)):
            raise ValueError("spread must be finite")
        return array

    def price_from_curve(
        self,
        curve: ZeroCurve,
        spread: object = 0.0,
    ) -> BatchPriceResult:
        """Price every bond by discounting its flows on ``curve``.

        Discounting is forward from each bond's settlement date, matching
        :func:`bondengine.curve.price_from_curve`. ``spread`` is an optional
        scalar or per-bond parallel continuous zero-rate spread in decimal
        units. The curve reference date must not be later than any settlement.
        """
        if not isinstance(curve, ZeroCurve):
            raise TypeError("curve must be a ZeroCurve")
        spread_array = self._prepare_spreads(spread)
        for settlement in self._settlements:
            if settlement < curve.reference_date:
                raise InvalidDateRangeError(
                    "settlement must not be earlier than "
                    "curve reference_date"
                )

        float_curve = _FloatCurve.from_curve(curve)
        tenor_cache: dict[date, float] = {}

        def curve_tenor(value: date) -> float:
            cached = tenor_cache.get(value)
            if cached is None:
                cached = float(
                    year_fraction(
                        curve.reference_date, value, curve.day_count
                    )
                )
                tenor_cache[value] = cached
            return cached

        payment_tenors = np.zeros_like(self._times)
        for index, item in enumerate(self._compiled):
            for flow_index, payment_date in enumerate(
                item.payment_dates
            ):
                payment_tenors[index, flow_index] = curve_tenor(
                    payment_date
                )

        settlement_tenors = np.fromiter(
            (curve_tenor(value) for value in self._settlements),
            dtype=np.float64,
            count=len(self._settlements),
        )
        payment_discounts = float_curve.discount_factors(
            payment_tenors
        )
        settlement_discounts = float_curve.discount_factors(
            settlement_tenors
        )
        discount_factors = (
            payment_discounts / settlement_discounts[:, None]
        )
        if np.any(spread_array != 0.0):
            with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                discount_factors = discount_factors * np.exp(
                    -spread_array[:, None]
                    * (payment_tenors - settlement_tenors[:, None])
                )
        if not np.all(
            np.isfinite(np.where(self._mask, discount_factors, 1.0))
        ):
            raise ValueError(
                "batch curve pricing produced non-finite discount factors"
            )

        present_value_coupons = np.sum(
            np.where(
                self._mask,
                self._coupons * discount_factors,
                0.0,
            ),
            axis=1,
        )
        present_value_principal = np.sum(
            np.where(
                self._mask,
                self._principals * discount_factors,
                0.0,
            ),
            axis=1,
        )
        dirty_prices = (
            present_value_coupons + present_value_principal
        )
        if not np.all(np.isfinite(dirty_prices)):
            raise ValueError("batch pricing produced non-finite prices")
        clean_prices = dirty_prices - self._accrued

        return BatchPriceResult(
            clean_prices=clean_prices,
            dirty_prices=dirty_prices,
            accrued_interest=self._accrued,
            present_value_coupons=present_value_coupons,
            present_value_principal=present_value_principal,
            yields=None,
            settlements=self._settlements,
            face_values=self._face_values,
            compounding=self._compounding,
            curve_reference_date=curve.reference_date,
        )

    price = price_from_yields


def price_batch_from_yields(
    bonds: Iterable[FixedRateBond],
    settlements: date | Iterable[date],
    yields: object,
    *,
    compounding: (
        Compounding | str | Sequence[Compounding | str] | None
    ) = None,
) -> BatchPriceResult:
    """Convenience wrapper for :class:`BatchPricer`."""
    return BatchPricer(
        bonds, settlements, compounding=compounding
    ).price_from_yields(yields)


def price_batch_scenarios(
    bonds: Iterable[FixedRateBond],
    settlements: date | Iterable[date],
    yields: object,
    *,
    compounding: (
        Compounding | str | Sequence[Compounding | str] | None
    ) = None,
) -> BatchPriceResult:
    """Convenience wrapper for scenario pricing with :class:`BatchPricer`."""
    return BatchPricer(
        bonds, settlements, compounding=compounding
    ).price_scenarios(yields)


def price_batch_from_curve(
    bonds: Iterable[FixedRateBond],
    settlements: date | Iterable[date],
    curve: ZeroCurve,
    *,
    spread: object = 0.0,
    compounding: (
        Compounding | str | Sequence[Compounding | str] | None
    ) = None,
) -> BatchPriceResult:
    """Convenience wrapper for curve pricing with :class:`BatchPricer`."""
    return BatchPricer(
        bonds, settlements, compounding=compounding
    ).price_from_curve(curve, spread=spread)


price_batch = price_batch_from_yields
batch_price = price_batch_from_yields
