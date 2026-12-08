"""Service layer that adapts the existing bond engine to the web API."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from bondengine.businessdays import BusinessDayCalendar
from bondengine.curve import CurveError
from bondengine.pricing import (
    Compounding,
    FixedRateBond,
    price_from_yield,
)
from bondengine.risk import risk_metrics
from bondengine.validation import BondEngineError
from bondengine.yieldsolver import yield_from_price

from .schemas import (
    BondInput,
    BondSummary,
    CalculateRequest,
    CalculateResponse,
    CashFlowPoint,
    Charts,
    PriceSummary,
    PriceYieldPoint,
    PvBreakdown,
    RiskSummary,
    ScheduleResponse,
    ScheduleRow,
)


def decimal_string(value: Decimal) -> str:
    """Render a Decimal without scientific notation."""
    return format(value, "f")


def build_bond(inputs: BondInput) -> FixedRateBond:
    """Create a FixedRateBond from API inputs."""
    calendar = BusinessDayCalendar(
        holidays=frozenset(inputs.holidays)
    )
    return FixedRateBond(
        issue_date=inputs.issue_date,
        maturity_date=inputs.maturity_date,
        coupon_rate=inputs.coupon_rate,
        frequency=inputs.frequency,
        day_count=inputs.day_count,
        business_day_convention=inputs.business_day_convention,
        face_value=inputs.face_value,
        business_calendar=calendar,
        end_of_month=inputs.end_of_month,
        anchor=inputs.anchor,
    )


def bond_summary(bond: FixedRateBond, inputs: BondInput) -> BondSummary:
    return BondSummary(
        issue_date=bond.issue_date,
        maturity_date=bond.maturity_date,
        coupon_rate=decimal_string(bond.coupon_rate),
        frequency=str(bond.frequency),
        day_count=str(bond.day_count),
        face_value=decimal_string(bond.face_value),
        currency=inputs.currency,
        business_day_convention=str(bond.business_day_convention),
        end_of_month=bond.end_of_month,
        anchor=str(bond.anchor),
        holiday_count=len(inputs.holidays),
    )


def schedule_rows(bond: FixedRateBond) -> list[ScheduleRow]:
    rows = []
    for period in bond.schedule.periods:
        coupon = period.coupon_amount(
            bond.face_value, bond.coupon_rate
        )
        principal = (
            bond.face_value
            if period.accrual_end == bond.maturity_date
            else Decimal(0)
        )
        rows.append(
            ScheduleRow(
                accrual_start=period.accrual_start,
                accrual_end=period.accrual_end,
                payment_date=period.payment_date,
                year_fraction=decimal_string(period.year_fraction),
                coupon=decimal_string(coupon),
                principal=decimal_string(principal),
                total=decimal_string(coupon + principal),
                is_stub=period.is_stub,
            )
        )
    return rows


def _price_yield_points(
    bond: FixedRateBond,
    settlement: date,
    center: Decimal,
    compounding: Compounding,
) -> list[PriceYieldPoint]:
    span = Decimal("0.03")
    lower = center - span
    upper = center + span

    if compounding is not Compounding.CONTINUOUS:
        periods = compounding.periods_per_year
        assert periods is not None
        minimum = -Decimal(periods) + Decimal("0.001")
        lower = max(lower, minimum)
    if lower >= upper:
        lower = center - Decimal("0.01")
        upper = center + Decimal("0.01")

    points: list[PriceYieldPoint] = []
    steps = 24
    for index in range(steps + 1):
        yield_rate = lower + (upper - lower) * Decimal(index) / Decimal(
            steps
        )
        try:
            result = price_from_yield(
                bond,
                settlement,
                yield_rate,
                compounding=compounding,
            )
        except (BondEngineError, CurveError, ValueError, TypeError):
            continue
        points.append(
            PriceYieldPoint(
                yield_rate=decimal_string(yield_rate),
                clean_price=decimal_string(result.clean_price),
                dirty_price=decimal_string(result.dirty_price),
            )
        )
    if not points:
        result = price_from_yield(
            bond,
            settlement,
            center,
            compounding=compounding,
        )
        points.append(
            PriceYieldPoint(
                yield_rate=decimal_string(center),
                clean_price=decimal_string(result.clean_price),
                dirty_price=decimal_string(result.dirty_price),
            )
        )
    return points


def _cash_flow_points(
    bond: FixedRateBond,
    result,
) -> list[CashFlowPoint]:
    pv_by_date = {
        flow.payment_date: flow.present_value
        for flow in result.cash_flows
    }
    points = []
    for period in bond.schedule.periods:
        present_value = pv_by_date.get(period.payment_date)
        if present_value is None:
            continue
        coupon = period.coupon_amount(
            bond.face_value, bond.coupon_rate
        )
        principal = (
            bond.face_value
            if period.accrual_end == bond.maturity_date
            else Decimal(0)
        )
        points.append(
            CashFlowPoint(
                payment_date=period.payment_date,
                coupon=decimal_string(coupon),
                principal=decimal_string(principal),
                present_value=decimal_string(present_value),
            )
        )
    return points


def _assumptions(request: CalculateRequest) -> list[str]:
    compounding = request.compounding or "bond coupon frequency"
    return [
        (
            "Accrual dates are unadjusted; payment dates use "
            f"{request.bond.business_day_convention}. "
            "Discounting uses the bond day count to the adjusted "
            "payment date."
        ),
        (
            "30/360 is the ISDA Bond Basis convention. NASD/SIA "
            "end-of-February rules are not applied."
        ),
        (
            "Clean price equals dirty price minus accrued interest. "
            "Ex-coupon trading is not modelled."
        ),
        f"Yield compounding: {compounding}.",
        (
            f"{len(request.bond.holidays)} explicit holiday date(s) "
            "supplied; no country calendar is inferred."
        ),
    ]


def calculate(request: CalculateRequest) -> CalculateResponse:
    bond = build_bond(request.bond)
    iterations: int | None = None
    residual: Decimal | None = None

    if request.mode == "yield":
        if request.yield_rate is None:
            raise ValueError("yield_rate is required")
        price_result = price_from_yield(
            bond,
            request.settlement,
            request.yield_rate,
            compounding=request.compounding,
        )
    else:
        if request.price is None:
            raise ValueError("price is required")
        solved = yield_from_price(
            bond,
            request.settlement,
            request.price,
            price_type=request.price_type,
            compounding=request.compounding,
        )
        price_result = solved.price
        iterations = solved.iterations
        residual = solved.price_residual

    risk = risk_metrics(
        bond,
        request.settlement,
        price_result.yield_rate,
        compounding=price_result.compounding,
    )

    warnings: list[str] = []
    if price_result.clean_price < 0:
        warnings.append(
            "The clean price is negative at this yield. Check the "
            "yield and compounding convention."
        )
    if price_result.yield_rate < 0:
        warnings.append(
            "The calculated yield is negative. Check the price and "
            "compounding convention."
        )

    return CalculateResponse(
        bond=bond_summary(bond, request.bond),
        schedule=schedule_rows(bond),
        price=PriceSummary(
            settlement=price_result.settlement,
            yield_rate=decimal_string(price_result.yield_rate),
            compounding=str(price_result.compounding),
            accrued_interest=decimal_string(
                price_result.accrued_interest
            ),
            clean_price=decimal_string(price_result.clean_price),
            dirty_price=decimal_string(price_result.dirty_price),
            present_value_coupons=decimal_string(
                price_result.present_value_coupons
            ),
            present_value_principal=decimal_string(
                price_result.present_value_principal
            ),
            clean_price_per_100=decimal_string(
                price_result.clean_price_per_100
            ),
            dirty_price_per_100=decimal_string(
                price_result.dirty_price_per_100
            ),
            accrued_interest_per_100=decimal_string(
                price_result.accrued_interest_per_100
            ),
            iterations=iterations,
            price_residual=(
                None if residual is None else decimal_string(residual)
            ),
        ),
        risk=RiskSummary(
            macaulay_duration=decimal_string(
                risk.macaulay_duration
            ),
            modified_duration=decimal_string(
                risk.modified_duration
            ),
            convexity=decimal_string(risk.convexity),
            dv01=decimal_string(risk.dv01),
            price_change_1bp_up=decimal_string(
                risk.price_change_1bp_up
            ),
            price_change_1bp_down=decimal_string(
                risk.price_change_1bp_down
            ),
        ),
        charts=Charts(
            price_yield=_price_yield_points(
                bond,
                request.settlement,
                price_result.yield_rate,
                price_result.compounding,
            ),
            cash_flows=_cash_flow_points(bond, price_result),
            pv_breakdown=PvBreakdown(
                coupons=decimal_string(
                    price_result.present_value_coupons
                ),
                principal=decimal_string(
                    price_result.present_value_principal
                ),
            ),
        ),
        assumptions=_assumptions(request),
        warnings=warnings,
    )


def schedule(request: ScheduleRequest) -> ScheduleResponse:
    bond = build_bond(request.bond)
    return ScheduleResponse(
        bond=bond_summary(bond, request.bond),
        schedule=schedule_rows(bond),
    )
