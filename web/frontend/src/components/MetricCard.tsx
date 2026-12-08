interface MetricCardProps {
  label: string;
  value: string;
  hint?: string;
  tone?: "teal" | "blue" | "amber" | "rose";
}

export function MetricCard({
  label,
  value,
  hint,
  tone = "teal",
}: MetricCardProps) {
  return (
    <div className={`metric-card tone-${tone}`}>
      <span className="metric-label">{label}</span>
      <strong className="metric-value">{value}</strong>
      {hint ? <span className="metric-hint">{hint}</span> : null}
    </div>
  );
}
