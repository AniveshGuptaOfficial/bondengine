# BondEngine Architecture & Benchmarks

## 1. Overview

BondEngine is a deterministic, high-throughput fixed-income analytics engine that converts bond term sheets, holiday calendars, and market yields or zero-rate curves into exact coupon schedules, clean/dirty prices, implied yields, risk sensitivities, and log-linear price elasticity of demand. Identical inputs always produce identical outputs while scaling across large portfolios.

## 2. Dual-Path Design

The engine separates exact single-instrument valuation from high-throughput portfolio valuation:

1. **Reference Decimal Path (`28` digits):** Used for single-bond pricing (`price_from_yield`, `price_from_curve`), implied-yield solving (`yield_from_price`), analytical risk (`risk_metrics`), demand modeling (`LogLinearDemand`), and the FastAPI web backend.
2. **Vectorised NumPy Path (`float64`):** `BatchPricer` compiles cash-flow schedules once into padded rectangular NumPy arrays and evaluates per-bond yields, yield scenario matrices, and curve + spread valuations across thousands of bonds in milliseconds.

## 3. Web Calculator UI

A single-bond dashboard (`web/frontend`, React + TypeScript + Vite + Recharts) talks to a FastAPI adapter (`web/backend`, endpoints `/api/v1/health`, `/api/v1/calculate`, `/api/v1/schedule`). Users toggle between Yield-to-Price and Price-to-Yield modes, apply presets, configure conventions and explicit holidays, and inspect KPI cards, risk metrics, price-yield/cash-flow/PV charts, and stub-annotated schedules. Decimal values cross JSON as strings; the browser performs zero bond math.

## 4. Module Architecture

`src/bondengine` is organized into 11 pure modules:

- `models` & `validation`: immutable dataclasses/enums and typed `BondEngineError` hierarchy.
- `daycount`: `30/360 Bond Basis`, `30E/360`, `ACT/360`, `ACT/365F`, and `ACT/ACT ISDA`.
- `businessdays`: explicit holiday calendars with `Unadjusted`, `Following`, `Modified Following`, `Preceding`, and `Modified Preceding`.
- `schedule`: maturity- or start-anchored coupon generation, EOM preservation, and first/final stubs.
- `pricing`: Decimal cash-flow discounting and accrued interest.
- `yieldsolver`: bracketed safeguarded Newton with bisection fallback supporting negative yields.
- `risk`: analytical Macaulay duration, modified duration, convexity, and DV01.
- `curve`: `ZeroCurve` with linear zero-rate or log-linear discount-factor interpolation, forwards, and continuous Z-spread.
- `demand`: OLS log-linear elasticity (`ln(Q) = a - e * ln(P)`), revenue, and profit helpers.
- `batch`: `BatchPricer` with padded `(N, M_max)` matrices and a per-batch `(bond, settlement, compounding)` compile cache.

## 5. Invariants & Testing

`525` unit, edge, and Hypothesis property tests (`97%` statement coverage) plus `11` web API integration tests verify:

- `clean + accrued == dirty`
- Par coupon equals price `100` on coupon dates
- Price strictly decreases with yield and spread
- `price(yield(p))` round-trips cleanly
- Duration, convexity, and DV01 match finite differences
- ACT day-count fractions are additive
- NumPy batch prices match the Decimal reference within `1e-9` (observed max error `~1.14e-12`)

Frozen dataclasses and zero shared mutable globals make evaluation thread-safe.

## 6. Empirical Benchmarks

Measured on Windows 11 (`10.0.26300`), AMD Ryzen 5 7520U (8 logical cores), Python `3.12.10`, NumPy `2.5.5`:

- **Single-bond Decimal latency:**
  - `price_from_yield`: `p50=4.08 ms`, `p95=11.13 ms`, `p99=17.10 ms`
  - `yield_from_price`: `p50=32.87 ms`, `p95=60.77 ms`, `p99=90.68 ms`
  - `risk_metrics`: `p50=3.82 ms`, `p95=7.39 ms`, `p99=10.88 ms`
- **Vectorised batch throughput (`BatchPricer.price_from_yields`):**
  - `1k` bonds: `p50=2.53 ms` (`~396k bonds/s`, `14.88 ms` compile)
  - `10k` bonds: `p50=26.20 ms` (`~382k bonds/s`, `107.91 ms` compile)
  - `100k` bonds: `p50=241.19 ms` (`~415k bonds/s`, `995.38 ms` compile)
- **1,000 distinct bonds curve+spread:** `182.89 ms` compile, `p50=30.27 ms`, `p95=46.65 ms`.

## 7. Trade-Offs & Scalability Limits

- Explicit holiday calendars avoid hidden market assumptions; current scope focuses on fixed-rate bullet bonds rather than amortizing, floating-rate, or callable instruments.
- Padded `(N, M_max)` batch tensors waste memory if a single long monthly bond inflates `M_max`.
- At `1M+` bonds, Python-loop schedule compilation (`O(N)` date math) and dense padded memory (`N * M_max * 8B`) become the primary bottlenecks, solvable via persistent cross-batch LRU schedule caching, length-bucketed ragged/CSR arrays, Numba/Rust inner loops, and sharded multi-worker batches.
