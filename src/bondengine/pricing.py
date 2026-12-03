"""High-precision fixed-rate bond pricing.

The reference pricing path uses Decimal throughout. Cash flows are generated
from unadjusted coupon periods, while discounting is performed to adjusted
payment dates using the bond's day-count convention.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, localcontext
from enum import Enum
from typing import Any

from .businessdays import (
    DEFAULT_CALENDAR,
    BusinessDayCalendar,
    BusinessDayConvention,
)
from .daycount import DECIMAL_PRECISION
from .daycount import year_fraction as calculate_year_fraction
from .models import DayCount, Frequency
from .schedule import (
    CouponSchedule,
    ScheduleAnchor,
    generate_schedule,
)
from .validation import (
    InvalidDateRangeError,
    UnknownConventionError,
    require_date,
    require_decimal,
)


def _normalise_name(value: str) -> str:
    return " ".join(value.strip().upper().replace("_", " ").split())


class Compounding(str, Enum):
    """Yield-compounding conventions."""

    ANNUAL = "Annual"
    SEMIANNUAL = "Semi-Annual"
    QUARTERLY = "Quarterly"
    MONTHLY = "Monthly"
    CONTINUOUS = "Continuous"

    def __str__(self) -> str:
        return self.value

    @property
    def periods_per_year(self) -> int | None:
        """Compounding periods per year, or None for continuous compounding."""
        return _COMPOUNDING_PERIODS[self]

    @classmethod
    def from_frequency(cls, frequency: Frequency | str) -> Compounding:
        """Return the compounding convention matching a coupon frequency."""
        parsed = Frequency.parse(frequency)
        return _COMPOUNDING_BY_FREQUENCY[parsed]

    @classmethod
    def parse(cls, value: Any) -> Compounding:
        """Parse a compounding convention name."""
        if isinstance(value, cls):
            return value
        if not isinstance(value, str):
            raise UnknownConventionError(
                f"unknown compounding convention {value!r}; "
                f"accepted values: {', '.join(member.value for member in cls)}"
            )

        try:
            return _COMPOUNDING_ALIASES[_normalise_name(value)]
        except KeyError:
            raise UnknownConventionError(
                f"unknown compounding convention {value!r}; "
                f"accepted values: {', '.join(member.value for member in cls)}"
            ) from None


_COMPOUNDING_PERIODS: dict[Compounding, int | None] = {
    Compounding.ANNUAL: 1,
    Compounding.SEMIANNUAL: 2,
    Compounding.QUARTERLY: 4,
    Compounding.MONTHLY: 12,
    Compounding.CONTINUOUS: None,
}

_COMPOUNDING_BY_FREQUENCY: dict[Frequency, Compounding] = {
    Frequency.ANNUAL: Compounding.ANNUAL,
    Frequency.SEMIANNUAL: Compounding.SEMIANNUAL,
    Frequency.QUARTERLY: Compounding.QUARTERLY,
    Frequency.MONTHLY: Compounding.MONTHLY,
}

_COMPOUNDING_ALIASES: dict[str, Compounding] = {
    _normalise_name(member.value): member for member in Compounding
}

_COMPOUNDING_ALIASES.update(
    {
        "YEARLY": Compounding.ANNUAL,
        "1": Compounding.ANNUAL,
        "SEMIANNUAL": Compounding.SEMIANNUAL,
        "SEMI ANNUAL": Compounding.SEMIANNUAL,
        "2": Compounding.SEMIANNUAL,
        "QUARTER": Compounding.QUARTERLY,
        "4": Compounding.QUARTERLY,
        "12": Compounding.MONTHLY,
        "CONT": Compounding.CONTINUOUS,
        "CONTINUOUSLY": Compounding.CONTINUOUS,
        "EXP": Compounding.CONTINUOUS,
        "EXPONENTIAL": Compounding.CONTINUOUS,
    }
)


@dataclass(frozen=True, slots=True)
class FixedRateBond:
    """A fixed-rate bullet bond and its generated coupon schedule.

    ``coupon_rate`` is an annual decimal fraction: five percent is
    ``Decimal("0.05")``, not ``5``. Prices and accrued interest are expressed
    in the same currency units as ``face_value``.
    """

    issue_date: date
    maturity_date: date
    coupon_rate: Decimal
    frequency: Frequency | str
    day_count: DayCount | str
    business_day_convention: BusinessDayConvention | str = (
        BusinessDayConvention.UNADJUSTED
    )
    face_value: Decimal = Decimal("100")
    business_calendar: BusinessDayCalendar = DEFAULT_CALENDAR
    end_of_month: bool = True
    anchor: ScheduleAnchor | str = ScheduleAnchor.END
    schedule: CouponSchedule = field(
        init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        issue = require_date(self.issue_date, name="issue_date")
        maturity = require_date(self.maturity_date, name="maturity_date")
        coupon_rate = require_decimal(
            self.coupon_rate, name="coupon_rate"
        )
        face_value = require_decimal(
            self.face_value, name="face_value"
        )
        parsed_frequency = Frequency.parse(self.frequency)
        parsed_day_count = DayCount.parse(self.day_count)
        parsed_convention = BusinessDayConvention.parse(
            self.business_day_convention
        )
        parsed_anchor = ScheduleAnchor.parse(self.anchor)

        if maturity <= issue:
            raise InvalidDateRangeError(
                "maturity_date must be later than issue_date"
            )
        if coupon_rate < 0:
            raise ValueError("coupon_rate must not be negative")
        if face_value <= 0:
            raise ValueError("face_value must be positive")
        if not isinstance(self.business_calendar, BusinessDayCalendar):
            raise TypeError(
                "business_calendar must be a BusinessDayCalendar"
            )
        if not isinstance(self.end_of_month, bool):
            raise TypeError("end_of_month must be a boolean")

        schedule = generate_schedule(
            issue,
            maturity,
            parsed_frequency,
            parsed_day_count,
            parsed_convention,
            business_calendar=self.business_calendar,
            end_of_month=self.end_of_month,
            anchor=parsed_anchor,
        )

        object.__setattr__(self, "issue_date", issue)
        object.__setattr__(self, "maturity_date", maturity)
        object.__setattr__(self, "coupon_rate", coupon_rate)
        object.__setattr__(self, "face_value", face_value)
        object.__setattr__(self, "frequency", parsed_frequency)
        object.__setattr__(self, "day_count", parsed_day_count)
        object.__setattr__(
            self, "business_day_convention", parsed_convention
        )
        object.__setattr__(self, "anchor", parsed_anchor)
        object.__setattr__(self, "schedule", schedule)


@dataclass(frozen=True, slots=True)
class CashFlow:
    """An undiscounted coupon and/or principal cash flow."""

    payment_date: date
    accrual_start: date
    accrual_end: date
    accrual_year_fraction: Decimal
    coupon: Decimal
    principal: Decimal
    amount: Decimal


@dataclass(frozen=True, slots=True)
class PricedCashFlow:
    """A cash flow discounted to the settlement date."""

    payment_date: date
    amount: Decimal
    time_to_payment: Decimal
    discount_factor: Decimal
    present_value: Decimal


@dataclass(frozen=True, slots=True)
class BondPriceResult:
    """Clean, dirty, and component values for one yield-pricing calculation."""

    settlement: date
    face_value: Decimal
    yield_rate: Decimal
    compounding: Compounding
    accrued_interest: Decimal
    dirty_price: Decimal
    clean_price: Decimal
    present_value_coupons: Decimal
    present_value_principal: Decimal
    cash_flows: tuple[PricedCashFlow, ...]

    @property
    def price(self) -> Decimal:
        """Market-quoted clean price."""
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


def _validate_settlement(
    bond: FixedRateBond,
    settlement: date,
    *,
    allow_maturity: bool,
) -> date:
    value = require_date(settlement, name="settlement")
    if value < bond.issue_date:
        raise InvalidDateRangeError(
            "settlement must not be earlier than issue_date"
        )
    if value > bond.maturity_date:
        raise InvalidDateRangeError(
            "settlement must not be later than maturity_date"
        )
    if value == bond.maturity_date and not allow_maturity:
        raise InvalidDateRangeError(
            "settlement must be earlier than maturity_date"
        )
    return value


def build_cash_flows(
    bond: FixedRateBond,
    settlement: date,
) -> tuple[CashFlow, ...]:
    """Build future coupon and principal cash flows after settlement.

    Coupon periods ending on or before settlement, and cash flows whose
    adjusted payment date is on or before settlement, are excluded.
    """
    settlement_date = _validate_settlement(
        bond, settlement, allow_maturity=False
    )
    flows = []

    with localcontext() as context:
        context.prec = DECIMAL_PRECISION

        for period in bond.schedule.periods:
            if (
                period.accrual_end <= settlement_date
                or period.payment_date <= settlement_date
            ):
                continue

            coupon = (
                bond.face_value
                * bond.coupon_rate
                * period.year_fraction
            )
            principal = (
                bond.face_value
                if period.accrual_end == bond.maturity_date
                else Decimal(0)
            )
            flows.append(
                CashFlow(
                    payment_date=period.payment_date,
                    accrual_start=period.accrual_start,
                    accrual_end=period.accrual_end,
                    accrual_year_fraction=period.year_fraction,
                    coupon=coupon,
                    principal=principal,
                    amount=coupon + principal,
                )
            )

    return tuple(flows)


def accrued_interest(bond: FixedRateBond, settlement: date) -> Decimal:
    """Return accrued interest at settlement in currency units."""
    settlement_date = _validate_settlement(
        bond, settlement, allow_maturity=True
    )

    with localcontext() as context:
        context.prec = DECIMAL_PRECISION
        return (
            bond.face_value
            * bond.coupon_rate
            * bond.schedule.accrued_year_fraction(settlement_date)
        )


def _discount_factor(
    yield_rate: Decimal,
    years: Decimal,
    compounding: Compounding,
) -> Decimal:
    if compounding is Compounding.CONTINUOUS:
        return (-yield_rate * years).exp()

    periods_per_year = compounding.periods_per_year
    assert periods_per_year is not None
    periods = Decimal(periods_per_year)
    base = Decimal(1) + yield_rate / periods
    if base <= 0:
        raise ValueError(
            "yield_rate is too negative for the requested compounding"
        )
    return base ** (-periods * years)


def price_from_yield(
    bond: FixedRateBond,
    settlement: date,
    yield_rate: Decimal | int | float | str,
    *,
    compounding: Compounding | str | None = None,
) -> BondPriceResult:
    """Price a fixed-rate bond from a yield.

    If ``compounding`` is omitted, the bond's coupon frequency is used.
    Discounting uses the bond's day-count convention from settlement to each
    adjusted payment date. Ex-coupon trading is not modelled.
    """
    settlement_date = _validate_settlement(
        bond, settlement, allow_maturity=False
    )
    yield_value = require_decimal(yield_rate, name="yield_rate")
    compounding_value = (
        Compounding.from_frequency(bond.frequency)
        if compounding is None
        else Compounding.parse(compounding)
    )

    periods_per_year = compounding_value.periods_per_year
    if (
        periods_per_year is not None
        and yield_value <= -Decimal(periods_per_year)
    ):
        raise ValueError(
            "yield_rate is too negative for the requested compounding"
        )

    with localcontext() as context:
        context.prec = DECIMAL_PRECISION

        undiscounted_flows = build_cash_flows(bond, settlement_date)
        priced_flows = []
        present_value_coupons = Decimal(0)
        present_value_principal = Decimal(0)

        for flow in undiscounted_flows:
            years = calculate_year_fraction(
                settlement_date,
                flow.payment_date,
                bond.day_count,
            )
            if years < 0:
                raise InvalidDateRangeError(
                    "cash-flow payment date precedes settlement"
                )

            discount_factor = _discount_factor(
                yield_value, years, compounding_value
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

        return BondPriceResult(
            settlement=settlement_date,
            face_value=bond.face_value,
            yield_rate=yield_value,
            compounding=compounding_value,
            accrued_interest=accrued,
            dirty_price=dirty_price,
            clean_price=clean_price,
            present_value_coupons=present_value_coupons,
            present_value_principal=present_value_principal,
            cash_flows=tuple(priced_flows),
        )
