import { lazy, Suspense, useState } from "react";

import type { CalculateResponse } from "../types";
import {
  formatCurrency,
  formatDate,
  formatDecimal,
  formatPercent,
  formatPrice,
} from "../format";
import { MetricCard } from "./MetricCard";
import { ScheduleTable } from "./ScheduleTable";

const Charts = lazy(() =>
  import("./Charts").then((module) => ({ default: module.Charts })),
);

type Tab = "overview" | "charts" | "schedule" | "risk";

interface ResultsPanelProps {
  result: CalculateResponse | null;
  loading: boolean;
}

function ProfileRow({
  label,
  value,
}: {
  label: string;
  value: string;
}) {
  return (
    <div className="profile-row">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

export function ResultsPanel({ result, loading }: ResultsPanelProps) {
  const [tab, setTab] = useState<Tab>("overview");

  if (!result) {
    return (
      <section className="panel results-panel">
        <div className="empty-state">
          <div className="empty-orb" />
          <p className="eyebrow">Awaiting inputs</p>
          <h2>Price a bond to see the analytics</h2>
          <p>
            Enter the bond terms, choose a pricing mode, and run the
            calculation. The dashboard will show clean and dirty prices,
            accrued interest, risk metrics, the coupon schedule, and
            chart-ready series.
          </p>
        </div>
      </section>
    );
  }

  const { bond, price, risk, schedule, charts, assumptions, warnings } =
    result;

  return (
    <section className="panel results-panel">
      <div className="results-heading">
        <div>
          <p className="eyebrow">Valuation</p>
          <h2>Bond analytics</h2>
          <p className="results-subtitle">
            Settlement {formatDate(price.settlement)} ·{" "}
            {bond.frequency} · {bond.day_count}
          </p>
        </div>
        <span className="status-pill">
          <span className="status-dot" />
          {loading ? "Updating" : "Calculated"}
        </span>
      </div>

      <div className="price-strip">
        <div className="hero-metric">
          <span>Clean price</span>
          <strong>{formatPrice(price.clean_price)}</strong>
          <small>
            {bond.currency} per {formatDecimal(bond.face_value)} face
          </small>
        </div>
        <div className="price-metric">
          <span>Dirty price</span>
          <strong>{formatPrice(price.dirty_price)}</strong>
          <small>
            Clean + accrued ={" "}
            {formatPrice(
              String(
                Number(price.clean_price) +
                  Number(price.accrued_interest),
              ),
            )}
          </small>
        </div>
        <div className="price-metric">
          <span>Accrued interest</span>
          <strong>{formatPrice(price.accrued_interest)}</strong>
          <small>{bond.currency} currency units</small>
        </div>
        <div className="price-metric">
          <span>Yield</span>
          <strong>{formatPercent(price.yield_rate)}</strong>
          <small>{price.compounding} compounding</small>
        </div>
      </div>

      <div className="tabs" role="tablist" aria-label="Result sections">
        {(
          [
            ["overview", "Overview"],
            ["charts", "Charts"],
            ["schedule", "Schedule"],
            ["risk", "Risk"],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={tab === key}
            className={tab === key ? "active" : ""}
            onClick={() => setTab(key)}
          >
            {label}
          </button>
        ))}
      </div>

      {warnings.length > 0 ? (
        <div className="warning-banner" role="status">
          {warnings.map((warning) => (
            <span key={warning}>{warning}</span>
          ))}
        </div>
      ) : null}

      {tab === "overview" ? (
        <div className="tab-content">
          <div className="metric-grid">
            <MetricCard
              label="Macaulay duration"
              value={`${formatDecimal(risk.macaulay_duration, 3)} yrs`}
              hint="Present-value weighted time"
            />
            <MetricCard
              label="Modified duration"
              value={`${formatDecimal(risk.modified_duration, 3)} yrs`}
              hint="First-order yield sensitivity"
              tone="blue"
            />
            <MetricCard
              label="Convexity"
              value={formatDecimal(risk.convexity, 3)}
              hint="Second-order curvature"
              tone="amber"
            />
            <MetricCard
              label="DV01"
              value={formatCurrency(risk.dv01, bond.currency)}
              hint="Per 1 bp yield move"
              tone="rose"
            />
          </div>

          <div className="overview-grid">
            <section className="subpanel">
              <div className="subpanel-heading">
                <h3>Bond profile</h3>
                <span className="tag">{bond.currency}</span>
              </div>
              <div className="profile-list">
                <ProfileRow
                  label="Coupon"
                  value={formatPercent(bond.coupon_rate)}
                />
                <ProfileRow label="Frequency" value={bond.frequency} />
                <ProfileRow label="Day count" value={bond.day_count} />
                <ProfileRow
                  label="Face value"
                  value={formatDecimal(bond.face_value)}
                />
                <ProfileRow
                  label="Issue date"
                  value={formatDate(bond.issue_date)}
                />
                <ProfileRow
                  label="Maturity date"
                  value={formatDate(bond.maturity_date)}
                />
                <ProfileRow
                  label="Business days"
                  value={bond.business_day_convention}
                />
                <ProfileRow
                  label="Holidays"
                  value={`${bond.holiday_count} supplied`}
                />
              </div>
            </section>

            <section className="subpanel">
              <div className="subpanel-heading">
                <h3>Present value</h3>
                <span className="tag">Dirty price</span>
              </div>
              <div className="pv-list">
                <div className="pv-row">
                  <span>Coupon PV</span>
                  <strong>
                    {formatCurrency(
                      price.present_value_coupons,
                      bond.currency,
                    )}
                  </strong>
                </div>
                <div className="pv-bar">
                  <span
                    style={{
                      width: `${Math.max(
                        0,
                        Math.min(
                          100,
                          (Number(price.present_value_coupons) /
                            Math.max(
                              1,
                              Number(price.dirty_price),
                            )) *
                            100,
                        ),
                      )}%`,
                    }}
                  />
                </div>
                <div className="pv-row">
                  <span>Principal PV</span>
                  <strong>
                    {formatCurrency(
                      price.present_value_principal,
                      bond.currency,
                    )}
                  </strong>
                </div>
                <div className="pv-bar principal">
                  <span
                    style={{
                      width: `${Math.max(
                        0,
                        Math.min(
                          100,
                          (Number(price.present_value_principal) /
                            Math.max(
                              1,
                              Number(price.dirty_price),
                            )) *
                            100,
                        ),
                      )}%`,
                    }}
                  />
                </div>
                <div className="pv-row total">
                  <span>Dirty price</span>
                  <strong>
                    {formatCurrency(price.dirty_price, bond.currency)}
                  </strong>
                </div>
              </div>
              {price.iterations !== null ? (
                <p className="solver-note">
                  Yield solver converged in {price.iterations} iteration
                  {price.iterations === 1 ? "" : "s"} with residual{" "}
                  {price.price_residual ?? "—"}.
                </p>
              ) : null}
            </section>
          </div>

          <section className="subpanel assumptions-panel">
            <div className="subpanel-heading">
              <h3>Assumptions</h3>
              <span className="tag">Auditable</span>
            </div>
            <ul className="assumption-list">
              {assumptions.map((assumption) => (
                <li key={assumption}>{assumption}</li>
              ))}
            </ul>
          </section>
        </div>
      ) : null}

      {tab === "charts" ? (
        <div className="tab-content">
          <Suspense
            fallback={
              <div className="chart-loading">Loading chart engine…</div>
            }
          >
            <Charts result={result} />
          </Suspense>
        </div>
      ) : null}

      {tab === "schedule" ? (
        <div className="tab-content">
          <div className="subpanel">
            <div className="subpanel-heading">
              <h3>Coupon schedule</h3>
              <span className="tag">{schedule.length} periods</span>
            </div>
            <ScheduleTable rows={schedule} currency={bond.currency} />
          </div>
        </div>
      ) : null}

      {tab === "risk" ? (
        <div className="tab-content">
          <div className="metric-grid">
            <MetricCard
              label="Macaulay duration"
              value={`${formatDecimal(risk.macaulay_duration, 4)} yrs`}
              hint="Weighted average cash-flow time"
            />
            <MetricCard
              label="Modified duration"
              value={`${formatDecimal(risk.modified_duration, 4)} yrs`}
              hint="Percentage price sensitivity"
              tone="blue"
            />
            <MetricCard
              label="Convexity"
              value={formatDecimal(risk.convexity, 4)}
              hint="Second-order yield curvature"
              tone="amber"
            />
            <MetricCard
              label="DV01"
              value={formatCurrency(risk.dv01, bond.currency)}
              hint="Dirty-price change per basis point"
              tone="rose"
            />
          </div>
          <div className="scenario-grid">
            <div className="scenario-card">
              <span>Yield +1 bp</span>
              <strong>
                {formatCurrency(
                  risk.price_change_1bp_up,
                  bond.currency,
                )}
              </strong>
              <small>Estimated dirty-price change</small>
            </div>
            <div className="scenario-card">
              <span>Yield −1 bp</span>
              <strong>
                {formatCurrency(
                  risk.price_change_1bp_down,
                  bond.currency,
                )}
              </strong>
              <small>Estimated dirty-price change</small>
            </div>
            <div className="scenario-card">
              <span>Clean price per 100</span>
              <strong>{formatPrice(price.clean_price_per_100)}</strong>
              <small>Normalised to 100 face</small>
            </div>
            <div className="scenario-card">
              <span>Accrued per 100</span>
              <strong>
                {formatPrice(price.accrued_interest_per_100)}
              </strong>
              <small>Normalised to 100 face</small>
            </div>
          </div>
          <div className="subpanel">
            <div className="subpanel-heading">
              <h3>Chart checkpoints</h3>
              <span className="tag">±300 bp</span>
            </div>
            <p className="table-note">
              The price/yield chart contains{" "}
              {charts.price_yield.length} calculated points around the
              current yield. Open the Charts tab for the full curve.
            </p>
          </div>
        </div>
      ) : null}

      <footer className="results-footer">
        <span>
          Engine: Decimal 28-digit reference · Batch path available
        </span>
        <span>{bond.currency} · Fixed-rate bullet bond</span>
      </footer>
    </section>
  );
}
