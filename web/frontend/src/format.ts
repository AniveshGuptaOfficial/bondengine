const numberFormatter = new Intl.NumberFormat("en-US", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export function toNumber(value: string): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

export function formatDecimal(value: string, digits = 2): string {
  const parsed = toNumber(value);
  return parsed.toLocaleString("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function formatPrice(value: string): string {
  return numberFormatter.format(toNumber(value));
}

export function formatPercent(
  value: string,
  digits = 3,
  alreadyPercent = false,
): string {
  const parsed = toNumber(value);
  const percent = alreadyPercent ? parsed : parsed * 100;
  return `${percent.toFixed(digits)}%`;
}

export function formatDate(value: string): string {
  if (!value) return "—";
  const parsed = new Date(`${value}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "2-digit",
  });
}

export function formatDateShort(value: string): string {
  if (!value) return "—";
  const parsed = new Date(`${value}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleDateString("en-US", {
    year: "2-digit",
    month: "short",
  });
}

export function formatCurrency(
  value: string,
  currency: string,
): string {
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency,
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(toNumber(value));
  } catch {
    return `${formatDecimal(value)} ${currency}`;
  }
}
