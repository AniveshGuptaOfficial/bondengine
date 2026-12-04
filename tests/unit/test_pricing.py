"""Unit tests for high-precision bond pricing."""

from datetime import date
from decimal import Decimal

import pytest

from bondengine.businessdays import (
    BusinessDayCalendar,
    BusinessDayConvention,
)
from bondengine.models import DayCount, Frequency
from bondengine.pricing import (
    BondPriceResult,
    Compounding,
    FixedRateBond,
    accrued_interest,
    build_cash_flows,
    price_from_yield,
)
from bondengine.validation import UnknownConventionError


def make_bond(
    *,
    face_value: Decimal = Decimal("100"),
    business_day_convention: BusinessDayConvention | str = (
        BusinessDayConvention.UNADJUSTED
    ),
    business_calendar: BusinessDayCalendar | None = None,
) -> FixedRateBond:
    kwargs = {}
    if business_calendar is not None:
        kwargs["business_calendar"] = business_calendar
    return FixedRateBond(
        issue_date=date(2022, 1, 1),
        maturity_date=date(2024, 1, 1),
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.SEMIANNUAL,
        day_count=DayCount.THIRTY_360_BOND,
        business_day_convention=business_day_convention,
        face_value=face_value,
        **kwargs,
    )


@pytest.mark.parametrize(
    ("text", "expected", "periods"),
    [
        ("Annual", Compounding.ANNUAL, 1),
        ("yearly", Compounding.ANNUAL, 1),
        ("Semi-Annual", Compounding.SEMIANNUAL, 2),
        ("semi annual", Compounding.SEMIANNUAL, 2),
        ("semiannual", Compounding.SEMIANNUAL, 2),
        ("2", Compounding.SEMIANNUAL, 2),
        ("Quarterly", Compounding.QUARTERLY, 4),
        ("Monthly", Compounding.MONTHLY, 12),
        ("Continuous", Compounding.CONTINUOUS, None),
        ("cont", Compounding.CONTINUOUS, None),
    ],
)
def test_compounding_parse(
    text: str, expected: Compounding, periods: int | None
) -> None:
    parsed = Compounding.parse(text)

    assert parsed is expected
    assert parsed.periods_per_year == periods


def test_compounding_string_and_non_string_parse() -> None:
    assert str(Compounding.CONTINUOUS) == "Continuous"
    assert Compounding.parse(Compounding.ANNUAL) is Compounding.ANNUAL
    with pytest.raises(UnknownConventionError):
        Compounding.parse(None)


@pytest.mark.parametrize(
    ("frequency", "expected"),
    [
        (Frequency.ANNUAL, Compounding.ANNUAL),
        (Frequency.SEMIANNUAL, Compounding.SEMIANNUAL),
        (Frequency.QUARTERLY, Compounding.QUARTERLY),
        (Frequency.MONTHLY, Compounding.MONTHLY),
    ],
)
def test_compounding_from_frequency(
    frequency: Frequency, expected: Compounding
) -> None:
    assert Compounding.from_frequency(frequency) is expected


def test_bond_normalises_inputs_and_builds_schedule() -> None:
    bond = FixedRateBond(
        issue_date=date(2022, 1, 1),
        maturity_date=date(2024, 1, 1),
        coupon_rate="0.05",
        frequency="semi annual",
        day_count="30/360",
        business_day_convention="modified following",
        face_value="100",
        anchor="maturity",
    )

    assert bond.coupon_rate == Decimal("0.05")
    assert bond.face_value == Decimal("100")
    assert bond.frequency is Frequency.SEMIANNUAL
    assert bond.day_count is DayCount.THIRTY_360_BOND
    assert (
        bond.business_day_convention
        is BusinessDayConvention.MODIFIED_FOLLOWING
    )
    assert len(bond.schedule.periods) == 4


