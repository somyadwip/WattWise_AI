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
    monkeypatch.delenv("WATTWISE_CORS_ORIGINS", raising=False)
    configure_database(f"sqlite:///{tmp_path / 'api-test.sqlite'}")
    application = create_app()
    with TestClient(application) as test_client:
        yield test_client
    configure_database("sqlite://")


def test_health_check_creates_data_directory_and_uses_configured_cors(
    tmp_path, monkeypatch
):
    origin = "https://wattwise-web.onrender.com"
    data_directory = tmp_path / "startup-data"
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


def test_cors_allows_anonymous_workspace_header(client):
    response = client.options(
        "/api/profile",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "x-workspace-id",
        },
    )
    assert response.status_code == 200
    assert "x-workspace-id" in response.headers["access-control-allow-headers"].lower()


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
    mh01_models = models["models"]["MH01"]
    assert mh01_models["ridge"]["implementation"] == "Custom NumPy (L2 Ridge)"
    assert mh01_models["random_forest"]["implementation"] == "Custom NumPy (CART Ensemble)"
    assert mh01_models["isolation_forest"]["implementation"] == "Custom NumPy (Isolation Trees)"
    assert mh01_models["scaler"]["implementation"] == "Custom NumPy StandardScaler"
    assert mh01_models["train_samples"] == 268
    assert mh01_models["validation_samples"] == 57
    assert mh01_models["test_samples"] == 58
    assert mh01_models["ridge"]["train_metrics"]["mae"] > 0
    assert mh01_models["ridge"]["validation_metrics"]["mae"] > 0
    assert mh01_models["ensemble"]["implementation"].startswith("Equal-weight")
    assert set(mh01_models["ensemble"]["test_metrics"]) == {
        "mae",
        "rmse",
        "mape",
        "r2",
    }
    report = client.get("/api/reports/ml").json()
    assert "WattWise AI" in report["report"]
    assert "Phase 1" not in report["report"]
    assert "Scratch" not in report["report"]
    assert "from-scratch" not in report["report"].lower()
    assert "MH01_daily.png" in report["figures"]


def test_fresh_anonymous_workspace_returns_non_leaking_empty_contract(client):
    headers = {"X-Workspace-Id": "fresh-empty-workspace"}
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


    assert client.get("/api/profile", headers=headers).json()["user"][
        "workspace_id"
    ] == "fresh-empty-workspace"
    assert client.post("/api/auth/login", json={}).status_code == 404


def test_anonymous_workspaces_are_open_and_isolated(client):
    headers_a = {"X-Workspace-Id": "workspace-a"}
    headers_b = {"X-Workspace-Id": "workspace-b"}

    bill = client.post(
        "/api/bills",
        json={
            "period_start": "2026-01-01",
            "period_end": "2026-01-31",
            "consumption_kwh": 123.4,
            "amount_inr": 500,
        },
        headers=headers_a,
    )
    assert bill.status_code == 201
    bill_id = bill.json()["id"]

    custom_profile = client.put(
        "/api/profile",
        json={
            "name": "A custom tariff",
            "fixed_monthly_charge_inr": 10,
            "tiers": [
                {"up_to_kwh": 100, "rate_inr_per_kwh": 2},
                {"up_to_kwh": None, "rate_inr_per_kwh": 3},
            ],
        },
        headers=headers_a,
    )
    assert custom_profile.status_code == 200
    profile_a = client.get("/api/profile", headers=headers_a).json()
    assert profile_a["is_sample_tariff"] is False
    assert profile_a["user"]["email"] is None
    assert profile_a["user"]["workspace_id"] == "workspace-a"
    profile_b = client.get("/api/profile", headers=headers_b).json()
    assert profile_b["is_sample_tariff"] is True
    assert profile_b["tariff"]["name"] != "A custom tariff"
    assert profile_b["user"]["workspace_id"] == "workspace-b"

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
    appliance = client.post(
        "/api/appliances",
        headers=headers_a,
        json={
            "name": "Heat pump",
            "rated_watts": 1200,
            "hours_per_day": 3,
            "quantity": 1,
        },
    )
    assert appliance.status_code == 201
    appliance_id = appliance.json()["id"]
    assert len(client.get("/api/appliances", headers=headers_a).json()["appliances"]) == 1
    assert client.get("/api/appliances", headers=headers_b).json()["appliances"] == []
    assert client.delete(
        f"/api/appliances/{appliance_id}", headers=headers_b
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


def test_missing_workspace_header_uses_public_workspace(client):
    profile = client.get("/api/profile")
    assert profile.status_code == 200
    assert profile.json()["user"]["workspace_id"] == "public-workspace"


def test_empty_workspace_header_is_not_treated_as_public_workspace(client):
    response = client.get("/api/profile", headers={"X-Workspace-Id": ""})
    assert response.status_code == 422


def test_upload_requires_explicit_consumption_column(client):
    headers = {"X-Workspace-Id": "invalid-upload-workspace"}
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
