"""Unit tests for coupon schedule generation."""

from datetime import date
from decimal import Decimal

import pytest

from bondengine.businessdays import (
    BusinessDayCalendar,
    BusinessDayConvention,
)
from bondengine.daycount import year_fraction
from bondengine.models import DayCount, Frequency
from bondengine.schedule import (
    CouponPeriod,
    ScheduleAnchor,
    generate_schedule,
)
from bondengine.validation import InvalidDateRangeError


@pytest.mark.parametrize(
    ("text", "expected", "months"),
    [
        ("Annual", Frequency.ANNUAL, 12),
        ("yearly", Frequency.ANNUAL, 12),
        ("Semi-Annual", Frequency.SEMIANNUAL, 6),
        ("semi annual", Frequency.SEMIANNUAL, 6),
        ("semiannual", Frequency.SEMIANNUAL, 6),
        ("2", Frequency.SEMIANNUAL, 6),
        ("Quarterly", Frequency.QUARTERLY, 3),
        ("Monthly", Frequency.MONTHLY, 1),
    ],
)
def test_frequency_parse_and_properties(
    text: str, expected: Frequency, months: int
) -> None:
    parsed = Frequency.parse(text)

    assert parsed is expected
    assert str(parsed) == expected.value
    assert parsed.months == months
    assert parsed.periods_per_year == 12 // months


def test_annual_schedule_without_stub() -> None:
    schedule = generate_schedule(
        date(2023, 1, 1),
        date(2026, 1, 1),
        Frequency.ANNUAL,
        DayCount.ACT_ACT_ISDA,
        BusinessDayConvention.UNADJUSTED,
    )

    assert schedule.unadjusted_dates == (
        date(2023, 1, 1),
        date(2024, 1, 1),
        date(2025, 1, 1),
        date(2026, 1, 1),
    )
    assert len(schedule.periods) == 3
    assert all(period.year_fraction == Decimal(1) for period in schedule.periods)
    assert not any(period.is_stub for period in schedule.periods)


def test_semiannual_schedule_uses_end_of_month_rule() -> None:
    schedule = generate_schedule(
        date(2023, 8, 31),
        date(2025, 2, 28),
        "Semi-Annual",
        "ACT/ACT ISDA",
        "Unadjusted",
        end_of_month=True,
    )

    assert schedule.unadjusted_dates == (
        date(2023, 8, 31),
        date(2024, 2, 29),
        date(2024, 8, 31),
        date(2025, 2, 28),
    )
    assert not any(period.is_stub for period in schedule.periods)


def test_end_of_month_rule_can_be_disabled() -> None:
    schedule = generate_schedule(
        date(2023, 8, 31),
        date(2025, 2, 28),
        Frequency.SEMIANNUAL,
        DayCount.ACT_365F,
        BusinessDayConvention.UNADJUSTED,
        end_of_month=False,
    )

    assert schedule.unadjusted_dates == (
        date(2023, 8, 31),
        date(2024, 2, 28),
        date(2024, 8, 28),
        date(2025, 2, 28),
    )
    assert schedule.periods[0].is_stub
    assert not any(period.is_stub for period in schedule.periods[1:])


def test_first_stub_when_anchored_to_maturity() -> None:
    schedule = generate_schedule(
        date(2024, 3, 15),
        date(2025, 12, 31),
        Frequency.SEMIANNUAL,
        DayCount.ACT_365F,
        BusinessDayConvention.UNADJUSTED,
    )

    assert schedule.unadjusted_dates == (
        date(2024, 3, 15),
        date(2024, 6, 30),
        date(2024, 12, 31),
        date(2025, 6, 30),
        date(2025, 12, 31),
    )
    assert [period.is_stub for period in schedule.periods] == [
        True,
        False,
        False,
        False,
    ]


def test_final_stub_when_anchored_to_start() -> None:
    schedule = generate_schedule(
        date(2024, 1, 15),
        date(2025, 3, 1),
        Frequency.SEMIANNUAL,
        DayCount.ACT_365F,
        BusinessDayConvention.UNADJUSTED,
        anchor=ScheduleAnchor.START,
    )

    assert schedule.unadjusted_dates == (
        date(2024, 1, 15),
        date(2024, 7, 15),
        date(2025, 1, 15),
        date(2025, 3, 1),
    )
    assert [period.is_stub for period in schedule.periods] == [
        False,
        False,
        True,
    ]


