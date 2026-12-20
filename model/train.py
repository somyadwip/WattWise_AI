"""Fit the Phase 1 models and write model artifacts and evaluation reports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from model.isolation_forest import ScratchIsolationForest
from model.metrics import mae, mape, r2_score, rmse
from model.random_forest import ScratchRandomForestRegressor
from model.ridge import ScratchRidgeRegression
from src.preprocess import (
    ScratchStandardScaler,
    build_anomaly_features,
    build_time_series_features,
    chronological_train_test_split,
)

RIDGE_ALPHA_GRID = (0.1, 1.0, 10.0, 50.0, 100.0)
FOREST_GRID = tuple(
    (n_estimators, max_depth, min_samples_split)
    for n_estimators in (20, 40)
    for max_depth in (4, 8)
    for min_samples_split in (2, 5)
)


def train_models(
    cleaned_dir: str | Path | None = None,
    artifacts_dir: str | Path | None = None,
    reports_dir: str | Path | None = None,
) -> dict[str, dict[str, Any]]:
    root = Path(cleaned_dir) if cleaned_dir else Path(__file__).resolve().parents[1] / "Dataset" / "cleaned"
    artifacts = Path(artifacts_dir) if artifacts_dir else Path(__file__).resolve().parent / "artifacts"
    reports = Path(reports_dir) if reports_dir else Path(__file__).resolve().parents[1] / "reports"
    artifacts.mkdir(parents=True, exist_ok=True)
    reports.mkdir(parents=True, exist_ok=True)

    results: dict[str, dict[str, Any]] = {}
    predictions: list[pd.DataFrame] = []
    for feeder_id in ("MH01", "BR02"):
        daily = pd.read_csv(root / f"{feeder_id}_daily.csv", parse_dates=["date"])
        hourly = pd.read_csv(
            root / f"{feeder_id}_hourly.csv", parse_dates=["timestamp"]
        )
        features, target = build_time_series_features(daily)
        if len(features) < 10:
            raise ValueError(
                f"{feeder_id} has only {len(features)} usable daily samples; "
                "at least 10 are required for a chronological evaluation."
            )
        x_train, x_test, y_train, y_test = chronological_train_test_split(
            features.to_numpy(), target.to_numpy(), test_size=0.2
        )
        split_at = len(x_train)
        test_dates = features.index[split_at:]
        validation_at = int(len(x_train) * 0.8)
        if validation_at < 2 or validation_at >= len(x_train):
            raise ValueError(f"{feeder_id} has too few training rows for tuning.")
        x_fit, x_validation = x_train[:validation_at], x_train[validation_at:]
        y_fit, y_validation = y_train[:validation_at], y_train[validation_at:]

        validation_scaler = ScratchStandardScaler().fit(x_fit)
        x_fit_scaled = validation_scaler.transform(x_fit)
        x_validation_scaled = validation_scaler.transform(x_validation)
        ridge_validation = {}
        for alpha in RIDGE_ALPHA_GRID:
            candidate = ScratchRidgeRegression(alpha=alpha).fit(
                x_fit_scaled, y_fit
            )
            ridge_validation[alpha] = rmse(
                y_validation, candidate.predict(x_validation_scaled)
            )
        selected_alpha = min(ridge_validation, key=ridge_validation.get)

        forest_validation = {}
        for n_estimators, max_depth, min_samples_split in FOREST_GRID:
            candidate = ScratchRandomForestRegressor(
                n_estimators=n_estimators,
                max_depth=max_depth,
                min_samples_split=min_samples_split,
                min_samples_leaf=2,
                max_features="sqrt",
                random_state=42,
            ).fit(x_fit_scaled, y_fit)
            key = f"{n_estimators}:{max_depth}:{min_samples_split}"
            forest_validation[key] = rmse(
                y_validation, candidate.predict(x_validation_scaled)
            )
        selected_forest = min(forest_validation, key=forest_validation.get)
        selected_n_estimators, selected_max_depth, selected_min_samples_split = (
            int(value) for value in selected_forest.split(":")
        )

        scaler = ScratchStandardScaler().fit(x_train)
        x_train_scaled = scaler.transform(x_train)
        x_test_scaled = scaler.transform(x_test)
        ridge = ScratchRidgeRegression(alpha=selected_alpha).fit(
            x_train_scaled, y_train
        )
        forest = ScratchRandomForestRegressor(
            n_estimators=selected_n_estimators,
            max_depth=selected_max_depth,
            min_samples_split=selected_min_samples_split,
            min_samples_leaf=2,
            max_features="sqrt",
            random_state=42,
        ).fit(x_train_scaled, y_train)

        anomaly_features = build_anomaly_features(
            daily, hourly, dates=features.index
        )
        anomaly_train = anomaly_features.loc[features.index[:split_at]]
        anomaly_test = anomaly_features.loc[test_dates]
        isolation = ScratchIsolationForest(
            n_estimators=100,
            max_samples="auto",
            contamination=0.05,
            random_state=42,
        ).fit(anomaly_train.to_numpy())

        predictions_by_model = {
            "ridge": ridge.predict(x_test_scaled),
            "random_forest": forest.predict(x_test_scaled),
        }
        model_metrics = {}
        for model_name, predicted in predictions_by_model.items():
            model_metrics[model_name] = {
                "mae": mae(y_test, predicted),
                "rmse": rmse(y_test, predicted),
                "mape": mape(y_test, predicted),
                "r2": r2_score(y_test, predicted),
            }

        anomaly_labels = isolation.predict(anomaly_test.to_numpy())
        anomaly_scores = isolation.score_samples(anomaly_test.to_numpy())
        results[feeder_id] = {
            "training_samples": int(len(y_train)),
            "test_samples": int(len(y_test)),
            "models": model_metrics,
            "selected_ridge_alpha": selected_alpha,
            "ridge_validation_rmse": ridge_validation[selected_alpha],
            "selected_random_forest": {
                "n_estimators": selected_n_estimators,
                "max_depth": selected_max_depth,
                "min_samples_split": selected_min_samples_split,
            },
            "random_forest_validation_rmse": forest_validation[selected_forest],
            "anomaly_count": int(np.count_nonzero(anomaly_labels == -1)),
            "anomaly_test_samples": int(len(anomaly_labels)),
            "anomaly_rate": float(np.mean(anomaly_labels == -1)),
        }
        predictions.append(
            pd.DataFrame(
                {
                    "feeder_id": feeder_id,
                    "date": test_dates.strftime("%Y-%m-%d"),
                    "actual_kwh": y_test,
                    "ridge_prediction_kwh": predictions_by_model["ridge"],
                    "random_forest_prediction_kwh": predictions_by_model["random_forest"],
                    "anomaly_score": anomaly_scores,
                    "is_anomaly": anomaly_labels == -1,
                }
            )
        )

        (artifacts / f"{feeder_id}_ridge.json").write_text(
            json.dumps(ridge.to_dict(), indent=2), encoding="utf-8"
        )
        (artifacts / f"{feeder_id}_random_forest.json").write_text(
            json.dumps(forest.to_dict(), indent=2), encoding="utf-8"
        )
        (artifacts / f"{feeder_id}_isolation_forest.json").write_text(
            json.dumps(isolation.to_dict(), indent=2), encoding="utf-8"
        )
        (artifacts / f"{feeder_id}_metadata.json").write_text(
            json.dumps(
                {
                    "feature_names": features.columns.tolist(),
                    "split": "chronological 80% train / 20% test",
                    "training_samples": int(len(y_train)),
                    "test_samples": int(len(y_test)),
                    "selected_ridge_alpha": selected_alpha,
                    "ridge_validation_rmse": ridge_validation[selected_alpha],
                    "ridge_validation_grid": {
                        str(alpha): score
                        for alpha, score in ridge_validation.items()
                    },
                    "selected_random_forest": results[feeder_id][
                        "selected_random_forest"
                    ],
                    "random_forest_validation_rmse": forest_validation[
                        selected_forest
                    ],
                    "random_forest_validation_grid": forest_validation,
                    "anomaly_feature_names": anomaly_features.columns.tolist(),
                    "anomaly_training_samples": int(len(anomaly_train)),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        np.savez(
            artifacts / f"{feeder_id}_scaler.npz",
            mean=scaler.mean_,
            scale=scaler.scale_,
        )

    pd.concat(predictions, ignore_index=True).to_csv(
        reports / "test_predictions.csv", index=False
    )
    _write_report(results, reports / "ML_REPORT.md")
    (reports / "ml_metrics.json").write_text(
        json.dumps(results, indent=2), encoding="utf-8"
    )
    return results


def _write_report(results: dict[str, dict[str, Any]], path: Path) -> None:
    lines = [
        "# WattWise AI — Phase 1 ML Report",
        "",
        "Evaluation uses a chronological 80/20 split. MAPE is reported as a percentage; "
        "zero-valued targets are excluded from its denominator.",
        "",
    ]
    for feeder_id, result in results.items():
        lines.extend(
            [
                f"## {feeder_id}",
                "",
                f"- Training samples: {result['training_samples']}",
                f"- Test samples: {result['test_samples']}",
                f"- Isolation Forest anomalies in test: {result['anomaly_count']} / "
                f"{result['anomaly_test_samples']} "
                f"({result['anomaly_rate'] * 100:.2f}%)",
                f"- Selected Ridge alpha (internal validation): "
                f"{result['selected_ridge_alpha']}",
                f"- Selected Random Forest parameters (internal validation): "
                f"{result['selected_random_forest']}",
                "",
                "| Model | MAE (kWh) | RMSE (kWh) | MAPE (%) | R² |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        for model_name, metrics in result["models"].items():
            lines.append(
                f"| {model_name} | {metrics['mae']:.4f} | {metrics['rmse']:.4f} | "
                f"{metrics['mape'] * 100:.2f} | {metrics['r2']:.4f} |"
            )
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    print(json.dumps(train_models(), indent=2))
