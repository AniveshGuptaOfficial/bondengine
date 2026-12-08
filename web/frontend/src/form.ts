import type {
  CalculateRequest,
  FormState,
  PresetName,
} from "./types";

export const initialForm: FormState = {
  issueDate: "2022-01-01",
  maturityDate: "2032-01-01",
  settlementDate: "2022-04-01",
  couponPercent: "6",
  frequency: "Semi-Annual",
  dayCount: "30/360 Bond Basis",
  faceValue: "100",
  currency: "USD",
  businessDayConvention: "Unadjusted",
  endOfMonth: true,
  anchor: "End",
  holidays: "",
  mode: "yield",
  yieldPercent: "6",
  price: "100",
  priceType: "clean",
  compounding: "",
};

export const presets: Record<PresetName, Partial<FormState>> = {
  par: {
    couponPercent: "6",
    yieldPercent: "6",
    settlementDate: "2022-01-01",
    mode: "yield",
  },
  premium: {
    couponPercent: "8",
    yieldPercent: "5",
    settlementDate: "2022-04-01",
    mode: "yield",
  },
  discount: {
    couponPercent: "3",
    yieldPercent: "6",
    settlementDate: "2022-04-01",
    mode: "yield",
  },
  mid: {
    couponPercent: "5",
    yieldPercent: "5",
    settlementDate: "2022-04-01",
    mode: "yield",
  },
};

export function parseHolidays(value: string): string[] {
  return value
    .split(/[\s,;]+/)
    .map((item) => item.trim())
    .filter(Boolean);
}

export function toRequest(form: FormState): CalculateRequest {
  return {
    bond: {
      issue_date: form.issueDate,
      maturity_date: form.maturityDate,
      coupon_rate: String(Number(form.couponPercent) / 100),
      frequency: form.frequency,
      day_count: form.dayCount,
      face_value: form.faceValue,
      currency: form.currency,
      business_day_convention: form.businessDayConvention,
      end_of_month: form.endOfMonth,
      anchor: form.anchor,
      holidays: parseHolidays(form.holidays),
    },
    settlement: form.settlementDate,
    mode: form.mode,
    yield_rate:
      form.mode === "yield"
        ? String(Number(form.yieldPercent) / 100)
        : null,
    price: form.mode === "price" ? form.price : null,
    price_type: form.priceType,
    compounding: form.compounding || null,
  };
}
