# BondEngine

A high-precision fixed-rate bond pricing, yield-solving, risk, curve, demand, and
vectorised batch engine in Python 3.12 with a FastAPI + React web dashboard.

**Live dashboard:** <https://bondengine-app.onrender.com>

The reference path uses Python `Decimal` throughout at 28-digit precision. A
separate NumPy path compiles cash flows once and prices large portfolios in
`float64`, with results checked against the Decimal reference in the test suite
and in `run_eval.py`.

## Highlights

- **Day counts:** 30/360 Bond Basis (ISDA), 30E/360, ACT/360, ACT/365F, and
  ACT/ACT ISDA.
- **Business days:** immutable calendars with explicit holidays and Unadjusted,
  Following, Modified Following, Preceding, and Modified Preceding conventions.
- **Schedules:** maturity-anchored or start-anchored coupon dates, first/final
  stubs, end-of-month handling, and unadjusted accrual dates.
- **Pricing:** clean, dirty, accrued interest, present-value components, and
  per-100 variants from a yield or a zero curve.
- **Yield solving:** clean or dirty price targets, selectable compounding, and
  Decimal bisection with bracketing.
- **Risk:** Macaulay duration, modified duration, convexity, and DV01.
- **Curves:** curves from zero rates, dated rates, or discount factors; linear
  zero-rate or log-linear discount-factor interpolation; flat extrapolation;
  spot, discount, and forward-rate lookups.
- **Demand:** log-linear constant-elasticity demand, OLS fitting, two-point
  elasticity, inverse pricing, revenue, and profit.
- **Batch:** compiled cash flows, per-bond yields, scenario matrices, mixed
  compounding, and curve pricing with vectorised NumPy arithmetic.

## Quick start

One-command Docker build, test, and end-to-end evaluation (finishes under 3 minutes):

```bash
make run
```

Or locally from `cmd` in the repository root:

```bat
py -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

Run the normal test suite and the end-to-end evaluation:

```bat
pytest -q
python run_eval.py
```

Run the performance benchmarks separately:

```bat
pytest -m benchmark --benchmark-only -q tests\bench
python scripts\run_benchmarks.py
```

`pytest.ini` excludes benchmark tests from the normal suite. Use
`python run_eval.py --quick` for a smaller run, `--json` for machine-readable
output, or `--output reports\eval.json` to write a report.

## Docker

```bat
docker build -t bond-engine .
docker run --rm bond-engine
docker run --rm bond-engine python -m pytest -q
```

The image installs the pinned dependencies, runs the normal test suite during
the build, and defaults to `python run_eval.py`.

## Web calculator

The `web` directory contains a single-bond dashboard: a FastAPI adapter around
the Decimal engine and a React/Vite/Recharts frontend. It supports price from
yield, yield from price, schedules, risk metrics, and interactive charts.

```bat
.venv\Scripts\python.exe -m pip install -r web\backend\requirements.txt
cd web\frontend
npm install
```

Run the API and frontend in separate terminals:

```bat
.venv\Scripts\python.exe -m uvicorn web.backend.app.main:app --reload --port 8000
cd web\frontend
npm run dev
```

Open <http://127.0.0.1:5173>. See `web/README.md` for the API contract, tests,
and Docker workflow.

### Deploy on Render

The repository includes `render.yaml` and `web/Dockerfile` for a single-container
public deployment. FastAPI serves both the API and the built React frontend, so
there is one HTTPS URL and no cross-origin API setup.

In the Render Dashboard, choose **New → Blueprint**, connect this repository, and
apply the `bondengine-app` service with existing resources set to **Adopt** so
Render keeps the exact service name. Render builds `web/Dockerfile`, checks
`/api/v1/health`, and publishes <https://bondengine-app.onrender.com>. On
Render, the FastAPI app self-pings its public health endpoint every five minutes
so the free instance stays warm. See `web/README.md` for local production-image
commands and deployment notes.

## Make targets

If `make` is available:

```bat
make run
make test
make test-cov
make bench
make bench-percentiles
make eval
make docker-build
make docker-test
make docker-eval
make web-install
make web-api
make web-dev
make web-test
make web-build
make web-docker
make web-image
make web-serve
```

On Windows, point Make at the virtual environment if `python` is not already the
venv interpreter:

```bat
make PYTHON=.venv/Scripts/python.exe test
```

## Usage

Set `PYTHONPATH` when running ad-hoc scripts from the repository root:

```bat
set PYTHONPATH=src
```

### Price from a yield

```python
from datetime import date
from decimal import Decimal

from bondengine.models import DayCount, Frequency
from bondengine.pricing import FixedRateBond, price_from_yield

bond = FixedRateBond(
    issue_date=date(2022, 1, 1),
    maturity_date=date(2032, 1, 1),
    coupon_rate=Decimal("0.06"),
    frequency=Frequency.SEMIANNUAL,
    day_count=DayCount.THIRTY_360_BOND,
)

result = price_from_yield(bond, date(2022, 4, 1), Decimal("0.055"))
print(result.clean_price, result.dirty_price, result.accrued_interest)
print(result.clean_price_per_100)
```

### Solve for a yield

```python
from bondengine.yieldsolver import yield_from_price

