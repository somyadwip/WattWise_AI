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
    chronological_train_validation_test_split,
)

RIDGE_ALPHA_GRID = (0.1, 1.0, 10.0, 50.0, 100.0)
FOREST_GRID = tuple(
    (n_estimators, max_depth, min_samples_split)
    for n_estimators in (20, 40)
    for max_depth in (4, 8)
    for min_samples_split in (2, 5)
)


def _regression_metrics(
    actual: np.ndarray, predicted: np.ndarray
) -> dict[str, float]:
    return {
        "mae": mae(actual, predicted),
        "rmse": rmse(actual, predicted),
        "mape": mape(actual, predicted),
        "r2": r2_score(actual, predicted),
    }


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
        (
            x_train,
            x_validation,
            x_test,
            y_train,
            y_validation,
            y_test,
        ) = chronological_train_validation_test_split(
            features.to_numpy(), target.to_numpy()
        )
        train_samples = len(y_train)
        validation_samples = len(y_validation)
        test_samples = len(y_test)
        validation_end = train_samples + validation_samples
        train_dates = features.index[:train_samples]
        validation_dates = features.index[train_samples:validation_end]
        test_dates = features.index[validation_end:]

        scaler = ScratchStandardScaler().fit(x_train)
        x_train_scaled = scaler.transform(x_train)
        x_validation_scaled = scaler.transform(x_validation)
        x_test_scaled = scaler.transform(x_test)

        ridge_validation: dict[float, float] = {}
        ridge_candidates: dict[float, ScratchRidgeRegression] = {}
        for alpha in RIDGE_ALPHA_GRID:
            candidate = ScratchRidgeRegression(alpha=alpha).fit(
                x_train_scaled, y_train
            )
            ridge_candidates[alpha] = candidate
            ridge_validation[alpha] = rmse(
                y_validation, candidate.predict(x_validation_scaled)
            )
        selected_alpha = min(ridge_validation, key=ridge_validation.get)
        selected_ridge_candidate = ridge_candidates[selected_alpha]
        ridge_train_metrics = _regression_metrics(
            y_train, selected_ridge_candidate.predict(x_train_scaled)
        )
        ridge_validation_metrics = _regression_metrics(
            y_validation, selected_ridge_candidate.predict(x_validation_scaled)
        )

        forest_validation: dict[str, float] = {}
        forest_candidates: dict[str, ScratchRandomForestRegressor] = {}
        for n_estimators, max_depth, min_samples_split in FOREST_GRID:
            candidate = ScratchRandomForestRegressor(
                n_estimators=n_estimators,
                max_depth=max_depth,
                min_samples_split=min_samples_split,
                min_samples_leaf=2,
                max_features="sqrt",
                random_state=42,
            ).fit(x_train_scaled, y_train)
            key = f"{n_estimators}:{max_depth}:{min_samples_split}"
            forest_candidates[key] = candidate
            forest_validation[key] = rmse(
                y_validation, candidate.predict(x_validation_scaled)
            )
        selected_forest = min(forest_validation, key=forest_validation.get)
        selected_forest_candidate = forest_candidates[selected_forest]
        selected_n_estimators, selected_max_depth, selected_min_samples_split = (
            int(value) for value in selected_forest.split(":")
        )
        forest_train_metrics = _regression_metrics(
            y_train, selected_forest_candidate.predict(x_train_scaled)
        )
        forest_validation_metrics = _regression_metrics(
            y_validation, selected_forest_candidate.predict(x_validation_scaled)
        )

        x_train_validation_scaled = np.concatenate(
            [x_train_scaled, x_validation_scaled], axis=0
        )
        y_train_validation = np.concatenate([y_train, y_validation], axis=0)
        ridge = ScratchRidgeRegression(alpha=selected_alpha).fit(
            x_train_validation_scaled, y_train_validation
        )
        forest = ScratchRandomForestRegressor(
            n_estimators=selected_n_estimators,
            max_depth=selected_max_depth,
            min_samples_split=selected_min_samples_split,
            min_samples_leaf=2,
            max_features="sqrt",
            random_state=42,
        ).fit(x_train_validation_scaled, y_train_validation)

        anomaly_features = build_anomaly_features(
            daily, hourly, dates=features.index
        )
        anomaly_train = anomaly_features.loc[train_dates]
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
        model_metrics = {
            model_name: _regression_metrics(y_test, predicted)
            for model_name, predicted in predictions_by_model.items()
        }
        train_metrics = {
            "ridge": ridge_train_metrics,
            "random_forest": forest_train_metrics,
        }
        validation_metrics = {
            "ridge": ridge_validation_metrics,
            "random_forest": forest_validation_metrics,
        }

        anomaly_labels = isolation.predict(anomaly_test.to_numpy())
        anomaly_scores = isolation.score_samples(anomaly_test.to_numpy())
        results[feeder_id] = {
            "training_samples": int(train_samples),
            "train_samples": int(train_samples),
            "validation_samples": int(validation_samples),
            "test_samples": int(test_samples),
            "final_fit_samples": int(train_samples + validation_samples),
            "train_metrics": train_metrics,
            "validation_metrics": validation_metrics,
            "test_metrics": model_metrics,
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
            "anomaly_training_samples": int(len(anomaly_train)),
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
                    "split": "chronological 70% train / 15% validation / 15% test",
                    "split_percentages": {
                        "train": 0.7,
                        "validation": 0.15,
                        "test": 0.15,
                    },
                    "training_samples": int(train_samples),
                    "train_samples": int(train_samples),
                    "validation_samples": int(validation_samples),
                    "test_samples": int(test_samples),
                    "final_fit_samples": int(train_samples + validation_samples),
                    "train_metrics": train_metrics,
                    "validation_metrics": validation_metrics,
                    "test_metrics": model_metrics,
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
                    "anomaly_test_samples": int(len(anomaly_test)),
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
        "Evaluation uses an ordered 70% training / 15% validation / 15% test split "
        "with no shuffling. The scaler is fit on Training only. Hyperparameters are "
        "selected on Validation; selected regressors are refit on Train+Validation "
        "before final evaluation on the untouched Test partition. MAPE is reported "
        "as a percentage; zero-valued targets are excluded from its denominator.",
        "",
    ]
    for feeder_id, result in results.items():
        lines.extend(
            [
                f"## {feeder_id}",
                "",
                f"- Split samples: Train {result['train_samples']}, "
                f"Validation {result['validation_samples']}, "
                f"Test {result['test_samples']}",
                f"- Final regression fit samples (Train+Validation): "
                f"{result['final_fit_samples']}",
                f"- Isolation Forest fit samples (Training only): "
                f"{result['anomaly_training_samples']}",
                f"- Isolation Forest anomalies in untouched Test: "
                f"{result['anomaly_count']} / {result['anomaly_test_samples']} "
                f"({result['anomaly_rate'] * 100:.2f}%)",
                f"- Selected Ridge alpha (internal validation): "
                f"{result['selected_ridge_alpha']}",
                f"- Selected Random Forest parameters (internal validation): "
                f"{result['selected_random_forest']}",
                f"- Validation RMSE: Ridge {result['ridge_validation_rmse']:.4f}, "
                f"Random Forest {result['random_forest_validation_rmse']:.4f}",
                "",
                "| Model | Partition | MAE (kWh) | RMSE (kWh) | MAPE (%) | R² |",
                "|---|---|---:|---:|---:|---:|",
            ]
        )
        for model_name in ("ridge", "random_forest"):
            for partition_name in ("train_metrics", "validation_metrics", "test_metrics"):
                metrics = result[partition_name][model_name]
                partition = partition_name.removesuffix("_metrics").replace(
                    "validation", "Validation"
                ).replace("train", "Train").replace("test", "Test")
                lines.append(
                    f"| {model_name} | {partition} | {metrics['mae']:.4f} | "
                    f"{metrics['rmse']:.4f} | {metrics['mape'] * 100:.2f} | "
                    f"{metrics['r2']:.4f} |"
                )
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    print(json.dumps(train_models(), indent=2))