def test_semiannual_par_bond_prices_at_par_on_coupon_date() -> None:
    result = price_from_yield(
        make_bond(), date(2022, 1, 1), Decimal("0.05")
    )

    assert result.dirty_price == Decimal(100)
    assert result.clean_price == Decimal(100)
    assert result.accrued_interest == Decimal(0)
    assert result.compounding is Compounding.SEMIANNUAL
    assert len(result.cash_flows) == 4


def test_annual_par_bond_prices_at_par_on_coupon_date() -> None:
    bond = FixedRateBond(
        issue_date=date(2022, 1, 1),
        maturity_date=date(2024, 1, 1),
        coupon_rate=Decimal("0.05"),
        frequency=Frequency.ANNUAL,
        day_count=DayCount.THIRTY_360_BOND,
    )

    result = price_from_yield(bond, date(2022, 1, 1), Decimal("0.05"))

    assert result.dirty_price == Decimal(100)
    assert result.compounding is Compounding.ANNUAL


def test_zero_coupon_bond_price_matches_closed_form() -> None:
    bond = FixedRateBond(
        issue_date=date(2023, 1, 1),
        maturity_date=date(2024, 1, 1),
        coupon_rate=Decimal(0),
        frequency=Frequency.ANNUAL,
        day_count=DayCount.ACT_365F,
    )

    result = price_from_yield(
        bond, date(2023, 1, 1), Decimal("0.05")
    )
    expected = Decimal(100) / Decimal("1.05")

    assert result.dirty_price == expected
    assert result.clean_price == expected
    assert result.accrued_interest == Decimal(0)
    assert result.cash_flows[0].time_to_payment == Decimal(1)


def test_continuous_compounding_uses_exponential_discounting() -> None:
    bond = FixedRateBond(
        issue_date=date(2023, 1, 1),
        maturity_date=date(2024, 1, 1),
        coupon_rate=Decimal(0),
        frequency=Frequency.ANNUAL,
        day_count=DayCount.ACT_365F,
    )

    result = price_from_yield(
        bond,
        date(2023, 1, 1),
        Decimal("0.05"),
        compounding=Compounding.CONTINUOUS,
    )
    expected = Decimal(100) * Decimal("-0.05").exp()

    assert result.compounding is Compounding.CONTINUOUS
    assert result.dirty_price == expected


def test_mid_period_clean_and_dirty_prices() -> None:
    bond = make_bond()
    settlement = date(2022, 4, 1)

    result = price_from_yield(bond, settlement, Decimal("0.05"))

    assert result.accrued_interest == Decimal("1.25")
    assert result.clean_price == (
        result.dirty_price - result.accrued_interest
    )
    assert result.dirty_price == Decimal(
        "101.2422836565829346662345115"
    )
    assert result.clean_price == Decimal(
        "99.9922836565829346662345115"
    )
    assert len(result.cash_flows) == 4
    assert result.cash_flows[0].payment_date == date(2022, 7, 1)


def test_settlement_on_coupon_date_excludes_same_day_coupon() -> None:
    result = price_from_yield(
        make_bond(), date(2022, 7, 1), Decimal("0.05")
    )

    assert result.accrued_interest == Decimal(0)
    assert len(result.cash_flows) == 3
    assert result.cash_flows[0].payment_date == date(2023, 1, 1)


def test_zero_yield_dirty_price_equals_undiscounted_flows() -> None:
    bond = make_bond()
    settlement = date(2022, 4, 1)
    result = price_from_yield(bond, settlement, Decimal(0))
    undiscounted = build_cash_flows(bond, settlement)

    assert result.dirty_price == sum(
        (flow.amount for flow in undiscounted), start=Decimal(0)
    )
    assert result.clean_price == (
        result.dirty_price - result.accrued_interest
    )


def test_price_components_sum_to_dirty_price() -> None:
    result = price_from_yield(
        make_bond(), date(2022, 4, 1), Decimal("0.05")
    )

    assert (
        result.present_value_coupons + result.present_value_principal
        == result.dirty_price
    )
    assert sum(
        (flow.present_value for flow in result.cash_flows),
        start=Decimal(0),
    ) == result.dirty_price


