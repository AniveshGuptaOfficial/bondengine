import type { ScheduleRow } from "../types";
import {
  formatCurrency,
  formatDate,
  formatDecimal,
} from "../format";

interface ScheduleTableProps {
  rows: ScheduleRow[];
  currency: string;
}

export function ScheduleTable({ rows, currency }: ScheduleTableProps) {
  return (
    <div className="table-wrap">
      <table className="schedule-table">
        <thead>
          <tr>
            <th>Accrual start</th>
            <th>Accrual end</th>
            <th>Payment date</th>
            <th>Year fraction</th>
            <th>Coupon</th>
            <th>Principal</th>
            <th>Total</th>
            <th>Stub</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={`${row.accrual_start}-${row.accrual_end}`}>
              <td>{formatDate(row.accrual_start)}</td>
              <td>{formatDate(row.accrual_end)}</td>
              <td>{formatDate(row.payment_date)}</td>
              <td>{formatDecimal(row.year_fraction, 6)}</td>
              <td>{formatCurrency(row.coupon, currency)}</td>
              <td>{formatCurrency(row.principal, currency)}</td>
              <td>{formatCurrency(row.total, currency)}</td>
              <td>
                {row.is_stub ? (
                  <span className="stub-badge">Stub</span>
                ) : (
                  <span className="muted">—</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="table-note">
        Accrual dates are unadjusted; payment dates reflect the selected
        business-day convention. Year fractions use the bond day count.
      </p>
    </div>
  );
}
