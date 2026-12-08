import type { FormState, PresetName } from "../types";

interface BondFormProps {
  form: FormState;
  loading: boolean;
  error: string | null;
  onChange: (patch: Partial<FormState>) => void;
  onSubmit: () => void;
  onReset: () => void;
  onPreset: (preset: PresetName) => void;
}

interface FieldProps {
  label: string;
  hint?: string;
  children: React.ReactNode;
  wide?: boolean;
}

function Field({ label, hint, children, wide }: FieldProps) {
  return (
    <label className={wide ? "field field-wide" : "field"}>
      <span className="field-label">{label}</span>
      {children}
      {hint ? <span className="field-hint">{hint}</span> : null}
    </label>
  );
}

function Select({
  value,
  onChange,
  children,
}: {
  value: string;
  onChange: (value: string) => void;
  children: React.ReactNode;
}) {
  return (
    <select value={value} onChange={(event) => onChange(event.target.value)}>
      {children}
    </select>
  );
}

export function BondForm({
  form,
  loading,
  error,
  onChange,
  onSubmit,
  onReset,
  onPreset,
}: BondFormProps) {
  return (
    <aside className="panel form-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Inputs</p>
          <h2>Bond definition</h2>
        </div>
        <span className="engine-badge">Decimal engine</span>
      </div>

      <form
        onSubmit={(event) => {
          event.preventDefault();
          onSubmit();
        }}
      >
        <div className="form-section">
          <p className="section-label">Dates</p>
          <div className="form-grid">
            <Field label="Issue date">
              <input
                type="date"
                value={form.issueDate}
                onChange={(event) =>
                  onChange({ issueDate: event.target.value })
                }
                required
              />
            </Field>
            <Field label="Maturity date">
              <input
                type="date"
                value={form.maturityDate}
                onChange={(event) =>
                  onChange({ maturityDate: event.target.value })
                }
                required
              />
            </Field>
            <Field label="Settlement date" wide>
              <input
                type="date"
                value={form.settlementDate}
                onChange={(event) =>
                  onChange({ settlementDate: event.target.value })
                }
                required
              />
            </Field>
          </div>
        </div>

        <div className="form-section">
          <p className="section-label">Coupon and face</p>
          <div className="form-grid">
            <Field label="Coupon rate" hint="Annual %">
              <div className="input-suffix">
                <input
                  type="number"
                  inputMode="decimal"
                  min="0"
                  step="0.0001"
                  value={form.couponPercent}
                  onChange={(event) =>
                    onChange({ couponPercent: event.target.value })
                  }
                  required
                />
                <span>%</span>
              </div>
            </Field>
            <Field label="Face value">
              <input
                type="number"
                inputMode="decimal"
                min="0.01"
                step="0.01"
                value={form.faceValue}
                onChange={(event) =>
                  onChange({ faceValue: event.target.value })
                }
                required
              />
            </Field>
            <Field label="Frequency">
              <Select
                value={form.frequency}
                onChange={(value) => onChange({ frequency: value })}
              >
                <option>Annual</option>
                <option>Semi-Annual</option>
                <option>Quarterly</option>
                <option>Monthly</option>
              </Select>
            </Field>
            <Field label="Currency">
              <Select
                value={form.currency}
                onChange={(value) => onChange({ currency: value })}
              >
                <option>USD</option>
                <option>EUR</option>
                <option>GBP</option>
                <option>INR</option>
                <option>JPY</option>
              </Select>
            </Field>
          </div>
        </div>

        <div className="form-section">
          <p className="section-label">Conventions</p>
          <div className="form-grid">
            <Field label="Day count" wide>
              <Select
                value={form.dayCount}
                onChange={(value) => onChange({ dayCount: value })}
              >
                <option>30/360 Bond Basis</option>
                <option>30E/360</option>
                <option>ACT/360</option>
                <option>ACT/365F</option>
                <option>ACT/ACT ISDA</option>
              </Select>
            </Field>
            <Field label="Business days" wide>
              <Select
                value={form.businessDayConvention}
                onChange={(value) =>
                  onChange({ businessDayConvention: value })
                }
              >
                <option>Unadjusted</option>
                <option>Following</option>
                <option>Modified Following</option>
                <option>Preceding</option>
                <option>Modified Preceding</option>
              </Select>
            </Field>
            <Field label="Schedule anchor">
              <Select
                value={form.anchor}
                onChange={(value) => onChange({ anchor: value })}
              >
                <option>End</option>
                <option>Start</option>
              </Select>
            </Field>
            <label className="checkbox-field">
              <input
                type="checkbox"
                checked={form.endOfMonth}
                onChange={(event) =>
                  onChange({ endOfMonth: event.target.checked })
                }
              />
              <span>End-of-month rolling</span>
            </label>
            <Field
              label="Holidays"
              hint="Comma-separated ISO dates"
              wide
            >
              <input
                type="text"
                placeholder="2022-07-01, 2022-07-04"
                value={form.holidays}
                onChange={(event) =>
                  onChange({ holidays: event.target.value })
                }
              />
            </Field>
          </div>
        </div>

        <div className="form-section pricing-section">
          <div className="section-row">
            <p className="section-label">Pricing mode</p>
            <div className="segmented" role="group" aria-label="Pricing mode">
              <button
                type="button"
                className={form.mode === "yield" ? "active" : ""}
                aria-pressed={form.mode === "yield"}
                onClick={() => onChange({ mode: "yield" })}
              >
                Price from yield
              </button>
              <button
                type="button"
                className={form.mode === "price" ? "active" : ""}
                aria-pressed={form.mode === "price"}
                onClick={() => onChange({ mode: "price" })}
              >
                Yield from price
              </button>
            </div>
          </div>

          <div className="form-grid">
            {form.mode === "yield" ? (
              <Field label="Yield" hint="Annual %">
                <div className="input-suffix">
                  <input
                    type="number"
                    inputMode="decimal"
                    step="0.0001"
                    value={form.yieldPercent}
                    onChange={(event) =>
                      onChange({ yieldPercent: event.target.value })
                    }
                    required
                  />
                  <span>%</span>
                </div>
              </Field>
            ) : (
              <>
                <Field label="Price">
                  <input
                    type="number"
                    inputMode="decimal"
                    min="0.01"
                    step="0.0001"
                    value={form.price}
                    onChange={(event) =>
                      onChange({ price: event.target.value })
                    }
                    required
                  />
                </Field>
                <Field label="Price type">
                  <Select
                    value={form.priceType}
                    onChange={(value) =>
                      onChange({
                        priceType: value as "clean" | "dirty",
                      })
                    }
                  >
                    <option value="clean">Clean price</option>
                    <option value="dirty">Dirty price</option>
                  </Select>
                </Field>
              </>
            )}
            <Field label="Compounding" wide>
              <Select
                value={form.compounding}
                onChange={(value) => onChange({ compounding: value })}
              >
                <option value="">Bond coupon frequency</option>
                <option value="Continuous">Continuous</option>
                <option value="Annual">Annual</option>
                <option value="Semi-Annual">Semi-Annual</option>
                <option value="Quarterly">Quarterly</option>
                <option value="Monthly">Monthly</option>
              </Select>
            </Field>
          </div>
        </div>

        {error ? (
          <div className="error-banner" role="alert">
            <strong>Calculation error</strong>
            <span>{error}</span>
          </div>
        ) : null}

        <div className="form-actions">
          <button className="primary-button" type="submit" disabled={loading}>
            {loading ? (
              <>
                <span className="spinner" /> Calculating
              </>
            ) : (
              "Calculate bond"
            )}
          </button>
          <button
            className="ghost-button"
            type="button"
            onClick={onReset}
            disabled={loading}
          >
            Reset
          </button>
        </div>
      </form>

      <div className="preset-row">
        <span className="preset-label">Presets</span>
        <button type="button" onClick={() => onPreset("par")}>
          Par
        </button>
        <button type="button" onClick={() => onPreset("premium")}>
          Premium
        </button>
        <button type="button" onClick={() => onPreset("discount")}>
          Discount
        </button>
        <button type="button" onClick={() => onPreset("mid")}>
          Mid-period
        </button>
      </div>
    </aside>
  );
}
