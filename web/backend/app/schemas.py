"""Request and response schemas for the BondEngine web API."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class BondInput(BaseModel):
    """Inputs that define a fixed-rate bullet bond."""

    model_config = ConfigDict(str_strip_whitespace=True)

    issue_date: date
    maturity_date: date
    coupon_rate: Decimal = Field(ge=0)
    frequency: str = "Semi-Annual"
    day_count: str = "30/360 Bond Basis"
    face_value: Decimal = Field(default=Decimal("100"), gt=0)
    currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$")
    business_day_convention: str = "Unadjusted"
    end_of_month: bool = True
    anchor: str = "End"
    holidays: list[date] = Field(default_factory=list)


class CalculateRequest(BaseModel):
    """One price-from-yield or yield-from-price calculation."""

    bond: BondInput
    settlement: date
    mode: Literal["yield", "price"] = "yield"
    yield_rate: Decimal | None = None
    price: Decimal | None = None
    price_type: Literal["clean", "dirty"] = "clean"
    compounding: str | None = None

    @model_validator(mode="after")
    def validate_mode_inputs(self) -> CalculateRequest:
        if self.mode == "yield" and self.yield_rate is None:
            raise ValueError("yield_rate is required when mode is 'yield'")
        if self.mode == "price" and self.price is None:
            raise ValueError("price is required when mode is 'price'")
        if self.price is not None and self.price <= 0:
            raise ValueError("price must be positive")
        return self


class ScheduleRequest(BaseModel):
    """Request for the generated coupon schedule."""

    bond: BondInput


class BondSummary(BaseModel):
    issue_date: date
    maturity_date: date
    coupon_rate: str
    frequency: str
    day_count: str
    face_value: str
    currency: str
    business_day_convention: str
    end_of_month: bool
    anchor: str
    holiday_count: int


class ScheduleRow(BaseModel):
    accrual_start: date
    accrual_end: date
    payment_date: date
    year_fraction: str
    coupon: str
    principal: str
    total: str
    is_stub: bool


class PriceSummary(BaseModel):
    settlement: date
    yield_rate: str
    compounding: str
    accrued_interest: str
    clean_price: str
    dirty_price: str
    present_value_coupons: str
    present_value_principal: str
    clean_price_per_100: str
    dirty_price_per_100: str
    accrued_interest_per_100: str
    iterations: int | None = None
    price_residual: str | None = None


class RiskSummary(BaseModel):
    macaulay_duration: str
    modified_duration: str
    convexity: str
    dv01: str
    price_change_1bp_up: str
    price_change_1bp_down: str


class PriceYieldPoint(BaseModel):
    yield_rate: str
    clean_price: str
    dirty_price: str


class CashFlowPoint(BaseModel):
    payment_date: date
    coupon: str
    principal: str
    present_value: str


class PvBreakdown(BaseModel):
    coupons: str
    principal: str


class Charts(BaseModel):
    price_yield: list[PriceYieldPoint]
    cash_flows: list[CashFlowPoint]
    pv_breakdown: PvBreakdown


class CalculateResponse(BaseModel):
    bond: BondSummary
    schedule: list[ScheduleRow]
    price: PriceSummary
    risk: RiskSummary
    charts: Charts
    assumptions: list[str]
    warnings: list[str]


class ScheduleResponse(BaseModel):
    bond: BondSummary
    schedule: list[ScheduleRow]


class HealthResponse(BaseModel):
    status: str
    version: str
