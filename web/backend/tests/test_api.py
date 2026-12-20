"""API integration tests for the BondEngine web calculator."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from web.backend.app.main import app, create_app

client = TestClient(app)


def bond_payload(
    *,
    coupon_rate: str = "0.05",
    issue_date: str = "2022-01-01",
    maturity_date: str = "2024-01-01",
    face_value: str = "100",
    business_day_convention: str = "Unadjusted",
) -> dict[str, object]:
    return {
        "issue_date": issue_date,
        "maturity_date": maturity_date,
        "coupon_rate": coupon_rate,
        "frequency": "Semi-Annual",
        "day_count": "30/360 Bond Basis",
        "face_value": face_value,
        "currency": "USD",
        "business_day_convention": business_day_convention,
        "end_of_month": True,
        "anchor": "End",
        "holidays": [],
    }


def request_payload(
    *,
    settlement: str = "2022-01-01",
    mode: str = "yield",
    yield_rate: str | None = "0.05",
    price: str | None = None,
    price_type: str = "clean",
    **bond_overrides: object,
) -> dict[str, object]:
    return {
        "bond": bond_payload(**bond_overrides),
        "settlement": settlement,
        "mode": mode,
        "yield_rate": yield_rate,
        "price": price,
        "price_type": price_type,
        "compounding": None,
    }


def calculate(payload: dict[str, object]) -> dict[str, object]:
    response = client.post("/api/v1/calculate", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_health() -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_root_returns_api_metadata_without_frontend(tmp_path: Path) -> None:
    static_client = TestClient(create_app(tmp_path / "missing"))

    response = static_client.get("/")

    assert response.status_code == 200
    assert response.json()["name"] == "BondEngine API"


def test_single_container_serves_frontend_and_spa_fallback(
    tmp_path: Path,
) -> None:
    index = "<html><body>BondEngine app</body></html>"
    (tmp_path / "index.html").write_text(index, encoding="utf-8")
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "app.js").write_text("console.log('ok');", encoding="utf-8")
    static_client = TestClient(create_app(tmp_path))

    assert static_client.get("/").text == index
    assert static_client.get("/assets/app.js").status_code == 200
    assert static_client.get("/portfolio/overview").text == index
    assert static_client.get("/missing.js").status_code == 404
    assert static_client.get("/api/v1/unknown").status_code == 404
    assert static_client.get("/docs").status_code == 200
    assert static_client.get("/api/v1/health").json()["status"] == "ok"


def test_par_bond_at_issue_prices_at_100() -> None:
    result = calculate(request_payload())

    assert Decimal(result["price"]["clean_price"]) == Decimal(100)
    assert Decimal(result["price"]["dirty_price"]) == Decimal(100)
    assert Decimal(result["price"]["accrued_interest"]) == 0
    assert len(result["schedule"]) == 4


def test_mid_period_accrued_interest_and_identity() -> None:
    result = calculate(
        request_payload(settlement="2022-04-01")
    )

    clean = Decimal(result["price"]["clean_price"])
    dirty = Decimal(result["price"]["dirty_price"])
    accrued = Decimal(result["price"]["accrued_interest"])

    assert accrued == Decimal("1.2500")
    assert clean + accrued == dirty


def test_price_mode_recovers_yield() -> None:
    generated = calculate(
        request_payload(
            settlement="2022-04-01",
            yield_rate="0.06123",
        )
    )
    clean_price = generated["price"]["clean_price"]

    solved = calculate(
        request_payload(
            settlement="2022-04-01",
            mode="price",
            yield_rate=None,
            price=clean_price,
        )
    )

    assert abs(
        Decimal(solved["price"]["yield_rate"]) - Decimal("0.06123")
    ) < Decimal("1e-15")
    assert solved["price"]["iterations"] is not None


def test_risk_metrics_and_chart_series() -> None:
    result = calculate(
        request_payload(settlement="2022-04-01")
    )

    assert Decimal(result["risk"]["modified_duration"]) > 0
    assert Decimal(result["risk"]["convexity"]) > 0
    assert Decimal(result["risk"]["dv01"]) > 0
    assert len(result["charts"]["price_yield"]) > 1
    assert len(result["charts"]["cash_flows"]) == 4
    assert Decimal(
        result["charts"]["pv_breakdown"]["principal"]
    ) > 0


def test_schedule_endpoint() -> None:
    response = client.post(
        "/api/v1/schedule",
        json={"bond": bond_payload()},
    )

    assert response.status_code == 200
    body = response.json()
    assert len(body["schedule"]) == 4
    assert body["schedule"][-1]["principal"] == "100"


@pytest.mark.parametrize(
    "payload",
    [
        request_payload(maturity_date="2021-01-01"),
        request_payload(yield_rate="-3"),
        request_payload(settlement="2021-01-01"),
    ],
)
def test_invalid_inputs_return_400(
    payload: dict[str, object],
) -> None:
    response = client.post("/api/v1/calculate", json=payload)

    assert response.status_code == 400
    assert response.json()["detail"]


def test_missing_mode_value_returns_422() -> None:
    payload = request_payload()
    payload["yield_rate"] = None

    response = client.post("/api/v1/calculate", json=payload)

    assert response.status_code == 422


def test_holiday_adjustment_is_visible_in_schedule() -> None:
    payload = request_payload(
        settlement="2022-01-01",
        business_day_convention="Following",
    )
    payload["bond"]["holidays"] = ["2022-07-01", "2022-07-04"]

    result = calculate(payload)
    july_payment = next(
        row["payment_date"]
        for row in result["schedule"]
        if row["accrual_end"] == "2022-07-01"
    )

    assert july_payment == "2022-07-05"
