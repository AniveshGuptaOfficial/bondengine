export interface BondInput {
  issue_date: string;
  maturity_date: string;
  coupon_rate: string;
  frequency: string;
  day_count: string;
  face_value: string;
  currency: string;
  business_day_convention: string;
  end_of_month: boolean;
  anchor: string;
  holidays: string[];
}

export interface CalculateRequest {
  bond: BondInput;
  settlement: string;
  mode: "yield" | "price";
  yield_rate: string | null;
  price: string | null;
  price_type: "clean" | "dirty";
  compounding: string | null;
}

export interface BondSummary {
  issue_date: string;
  maturity_date: string;
  coupon_rate: string;
  frequency: string;
  day_count: string;
  face_value: string;
  currency: string;
  business_day_convention: string;
  end_of_month: boolean;
  anchor: string;
  holiday_count: number;
}

export interface ScheduleRow {
  accrual_start: string;
  accrual_end: string;
  payment_date: string;
  year_fraction: string;
  coupon: string;
  principal: string;
  total: string;
  is_stub: boolean;
}

export interface PriceSummary {
  settlement: string;
  yield_rate: string;
  compounding: string;
  accrued_interest: string;
  clean_price: string;
  dirty_price: string;
  present_value_coupons: string;
  present_value_principal: string;
  clean_price_per_100: string;
  dirty_price_per_100: string;
  accrued_interest_per_100: string;
  iterations: number | null;
  price_residual: string | null;
}

export interface RiskSummary {
  macaulay_duration: string;
  modified_duration: string;
  convexity: string;
  dv01: string;
  price_change_1bp_up: string;
  price_change_1bp_down: string;
}

export interface PriceYieldPoint {
  yield_rate: string;
  clean_price: string;
  dirty_price: string;
}

export interface CashFlowPoint {
  payment_date: string;
  coupon: string;
  principal: string;
  present_value: string;
}

export interface PvBreakdown {
  coupons: string;
  principal: string;
}

export interface Charts {
  price_yield: PriceYieldPoint[];
  cash_flows: CashFlowPoint[];
  pv_breakdown: PvBreakdown;
}

export interface CalculateResponse {
  bond: BondSummary;
  schedule: ScheduleRow[];
  price: PriceSummary;
  risk: RiskSummary;
  charts: Charts;
  assumptions: string[];
  warnings: string[];
}

export interface FormState {
  issueDate: string;
  maturityDate: string;
  settlementDate: string;
  couponPercent: string;
  frequency: string;
  dayCount: string;
  faceValue: string;
  currency: string;
  businessDayConvention: string;
  endOfMonth: boolean;
  anchor: string;
  holidays: string;
  mode: "yield" | "price";
  yieldPercent: string;
  price: string;
  priceType: "clean" | "dirty";
  compounding: string;
}

export type PresetName = "par" | "premium" | "discount" | "mid";