solved = yield_from_price(bond, date(2022, 4, 1), result.clean_price)
print(solved.yield_rate, solved.iterations, solved.price_residual)
```

### Curve pricing and forwards

```python
from bondengine.curve import InterpolationMethod, ZeroCurve, price_from_curve

curve = ZeroCurve.from_rates(
    date(2022, 1, 1),
    [(1, "0.04"), (5, "0.05"), (10, "0.06")],
    interpolation=InterpolationMethod.LOG_LINEAR_DISCOUNT,
)
curve_result = price_from_curve(bond, date(2022, 4, 1), curve, spread="0.01")
print(curve_result.clean_price)
print(curve.forward_rate_on(date(2025, 1, 1), date(2030, 1, 1)))
```

### Vectorised batch pricing

```python
import numpy as np

from bondengine.batch import BatchPricer

bonds = (bond,) * 1_000
pricer = BatchPricer(bonds, date(2022, 4, 1))
prices = pricer.price_from_yields(np.linspace(0.01, 0.10, len(bonds)))
scenarios = pricer.price_scenarios(np.linspace(0.01, 0.10, 25))
curve_prices = pricer.price_from_curve(curve)

print(prices.clean_prices.shape, scenarios.shape, curve_prices.shape)
```

### Demand calibration

```python
from bondengine.demand import LogLinearDemand, fit_log_linear_demand

model = LogLinearDemand.from_point_elasticity(100, 100, "1.5")
prices = [80, 90, 100, 110, 120]
quantities = [model.quantity(price) for price in prices]
fitted = fit_log_linear_demand(prices, quantities)
print(fitted.elasticity, fitted.r_squared)
```

## Conventions and assumptions

- Coupon rates are annual decimal fractions: `Decimal("0.05")` means 5%.
- Prices, accrued interest, and DV01 use the same currency units as
  `face_value`.
- Accrual dates are unadjusted; payment dates are adjusted with the selected
  business-day convention. Discounting uses the bond day count to the adjusted
  payment date.
- Yield compounding defaults to the bond coupon frequency. Continuous,
  annual, semi-annual, quarterly, and monthly compounding are supported.
- Clean price equals dirty price minus accrued interest. Ex-coupon trading is
  not modelled.
- `30/360 Bond Basis` is the ISDA Bond Basis convention. The NASD/SIA
  end-of-February rules are intentionally excluded.
- Day-count additivity is guaranteed for the ACT conventions. It is not
  asserted for 30/360.
- Holidays are never inferred. Supply a `BusinessDayCalendar` when holiday
  awareness is required.
- Curves default to continuous compounding, ACT/365F tenors, linear zero-rate
  interpolation, and flat zero-rate extrapolation. Log-linear discount-factor
  interpolation gives piecewise-flat forwards.
- Batch prices are approximate at double precision. Use the Decimal path when
  exact reference values are required.
- The engine covers fixed-rate bullet bonds. It does not model amortising,
  floating-rate, callable, convertible, or ex-coupon instruments.

## Quality and performance

- **525 tests** pass in the normal suite (plus **15** web API tests).
- **97% statement coverage** across `src/bondengine`.
- **20/20** end-to-end checks pass in `run_eval.py`.
- Tests are split into unit, edge, Hypothesis invariant, and benchmark suites.
- Representative timings on Windows 11 (`AMD Ryzen 5 7520U`, Python `3.12.10`,
  NumPy `2.5.5`):
  - Single-bond Decimal `price_from_yield`: `p50=4.08 ms`, `p95=11.13 ms`, `p99=17.10 ms`.
  - Single-bond Decimal `yield_from_price`: `p50=32.87 ms`, `p95=60.77 ms`, `p99=90.68 ms`.
  - Vectorised batch (`BatchPricer`): **1k** bonds `p50=2.53 ms` (~`396k bonds/s`),
    **10k** bonds `p50=26.20 ms` (~`382k bonds/s`), **100k** bonds
    `p50=241.19 ms` (~`415k bonds/s`).
  - `1,000` distinct bonds curve+spread pricing: `p50=30.27 ms` (`182.89 ms` compile).

## Project layout

```text
src/bondengine/
  models.py          frequencies, day-count enum, parsing
  validation.py      dates, decimals, domain errors
  daycount.py        Decimal and float year fractions
  businessdays.py    calendars and date adjustment
  schedule.py        coupon schedules, stubs, EOM
  pricing.py         Decimal cash flows and yield pricing
  yieldsolver.py     bracketed Decimal yield solver
  risk.py            duration, convexity, DV01
  curve.py           zero curves, forwards, curve pricing
  demand.py          log-linear demand and OLS
  batch.py           compiled NumPy batch pricing
tests/
  unit/ edge/ invariants/ bench/
scripts/
  run_benchmarks.py  p50/p95/p99 and 1k/10k/100k latency report
run_eval.py          end-to-end deterministic evaluation
web/
  backend/           FastAPI adapter and API tests
  frontend/          React/Vite/Recharts dashboard
  Dockerfile         single-container production image
  docker-compose.yml local two-container web stack
Dockerfile           container build and test
render.yaml          Render Blueprint for the public web service
Makefile             local and Docker workflows
```

## Documentation

See `ARCHITECTURE.md` for system design, invariants, empirical benchmarks,
and scalability notes.
