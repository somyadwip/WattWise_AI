import math
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.app as app_module
from api.app import create_app
from api.database import configure_database


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("WATTWISE_JWT_SECRET", "test-signing-key-with-at-least-32-bytes")
    monkeypatch.delenv("WATTWISE_CORS_ORIGINS", raising=False)
    configure_database(f"sqlite:///{tmp_path / 'api-test.sqlite'}")
    application = create_app()
    with TestClient(application) as test_client:
        yield test_client
    configure_database("sqlite://")


def _register(client: TestClient, email: str) -> tuple[dict, dict[str, str]]:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "a-strong-password"},
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    return payload, {"Authorization": f"Bearer {payload['access_token']}"}


def test_health_check_creates_data_directory_and_uses_configured_cors(
    tmp_path, monkeypatch
):
    origin = "https://wattwise-web.onrender.com"
    data_directory = tmp_path / "startup-data"
    monkeypatch.setenv("WATTWISE_JWT_SECRET", "test-signing-key-with-at-least-32-bytes")
    monkeypatch.setenv("WATTWISE_CORS_ORIGINS", f" {origin}, https://another.example ")
    monkeypatch.setattr(app_module, "DATA_DIR", data_directory)
    configure_database(f"sqlite:///{tmp_path / 'deployment-test.sqlite'}")
    try:
        with TestClient(create_app()) as test_client:
            response = test_client.get("/health", headers={"Origin": origin})
            assert response.status_code == 200
            assert response.json() == {"status": "ok"}
            assert response.headers["access-control-allow-origin"] == origin
            assert data_directory.is_dir()
    finally:
        configure_database("sqlite://")


