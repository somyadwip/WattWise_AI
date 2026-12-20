"""Load trained Phase 1 artifacts and predict future daily consumption."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from model.isolation_forest import ScratchIsolationForest
from model.random_forest import ScratchRandomForestRegressor
from model.ridge import ScratchRidgeRegression
from src.preprocess import (
    ScratchStandardScaler,
    build_anomaly_features,
    build_next_day_features,
    build_time_series_features,
)


def predict_feeder(
    feeder_id: str,
    cleaned_dir: str | Path | None = None,
    artifacts_dir: str | Path | None = None,
) -> pd.DataFrame:
    feeder_id = feeder_id.upper()
    if feeder_id not in ("MH01", "BR02"):
        raise ValueError(f"Unsupported feeder ID: {feeder_id}")
    root = Path(cleaned_dir) if cleaned_dir else Path(__file__).resolve().parents[1] / "Dataset" / "cleaned"
    artifacts = Path(artifacts_dir) if artifacts_dir else Path(__file__).resolve().parent / "artifacts"
    daily = pd.read_csv(root / f"{feeder_id}_daily.csv", parse_dates=["date"])
    hourly = pd.read_csv(
        root / f"{feeder_id}_hourly.csv", parse_dates=["timestamp"]
    )
    features, target = build_time_series_features(daily)
    metadata = json.loads(
        (artifacts / f"{feeder_id}_metadata.json").read_text(encoding="utf-8")
    )
    expected_names = metadata["feature_names"]
    if features.columns.tolist() != expected_names:
        raise ValueError(f"Feature schema mismatch for {feeder_id}.")

    with np.load(artifacts / f"{feeder_id}_scaler.npz") as saved:
        scaler = ScratchStandardScaler()
        scaler.mean_ = saved["mean"]
        scaler.scale_ = saved["scale"]
    x_scaled = scaler.transform(features.to_numpy())
    ridge = ScratchRidgeRegression.from_dict(
        json.loads((artifacts / f"{feeder_id}_ridge.json").read_text(encoding="utf-8"))
    )
    forest = ScratchRandomForestRegressor.from_dict(
        json.loads(
            (artifacts / f"{feeder_id}_random_forest.json").read_text(encoding="utf-8")
        )
    )
    isolation = ScratchIsolationForest.from_dict(
        json.loads(
            (artifacts / f"{feeder_id}_isolation_forest.json").read_text(
                encoding="utf-8"
            )
        )
    )
    anomaly_features = build_anomaly_features(daily, hourly, dates=features.index)
    return pd.DataFrame(
        {
            "feeder_id": feeder_id,
            "date": features.index,
            "actual_kwh": target.to_numpy(),
            "ridge_prediction_kwh": ridge.predict(x_scaled),
            "random_forest_prediction_kwh": forest.predict(x_scaled),
            "anomaly_score": isolation.score_samples(anomaly_features.to_numpy()),
            "is_anomaly": isolation.predict(anomaly_features.to_numpy()) == -1,
        }
    )


def predict_all(
    cleaned_dir: str | Path | None = None,
    artifacts_dir: str | Path | None = None,
    output_path: str | Path | None = None,
) -> pd.DataFrame:
    predictions = pd.concat(
        [
            predict_feeder(feeder, cleaned_dir, artifacts_dir)
            for feeder in ("MH01", "BR02")
        ],
        ignore_index=True,
    )
    if output_path is None:
        output_path = Path(__file__).resolve().parents[1] / "reports" / "predictions.csv"
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    predictions.to_csv(target, index=False)
    return predictions


def forecast_next_day(
    feeder_id: str,
    cleaned_dir: str | Path | None = None,
    artifacts_dir: str | Path | None = None,
) -> pd.DataFrame:
    """Forecast the next calendar day using recent complete observations."""
    feeder_id = feeder_id.upper()
    if feeder_id not in ("MH01", "BR02"):
        raise ValueError(f"Unsupported feeder ID: {feeder_id}")
    root = Path(cleaned_dir) if cleaned_dir else Path(__file__).resolve().parents[1] / "Dataset" / "cleaned"
    artifacts = Path(artifacts_dir) if artifacts_dir else Path(__file__).resolve().parent / "artifacts"
    daily = pd.read_csv(root / f"{feeder_id}_daily.csv", parse_dates=["date"])
    features, forecast_date = build_next_day_features(daily)
    metadata = json.loads(
        (artifacts / f"{feeder_id}_metadata.json").read_text(encoding="utf-8")
    )
    if features.columns.tolist() != metadata["feature_names"]:
        raise ValueError(f"Feature schema mismatch for {feeder_id}.")
    with np.load(artifacts / f"{feeder_id}_scaler.npz") as saved:
        scaler = ScratchStandardScaler()
        scaler.mean_ = saved["mean"]
        scaler.scale_ = saved["scale"]
    x_scaled = scaler.transform(features.to_numpy())
    ridge = ScratchRidgeRegression.from_dict(
        json.loads((artifacts / f"{feeder_id}_ridge.json").read_text(encoding="utf-8"))
    )
    forest = ScratchRandomForestRegressor.from_dict(
        json.loads(
            (artifacts / f"{feeder_id}_random_forest.json").read_text(encoding="utf-8")
        )
    )
    return pd.DataFrame(
        {
            "feeder_id": feeder_id,
            "date": [forecast_date],
            "ridge_prediction_kwh": ridge.predict(x_scaled),
            "random_forest_prediction_kwh": forest.predict(x_scaled),
        }
    )


def forecast_all(
    cleaned_dir: str | Path | None = None,
    artifacts_dir: str | Path | None = None,
    output_path: str | Path | None = None,
) -> pd.DataFrame:
    forecasts = pd.concat(
        [
            forecast_next_day(feeder, cleaned_dir, artifacts_dir)
            for feeder in ("MH01", "BR02")
        ],
        ignore_index=True,
    )
    if output_path is None:
        output_path = Path(__file__).resolve().parents[1] / "reports" / "next_day_forecasts.csv"
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    forecasts.to_csv(target, index=False)
    return forecasts


if __name__ == "__main__":
    print(predict_all().tail())
