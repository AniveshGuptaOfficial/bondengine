import { useEffect, useState } from "react";

import { calculateBond } from "./api";
import { BondForm } from "./components/BondForm";
import { ResultsPanel } from "./components/ResultsPanel";
import {
  initialForm,
  presets,
  toRequest,
} from "./form";
import type { FormState, PresetName } from "./types";

export default function App() {
  const [form, setForm] = useState<FormState>(initialForm);
  const [result, setResult] = useState<
    Awaited<ReturnType<typeof calculateBond>> | null
  >(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const runCalculation = async (nextForm: FormState) => {
    setLoading(true);
    setError(null);
    try {
      const nextResult = await calculateBond(toRequest(nextForm));
      setResult(nextResult);
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "The calculation could not be completed.",
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void runCalculation(initialForm);
  }, []);

  const handleChange = (patch: Partial<FormState>) => {
    setForm((current) => ({ ...current, ...patch }));
  };

  const handleReset = () => {
    setForm(initialForm);
    void runCalculation(initialForm);
  };

  const handlePreset = (preset: PresetName) => {
    const nextForm = { ...form, ...presets[preset] };
    setForm(nextForm);
    void runCalculation(nextForm);
  };

  return (
    <div className="app-shell" aria-busy={loading}>
      {loading ? <div className="loading-bar" /> : null}

      <header className="app-header">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            <span />
          </div>
          <div>
            <p className="eyebrow">Fixed-income analytics</p>
            <h1>BondEngine</h1>
          </div>
        </div>
        <div className="header-meta">
          <span className="meta-pill">Decimal 28</span>
          <span className="meta-pill">API v1</span>
          <span className="meta-pill accent">Live calculator</span>
        </div>
      </header>

      <main className="app-main">
        <BondForm
          form={form}
          loading={loading}
          error={error}
          onChange={handleChange}
          onSubmit={() => void runCalculation(form)}
          onReset={handleReset}
          onPreset={handlePreset}
        />
        <ResultsPanel result={result} loading={loading} />
      </main>

      <footer className="app-footer">
        <span>
          Exact Decimal reference path · NumPy batch engine · 505 engine tests
          · 11 API tests
        </span>
        <span>
          Prices are shown in face-value units. Not investment advice.
        </span>
      </footer>
    </div>
  );
}
