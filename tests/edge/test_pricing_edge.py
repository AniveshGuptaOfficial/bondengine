"""Edge-case tests for high-precision bond pricing."""

from datetime import date
from decimal import Decimal

import pytest

from bondengine.businessdays import BusinessDayConvention
from bondengine.models import DayCount, Frequency
from bondengine.pricing import (
    Compounding,
    FixedRateBond,
    accrued_interest,
    build_cash_flows,
    price_from_yield,
)
from bondengine.validation import (
    InvalidDateRangeError,
    UnknownConventionError,
)


def make_bond(**overrides: object) -> FixedRateBond:
    values = {
        "issue_date": date(2022, 1, 1),
        "maturity_date": date(2024, 1, 1),
        "coupon_rate": Decimal("0.05"),
        "frequency": Frequency.SEMIANNUAL,
        "day_count": DayCount.THIRTY_360_BOND,
        "business_day_convention": BusinessDayConvention.UNADJUSTED,
    }
    values.update(overrides)
    return FixedRateBond(**values)


@pytest.mark.parametrize(
    ("issue_date", "maturity_date"),
    [
        (date(2024, 1, 2), date(2024, 1, 1)),
        (date(2024, 1, 1), date(2024, 1, 1)),
    ],
)
def test_bond_requires_positive_schedule_range(
    issue_date: date, maturity_date: date
) -> None:
    with pytest.raises(InvalidDateRangeError):
        make_bond(issue_date=issue_date, maturity_date=maturity_date)


@pytest.mark.parametrize("coupon_rate", [Decimal("-0.01"), -1])
def test_negative_coupon_rate_is_rejected(coupon_rate: object) -> None:
    with pytest.raises(ValueError):
        make_bond(coupon_rate=coupon_rate)


@pytest.mark.parametrize("face_value", [Decimal(0), Decimal("-100")])
def test_non_positive_face_value_is_rejected(face_value: Decimal) -> None:
    with pytest.raises(ValueError):
        make_bond(face_value=face_value)


@pytest.mark.parametrize("coupon_rate", ["not-a-number", Decimal("NaN")])
def test_invalid_decimal_coupon_rate_is_rejected(
    coupon_rate: object,
) -> None:
    with pytest.raises(ValueError):
        make_bond(coupon_rate=coupon_rate)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("frequency", "Weekly"),
        ("day_count", "ACT/365A"),
        ("business_day_convention", "Next Good Day"),
        ("anchor", "Sideways"),
    ],
)
def test_invalid_enums_are_rejected(field: str, value: object) -> None:
    with pytest.raises((UnknownConventionError, ValueError)):
        make_bond(**{field: value})


def test_business_calendar_type_is_checked() -> None:
    with pytest.raises(TypeError):
        make_bond(business_calendar="US")


def test_end_of_month_flag_is_checked() -> None:
    with pytest.raises(TypeError):
        make_bond(end_of_month=1)


@pytest.mark.parametrize(
    "settlement",
    [date(2021, 12, 31), date(2024, 1, 1), date(2024, 1, 2)],
)
def test_pricing_rejects_settlement_outside_range(
    settlement: date,
) -> None:
    with pytest.raises(InvalidDateRangeError):
        price_from_yield(make_bond(), settlement, Decimal("0.05"))


def test_accrued_interest_allows_maturity_but_not_later() -> None:
    bond = make_bond()

    assert accrued_interest(bond, date(2024, 1, 1)) == Decimal(0)
    with pytest.raises(InvalidDateRangeError):
        accrued_interest(bond, date(2024, 1, 2))


def test_build_cash_flows_rejects_maturity() -> None:
    with pytest.raises(InvalidDateRangeError):
        build_cash_flows(make_bond(), date(2024, 1, 1))


@pytest.mark.parametrize(
    ("frequency", "yield_rate"),
    [
        (Frequency.ANNUAL, Decimal("-1")),
        (Frequency.SEMIANNUAL, Decimal("-2")),
        (Frequency.QUARTERLY, Decimal("-4")),
    ],
)
def test_yield_at_or_below_minimum_compound_base_is_rejected(
    frequency: Frequency, yield_rate: Decimal
) -> None:
    with pytest.raises(ValueError):
        price_from_yield(
            make_bond(frequency=frequency),
            date(2022, 1, 1),
            yield_rate,
        )


def test_unknown_compounding_is_rejected() -> None:
    with pytest.raises(UnknownConventionError):
        price_from_yield(
            make_bond(),
            date(2022, 1, 1),
            Decimal("0.05"),
            compounding="Simple",
        )


def test_compounding_string_is_accepted() -> None:
    result = price_from_yield(
        make_bond(),
        date(2022, 1, 1),
        Decimal("0.05"),
        compounding="semi annual",
    )

    assert result.compounding is Compounding.SEMIANNUAL


def test_one_day_bond_can_be_priced() -> None:
    bond = FixedRateBond(
        issue_date=date(2024, 1, 1),
        maturity_date=date(2024, 1, 2),
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.ANNUAL,
        day_count=DayCount.THIRTY_360_BOND,
    )

    result = price_from_yield(
        bond, date(2024, 1, 1), Decimal("0.05")
    )

    assert len(result.cash_flows) == 1
    assert result.dirty_price > Decimal(0)
    assert result.cash_flows[0].time_to_payment == (
        Decimal(1) / Decimal(360)
    )


def test_zero_coupon_bond_has_zero_coupon_cash_flows() -> None:
    bond = make_bond(coupon_rate=Decimal(0))
    flows = build_cash_flows(bond, date(2022, 1, 1))

    assert all(flow.coupon == Decimal(0) for flow in flows)
    assert flows[-1].amount == Decimal(100)


def test_nan_yield_is_rejected() -> None:
    with pytest.raises(ValueError):
        price_from_yield(
            make_bond(), date(2022, 1, 1), Decimal("NaN")
        )


def test_high_face_value_prices_are_finite() -> None:
    bond = make_bond(face_value=Decimal("1000000000000"))
    result = price_from_yield(
        bond, date(2022, 1, 1), Decimal("0.05")
    )

    assert result.dirty_price.is_finite()
    assert result.dirty_price == Decimal("1000000000000")