def test_build_cash_flows_principal_is_only_on_maturity() -> None:
    bond = make_bond()
    flows = build_cash_flows(bond, date(2022, 1, 1))

    assert len(flows) == 4
    assert [flow.principal for flow in flows] == [
        Decimal(0),
        Decimal(0),
        Decimal(0),
        Decimal(100),
    ]
    assert sum(
        (flow.coupon for flow in flows), start=Decimal(0)
    ) == Decimal(10)


def test_accrued_interest_at_issue_mid_period_and_coupon_date() -> None:
    bond = make_bond()

    assert accrued_interest(bond, date(2022, 1, 1)) == Decimal(0)
    assert accrued_interest(bond, date(2022, 4, 1)) == Decimal("1.25")
    assert accrued_interest(bond, date(2022, 7, 1)) == Decimal(0)


def test_face_value_scales_currency_prices() -> None:
    small = price_from_yield(
        make_bond(face_value=Decimal("100")),
        date(2022, 4, 1),
        Decimal("0.05"),
    )
    large = price_from_yield(
        make_bond(face_value=Decimal("1000")),
        date(2022, 4, 1),
        Decimal("0.05"),
    )

    assert abs(large.dirty_price - small.dirty_price * 10) < Decimal(
        "1e-20"
    )
    assert large.dirty_price_per_100 == small.dirty_price_per_100


def test_price_per_100_properties() -> None:
    result = price_from_yield(
        make_bond(face_value=Decimal("50")),
        date(2022, 1, 1),
        Decimal("0.05"),
    )

    assert result.clean_price_per_100 == Decimal(100)
    assert result.dirty_price_per_100 == Decimal(100)
    assert result.accrued_interest_per_100 == Decimal(0)
    assert result.price == result.clean_price


def test_negative_continuous_yield() -> None:
    bond = FixedRateBond(
        issue_date=date(2023, 1, 1),
        maturity_date=date(2024, 1, 1),
        coupon_rate=Decimal(0),
        frequency=Frequency.ANNUAL,
        day_count=DayCount.ACT_365F,
    )

    result = price_from_yield(
        bond,
        date(2023, 1, 1),
        Decimal("-0.02"),
        compounding=Compounding.CONTINUOUS,
    )

    assert result.dirty_price > Decimal(100)
    assert result.dirty_price == Decimal(100) * Decimal("0.02").exp()


def test_float_inputs_are_converted_through_decimal_strings() -> None:
    bond = FixedRateBond(
        issue_date=date(2022, 1, 1),
        maturity_date=date(2024, 1, 1),
        coupon_rate=0.05,
        frequency=Frequency.SEMIANNUAL,
        day_count=DayCount.THIRTY_360_BOND,
        face_value=100.0,
    )

    result = price_from_yield(bond, date(2022, 1, 1), 0.05)

    assert result.dirty_price == Decimal(100)


def test_payment_date_adjustment_changes_price() -> None:
    calendar = BusinessDayCalendar(holidays={date(2024, 1, 1)})
    unadjusted = make_bond()
    following = make_bond(
        business_day_convention=BusinessDayConvention.FOLLOWING,
        business_calendar=calendar,
    )

    unadjusted_result = price_from_yield(
        unadjusted, date(2022, 1, 1), Decimal("0.05")
    )
    following_result = price_from_yield(
        following, date(2022, 1, 1), Decimal("0.05")
    )

    assert following_result.cash_flows[-1].payment_date == date(2024, 1, 2)
    assert following_result.dirty_price < unadjusted_result.dirty_price


def test_result_is_immutable() -> None:
    result = price_from_yield(
        make_bond(), date(2022, 1, 1), Decimal("0.05")
    )

    assert isinstance(result, BondPriceResult)
    with pytest.raises(AttributeError):
        result.clean_price = Decimal(1)