def test_health_check_allows_default_vite_origins(client):
    response = client.get(
        "/health", headers={"Origin": "http://localhost:5173"}
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


@pytest.mark.parametrize(
    ("meter_id", "location", "feeder_type"),
    [
        ("MH01", "Mathura", "Peri-Urban"),
        ("BR02", "Bareilly", "Urban Municipal"),
    ],
)
def test_historical_dashboard_and_analytics_match_cleaned_totals(
    client, meter_id, location, feeder_type
):
    expected_daily = pd.read_csv(
        ROOT / "Dataset" / "cleaned" / f"{meter_id}_daily.csv"
    )
    expected_hourly = pd.read_csv(
        ROOT / "Dataset" / "cleaned" / f"{meter_id}_hourly.csv"
    )
    expected_monthly = pd.read_csv(
        ROOT / "Dataset" / "cleaned" / f"{meter_id}_monthly.csv"
    )
    dashboard = client.get(
        "/api/dashboard/summary", params={"meter_id": meter_id}
    ).json()
    overview = client.get(
        "/api/analytics/overview", params={"meter_id": meter_id}
    ).json()

    assert dashboard["has_data"] is True
    assert dashboard["location"] == location
    assert dashboard["feeder_type"] == feeder_type
    assert dashboard["source"] == "CEEW Historical Study (2019–2021)"
    assert dashboard["is_live_telemetry"] is False
    if meter_id == "MH01":
        assert dashboard["coverage"]["calendar_days"] == 659
        assert dashboard["coverage"]["observed_dates"] == 399
        assert dashboard["coverage"]["complete_observed_days"] == 397
        assert dashboard["coverage"]["incomplete_observed_days"] == 2
        assert dashboard["coverage"]["missing_calendar_days"] == 260
    else:
        assert dashboard["coverage"]["calendar_days"] == 607
        assert dashboard["coverage"]["observed_dates"] == 405
        assert dashboard["coverage"]["complete_observed_days"] == 405
        assert dashboard["coverage"]["incomplete_observed_days"] == 0
        assert dashboard["coverage"]["missing_calendar_days"] == 202
    assert overview["location"] == location
    assert math.isclose(
        overview["daily_total_consumption_kwh"],
        expected_daily["consumption_kwh"].sum(),
        rel_tol=1e-10,
    )
    assert math.isclose(
        overview["hourly_total_consumption_kwh"],
        expected_hourly["consumption_kwh"].sum(),
        rel_tol=1e-10,
    )
    assert math.isclose(
        overview["monthly_total_consumption_kwh"],
        expected_monthly["consumption_kwh"].sum(),
        rel_tol=1e-10,
    )


def test_historical_statistics_forecasts_anomalies_and_reports_are_available(client):
    stats = client.get(
        "/api/analytics/statistics", params={"meter_id": "MH01"}
    ).json()
    assert stats["statistics"]["count"] == 399
    assert stats["source"] == "CEEW Historical Study (2019–2021)"

    forecast = client.get(
        "/api/ml/forecast",
        params={"meter_id": "BR02", "horizon": 7},
    ).json()
    assert forecast["has_data"] is True
    assert len(forecast["forecasts"]) == 7
    forecast_dates = [row["date"] for row in forecast["forecasts"]]
    assert len(set(forecast_dates)) == 7
    assert pd.to_datetime(forecast_dates).is_monotonic_increasing
    assert forecast["total_predicted_consumption_kwh"] > 0

    anomalies = client.get(
        "/api/ml/anomalies", params={"meter_id": "MH01"}
    ).json()
    assert anomalies["has_data"] is True
    assert anomalies["anomaly_count"] == len(anomalies["anomalies"])
    assert anomalies["analyzed_days"] > 0
    assert math.isclose(
        anomalies["anomaly_rate"],
        anomalies["anomaly_count"] / anomalies["analyzed_days"],
    )

    models = client.get("/api/ml/models").json()
    assert models["models"]["MH01"]["ridge"]["implementation"] == "ScratchRidgeRegression"
    report = client.get("/api/reports/ml").json()
    assert "WattWise AI" in report["report"]
    assert "MH01_daily.png" in report["figures"]


def test_new_user_source_endpoints_return_non_leaking_empty_contract(client):
    _, headers = _register(client, "empty@example.test")
    endpoints = [
        "/api/dashboard/summary",
        "/api/analytics/overview",
        "/api/analytics/statistics",
        "/api/ml/forecast",
        "/api/ml/anomalies",
        "/api/recommendations",
        "/api/simulator/savings",
    ]
    for endpoint in endpoints:
        response = client.get(endpoint, params={"meter_id": "user"}, headers=headers)
        if endpoint == "/api/simulator/savings":
            response = client.post(
                endpoint,
                params={"meter_id": "user"},
                json={"reduction_percent": 10},
                headers=headers,
            )
        assert response.status_code == 200, (endpoint, response.text)
        body = response.json()
        assert body["has_data"] is False, (endpoint, body)
        assert body["status"] in {"empty", "insufficient_data"}, (endpoint, body)
        assert body["total_predicted_consumption_kwh"] is None, (endpoint, body)
        assert body["forecasts"] == [], (endpoint, body)
        assert body["anomalies"] == [], (endpoint, body)
        assert body["meter_id"] == "user", (endpoint, body)
        assert body["location"] is None, (endpoint, body)
        assert body["source_type"] == "user_provided", (endpoint, body)


def test_users_cannot_read_or_delete_each_others_bills_uploads_or_profile(client):
    user_a, headers_a = _register(client, "a@example.test")
    user_b, headers_b = _register(client, "b@example.test")

    bill = client.post(
        "/api/bills",
        headers=headers_a,
        json={
            "period_start": "2026-01-01",
            "period_end": "2026-01-31",
            "consumption_kwh": 123.4,
            "amount_inr": 500,
        },
    )
    assert bill.status_code == 201
    bill_id = bill.json()["id"]

    custom_profile = client.put(
        "/api/profile",
        headers=headers_a,
        json={
            "name": "A custom tariff",
            "fixed_monthly_charge_inr": 10,
            "tiers": [
                {"up_to_kwh": 100, "rate_inr_per_kwh": 2},
                {"up_to_kwh": None, "rate_inr_per_kwh": 3},
            ],
        },
    )
    assert custom_profile.status_code == 200
    assert client.get("/api/profile", headers=headers_a).json()[
        "is_sample_tariff"
    ] is False
    profile_b = client.get("/api/profile", headers=headers_b).json()
    assert profile_b["is_sample_tariff"] is True
    assert profile_b["tariff"]["name"] != "A custom tariff"

    csv_content = (
        "x_Timestamp,t_kWh\n"
        + "\n".join(
            f"2026-01-{day:02d} 00:00:00,{day / 10}" for day in range(1, 21)
        )
    )
    upload = client.post(
        "/api/ingestion/upload-csv",
        headers=headers_a,
        files={"file": ("personal.csv", csv_content, "text/csv")},
    )
    assert upload.status_code == 201, upload.text
    upload_id = upload.json()["id"]

    assert len(client.get("/api/bills", headers=headers_a).json()["bills"]) == 1
    assert client.get("/api/bills", headers=headers_b).json()["bills"] == []
    assert len(
        client.get("/api/ingestion/uploads", headers=headers_a).json()["uploads"]
    ) == 1
    assert client.get("/api/ingestion/uploads", headers=headers_b).json()["uploads"] == []
    assert client.delete(
        f"/api/bills/{bill_id}", headers=headers_b
    ).status_code == 404
    assert client.delete(
        f"/api/ingestion/uploads/{upload_id}", headers=headers_b
    ).status_code == 404

    own_forecast = client.get(
        "/api/ml/forecast",
        params={"meter_id": "user", "horizon": 1},
        headers=headers_a,
    )
    assert own_forecast.status_code == 200
    assert own_forecast.json()["has_data"] is True
    assert own_forecast.json()["total_predicted_consumption_kwh"] is not None
    own_dashboard = client.get(
        "/api/dashboard/summary",
        params={"meter_id": "user"},
        headers=headers_a,
    ).json()
    assert own_dashboard["has_data"] is True
    assert own_dashboard["source_type"] == "user_provided"
    assert own_dashboard["location"] is None
    own_anomalies = client.get(
        "/api/ml/anomalies",
        params={"meter_id": "user"},
        headers=headers_a,
    ).json()
    assert own_anomalies["has_data"] is True
    own_overview = client.get(
        "/api/analytics/overview",
        params={"meter_id": "user"},
        headers=headers_a,
    ).json()
    assert own_overview["source_type"] == "user_provided"
    assert math.isclose(own_overview["daily_total_consumption_kwh"], 21.0)
    other_forecast = client.get(
        "/api/ml/forecast",
        params={"meter_id": "user"},
        headers=headers_b,
    ).json()
    assert other_forecast["has_data"] is False
    assert other_forecast["total_predicted_consumption_kwh"] is None
    assert user_a["user"]["id"] != user_b["user"]["id"]


def test_upload_requires_explicit_consumption_column(client):
    _, headers = _register(client, "invalid@example.test")
    response = client.post(
        "/api/ingestion/upload-csv",
        headers=headers,
        files={
            "file": (
                "cumulative.csv",
                "timestamp,meter_reading\n2026-01-01,10\n",
                "text/csv",
            )
        },
    )
    assert response.status_code == 422
    assert "cumulative meter readings" in response.json()["detail"]