def test_payment_dates_are_adjusted_but_accrual_dates_are_not() -> None:
    calendar = BusinessDayCalendar(holidays={date(2025, 1, 1)})
    schedule = generate_schedule(
        date(2023, 1, 1),
        date(2025, 1, 1),
        Frequency.ANNUAL,
        DayCount.ACT_365F,
        BusinessDayConvention.FOLLOWING,
        business_calendar=calendar,
    )

    assert schedule.unadjusted_dates == (
        date(2023, 1, 1),
        date(2024, 1, 1),
        date(2025, 1, 1),
    )
    assert schedule.payment_dates == (
        date(2024, 1, 1),
        date(2025, 1, 2),
    )


def test_modified_following_can_move_payment_backwards() -> None:
    schedule = generate_schedule(
        date(2023, 3, 31),
        date(2024, 3, 31),
        Frequency.SEMIANNUAL,
        DayCount.ACT_365F,
        BusinessDayConvention.MODIFIED_FOLLOWING,
    )

    assert schedule.payment_dates == (
        date(2023, 9, 29),
        date(2024, 3, 29),
    )


def test_full_coupon_year_has_total_fraction_of_one() -> None:
    schedule = generate_schedule(
        date(2023, 1, 31),
        date(2024, 1, 31),
        Frequency.SEMIANNUAL,
        DayCount.THIRTY_360_BOND,
        BusinessDayConvention.UNADJUSTED,
    )

    assert [period.year_fraction for period in schedule.periods] == [
        Decimal("0.5"),
        Decimal("0.5"),
    ]
    assert schedule.total_year_fraction == Decimal(1)


def test_stub_schedule_total_fraction_matches_direct_calculation() -> None:
    start = date(2024, 3, 15)
    maturity = date(2025, 12, 31)
    schedule = generate_schedule(
        start,
        maturity,
        Frequency.SEMIANNUAL,
        DayCount.ACT_365F,
        BusinessDayConvention.UNADJUSTED,
    )

    assert schedule.total_year_fraction == year_fraction(
        start, maturity, DayCount.ACT_365F
    )


def test_period_containing_and_accrued_fraction() -> None:
    schedule = generate_schedule(
        date(2024, 1, 1),
        date(2026, 1, 1),
        Frequency.ANNUAL,
        DayCount.ACT_365F,
        BusinessDayConvention.UNADJUSTED,
    )

    assert schedule.period_containing(date(2024, 6, 1)) == schedule.periods[0]
    assert schedule.period_containing(date(2025, 1, 1)) == schedule.periods[1]
    assert schedule.accrued_year_fraction(date(2024, 1, 1)) == Decimal(0)
    assert schedule.accrued_year_fraction(date(2025, 1, 1)) == Decimal(0)
    assert schedule.accrued_year_fraction(date(2026, 1, 1)) == Decimal(0)
    assert schedule.accrued_year_fraction(date(2024, 7, 1)) == (
        Decimal(182) / Decimal(365)
    )


def test_coupon_amount_uses_period_year_fraction() -> None:
    schedule = generate_schedule(
        date(2023, 1, 1),
        date(2024, 1, 1),
        Frequency.ANNUAL,
        DayCount.ACT_365F,
        BusinessDayConvention.UNADJUSTED,
    )

    assert schedule.periods[0].coupon_amount(
        Decimal("1000"), Decimal("0.05")
    ) == Decimal("50")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Start", ScheduleAnchor.START),
        ("forward", ScheduleAnchor.START),
        ("issue", ScheduleAnchor.START),
        ("End", ScheduleAnchor.END),
        ("backward", ScheduleAnchor.END),
        ("maturity", ScheduleAnchor.END),
    ],
)
def test_schedule_anchor_parse(
    text: str, expected: ScheduleAnchor
) -> None:
    assert ScheduleAnchor.parse(text) is expected


def test_period_containing_rejects_outside_date() -> None:
    schedule = generate_schedule(
        date(2024, 1, 1),
        date(2025, 1, 1),
        Frequency.ANNUAL,
        DayCount.ACT_365F,
        BusinessDayConvention.UNADJUSTED,
    )

    with pytest.raises(InvalidDateRangeError):
        schedule.period_containing(date(2023, 12, 31))


def test_coupon_period_validation() -> None:
    with pytest.raises(ValueError):
        CouponPeriod(
            accrual_start=date(2024, 1, 1),
            accrual_end=date(2024, 1, 1),
            payment_date=date(2024, 1, 1),
            year_fraction=Decimal("0.5"),
        )

    with pytest.raises(ValueError):
        CouponPeriod(
            accrual_start=date(2024, 1, 1),
            accrual_end=date(2024, 7, 1),
            payment_date=date(2024, 7, 1),
            year_fraction=Decimal(0),
        )
