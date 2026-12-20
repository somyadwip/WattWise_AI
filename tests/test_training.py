import json

import numpy as np
import pandas as pd

from model.predict import forecast_next_day, predict_feeder
from model.train import train_models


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
    assert metrics["MH01"]["test_samples"] >= 20
    assert {"mae", "rmse", "mape", "r2"} == set(
        metrics["MH01"]["models"]["ridge"]
    )
    assert (reports / "ML_REPORT.md").is_file()
    saved = json.loads((artifacts / "MH01_ridge.json").read_text())
    assert len(saved["coefficients"]) == 13
    metadata = json.loads((artifacts / "MH01_metadata.json").read_text())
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
