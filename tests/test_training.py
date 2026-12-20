import json

import numpy as np
import pandas as pd

from model.predict import forecast_next_day, predict_feeder
from model.train import train_models
from src.preprocess import (
    build_time_series_features,
    chronological_train_validation_test_split,
)


def test_training_writes_real_metrics_and_forecast_artifacts(tmp_path):
    cleaned = tmp_path / "cleaned"
    artifacts = tmp_path / "artifacts"
    reports = tmp_path / "reports"
    cleaned.mkdir()
    dates = pd.date_range("2021-01-01", periods=120, freq="D")
    values = 100 + 0.1 * np.arange(len(dates)) + 8 * np.sin(
        2 * np.pi * dates.dayofweek.to_numpy() / 7
    )
    for feeder_id, offset in (("MH01", 0), ("BR02", 30)):
        pd.DataFrame(
            {"date": dates, "consumption_kwh": values + offset}
        ).to_csv(cleaned / f"{feeder_id}_daily.csv", index=False)
        hourly_dates = pd.date_range(dates[0], periods=len(dates) * 24, freq="h")
        pd.DataFrame(
            {
                "timestamp": hourly_dates,
                "consumption_kwh": np.repeat((values + offset) / 24, 24),
            }
        ).to_csv(cleaned / f"{feeder_id}_hourly.csv", index=False)

    metrics = train_models(cleaned, artifacts, reports)
    assert set(metrics) == {"MH01", "BR02"}
    expected_daily = pd.read_csv(cleaned / "MH01_daily.csv", parse_dates=["date"])
    features, target = build_time_series_features(expected_daily)
    x_train, x_validation, x_test, y_train, y_validation, y_test = (
        chronological_train_validation_test_split(
            features.to_numpy(), target.to_numpy()
        )
    )
    result = metrics["MH01"]
    assert (
        result["train_samples"],
        result["validation_samples"],
        result["test_samples"],
    ) == (len(y_train), len(y_validation), len(y_test))
    assert result["final_fit_samples"] == len(y_train) + len(y_validation)
    assert set(result["train_metrics"]) == {"ridge", "random_forest"}
    assert set(result["validation_metrics"]) == {"ridge", "random_forest"}
    assert set(result["test_metrics"]) == {"ridge", "random_forest"}
    assert {"mae", "rmse", "mape", "r2"} == set(
        result["train_metrics"]["ridge"]
    )
    assert (reports / "ml_metrics.json").is_file()
    assert "70% training / 15% validation / 15% test" in (
        reports / "ML_REPORT.md"
    ).read_text()
    assert {"mae", "rmse", "mape", "r2"} == set(
        metrics["MH01"]["models"]["ridge"]
    )
    assert (reports / "ML_REPORT.md").is_file()
    saved = json.loads((artifacts / "MH01_ridge.json").read_text())
    assert len(saved["coefficients"]) == 13
    metadata = json.loads((artifacts / "MH01_metadata.json").read_text())
    assert metadata["split"] == (
        "chronological 70% train / 15% validation / 15% test"
    )
    assert metadata["train_samples"] == len(y_train)
    assert metadata["validation_samples"] == len(y_validation)
    assert metadata["test_samples"] == len(y_test)
    assert metadata["final_fit_samples"] == len(y_train) + len(y_validation)
    assert metadata["train_metrics"] == result["train_metrics"]
    assert metadata["validation_metrics"] == result["validation_metrics"]
    assert metadata["test_metrics"] == result["test_metrics"]
    assert metadata["anomaly_training_samples"] == len(y_train)
    assert metadata["anomaly_test_samples"] == len(y_test)
    with np.load(artifacts / "MH01_scaler.npz") as scaler:
        assert np.allclose(scaler["mean"], x_train.mean(axis=0))
    assert metadata["anomaly_feature_names"] == [
        "consumption_kwh",
        "day_over_day_change_kwh",
        "deviation_from_7day_mean_kwh",
        "hourly_peak_to_mean_ratio",
    ]
    historical = predict_feeder("MH01", cleaned, artifacts)
    assert len(historical) == len(dates) - 14
    assert historical["anomaly_score"].notna().all()

    forecast = forecast_next_day("MH01", cleaned, artifacts)
    assert forecast.loc[0, "date"] == pd.Timestamp("2021-05-01")
    assert np.isfinite(forecast.loc[0, "ridge_prediction_kwh"])
