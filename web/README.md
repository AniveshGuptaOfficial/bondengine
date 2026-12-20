# BondEngine Web Calculator

A single-bond dashboard that wraps the existing Python `bondengine` with a
FastAPI API and a React/Vite/Recharts frontend.

**Live app:** <https://bondengine-app.onrender.com>

The browser never re-implements bond formulas. All prices, yields, accrued
interest, schedules, and risk metrics come from the Decimal reference engine.
Decimal values cross the API as strings.

## What it includes

- Fixed-rate bullet bond inputs: dates, coupon, frequency, day count, face
  value, currency, business-day convention, schedule anchor, EOM, and explicit
  holidays.
- Price-from-yield and yield-from-price modes.
- Clean price, dirty price, accrued interest, yield, PV split, and solver
  diagnostics.
- Macaulay duration, modified duration, convexity, DV01, and 1 bp scenarios.
- Price/yield curve, cash-flow profile, and present-value split charts.
- Full coupon schedule with payment dates and stub flags.
- Responsive dark dashboard with loading, error, and warning states.

## Architecture

```text
React + TypeScript + Vite + Recharts
                |
                |  POST /api/v1/calculate
                v
          FastAPI adapter
                |
                v
   bondengine Decimal reference path
```

The FastAPI layer lives in `web/backend`. The frontend lives in
`web/frontend`. The Vite dev server proxies `/api` to `127.0.0.1:8000`.

## Prerequisites

- Python 3.11+ with the repository virtual environment.
- Node.js 18+ and npm.

## Run locally

From `cmd` in the repository root:

```bat
.venv\Scripts\python.exe -m pip install -r web\backend\requirements.txt
cd web\frontend
npm install
```

Start the API in one terminal:

```bat
.venv\Scripts\python.exe -m uvicorn web.backend.app.main:app --reload --port 8000
```

Start the frontend in another terminal:

```bat
cd web\frontend
npm run dev
```

Open <http://127.0.0.1:5173>. Interactive API documentation is available at
<http://127.0.0.1:8000/docs>.

## Tests and build

```bat
.venv\Scripts\python.exe -m pytest -q web\backend\tests
cd web\frontend
npm run build
```

The backend suite covers pricing, yield recovery, accrued interest, schedules,
holiday adjustment, chart series, and validation errors. The frontend build
runs the TypeScript compiler before Vite bundles the app.

## API

### `POST /api/v1/calculate`

```json
{
  "bond": {
    "issue_date": "2022-01-01",
    "maturity_date": "2032-01-01",
    "coupon_rate": "0.06",
    "frequency": "Semi-Annual",
    "day_count": "30/360 Bond Basis",
    "face_value": "100",
    "currency": "USD",
    "business_day_convention": "Unadjusted",
    "end_of_month": true,
    "anchor": "End",
    "holidays": []
  },
  "settlement": "2022-04-01",
  "mode": "yield",
  "yield_rate": "0.06",
  "price": null,
  "price_type": "clean",
  "compounding": null
}
```

The response includes:

- `bond`: normalized bond profile.
- `schedule`: coupon periods and payment dates.
- `price`: clean, dirty, accrued, PV components, and solver diagnostics.
- `risk`: duration, convexity, and DV01 metrics.
- `charts`: price/yield points, cash-flow points, and PV breakdown.
- `assumptions` and `warnings`: audit-friendly notes.

### `POST /api/v1/schedule`

Returns the bond profile and coupon schedule without pricing.

### `GET /api/v1/health`

Returns the API status and version.

## Production image

`web/Dockerfile` builds the React frontend and serves it from FastAPI, so one
container exposes both the dashboard and the API. This is the image used by
Render.

```bat
docker build -f web\Dockerfile -t bondengine-web .
docker run --rm -p 8080:8000 -e PORT=8000 bondengine-web
```

Open <http://127.0.0.1:8080>. When the built frontend is present, FastAPI serves
`index.html` at `/`, hashed assets at `/assets`, and falls back to `index.html`
for client-side routes. Unknown `/api/*` paths still return 404. Set
`BONDENGINE_STATIC_DIR` to serve a different frontend build directory.

## Deploy to Render

`render.yaml` defines a free Render Blueprint web service:

- Docker build from `web/Dockerfile` at the repository root.
- Health check at `/api/v1/health`.
- Automatic deploys from `main`.
- Public HTTPS URL at <https://bondengine-app.onrender.com>. Free services sleep
  after 15 idle minutes and wake in about a minute.

To deploy, open the Render Dashboard, choose **New → Blueprint**, connect the
`AniveshGuptaOfficial/bondengine` repository, and apply the `bondengine-app`
service with existing resources set to **Adopt** (so the service keeps its exact
name). No environment variables or databases are required.

When running on Render, the FastAPI lifespan starts a background task that
pings the public `/api/v1/health` endpoint every five minutes to keep the free
instance from spinning down. Set `BONDENGINE_KEEPALIVE_DISABLED=true` to turn it
off, or override `BONDENGINE_KEEPALIVE_INTERVAL_SECONDS` (default `300`).
Keeping a free service awake around the clock uses up to 744 of the workspace's
750 monthly free instance hours, leaving very little for other free services in
the same Render workspace.

## Docker Compose

For the separate local frontend/API stack, from the repository root:

```bat
docker compose -f web\docker-compose.yml up --build
```

Open <http://127.0.0.1:8080>. The frontend container serves the built app with
Nginx and proxies `/api` to the backend container.

## Scope

This first version is intentionally a single-bond calculator. Curve
visualization, scenario matrices, CSV batch pricing, and portfolio aggregation
are deferred to a later phase. Those features already exist in the Python
engine and can be exposed as additional API endpoints without changing the
frontend architecture.

## Notes

- `30/360` is ISDA Bond Basis; NASD/SIA end-of-February rules are not applied.
- Accrual dates are unadjusted; payment dates use the selected business-day
  convention.
- Clean price equals dirty price minus accrued interest; ex-coupon trading is
  not modelled.
- Holidays are explicit. No country calendar is inferred.
- Set `VITE_API_BASE` when the API is served from a different origin.
- The API allows the local Vite development origins by default. The
  single-container production image serves the frontend and API from the same
  origin, so it needs no CORS configuration. Add other origins in
  `web/backend/app/main.py` if frontend and backend are split.
