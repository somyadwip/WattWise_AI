"""Descriptive statistics for the cleaned daily feeder consumption series."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


def _number(value: float) -> float | None:
    return float(value) if np.isfinite(value) else None


def describe_daily(daily: pd.DataFrame) -> dict[str, Any]:
    values = pd.to_numeric(daily["consumption_kwh"], errors="coerce").dropna()
    dates = pd.to_datetime(daily.loc[values.index, "date"], errors="coerce")
    array = values.to_numpy(dtype=float)
    if array.size == 0:
        raise ValueError("Cannot compute statistics for an empty daily series.")
    mean = float(np.mean(array))
    median = float(np.median(array))
    std = float(np.std(array, ddof=1)) if array.size > 1 else 0.0
    centered = array - mean
    second_moment = float(np.mean(centered**2))
    skewness = (
        float(np.mean(centered**3) / second_moment**1.5)
        if second_moment > 0
        else 0.0
    )
    kurtosis = (
        float(np.mean(centered**4) / second_moment**2 - 3)
        if second_moment > 0
        else 0.0
    )
    indexed = pd.Series(array, index=dates)
    lag_autocorrelation = {}
    for lag in (1, 7, 30):
        corr = indexed.autocorr(lag=lag) if len(indexed) > lag else np.nan
        lag_autocorrelation[str(lag)] = _number(float(corr))
    weekend = dates.dt.dayofweek >= 5
    weekday_values = array[~weekend.to_numpy()]
    weekend_values = array[weekend.to_numpy()]
    weekday_mean = float(weekday_values.mean()) if weekday_values.size else np.nan
    weekend_mean = float(weekend_values.mean()) if weekend_values.size else np.nan
    return {
        "count": int(array.size),
        "mean": mean,
        "median": median,
        "std": std,
        "iqr": float(np.percentile(array, 75) - np.percentile(array, 25)),
        "skewness": skewness,
        "kurtosis_excess": kurtosis,
        "peak_to_average_ratio": (
            float(np.max(array) / mean) if mean != 0 else None
        ),
        "weekday_vs_weekend": {
            "weekday_count": int(weekday_values.size),
            "weekend_count": int(weekend_values.size),
            "weekday_mean_kwh": _number(weekday_mean),
            "weekend_mean_kwh": _number(weekend_mean),
            "weekend_minus_weekday_kwh": _number(weekend_mean - weekday_mean),
        },
        "lag_autocorrelations": lag_autocorrelation,
    }


def generate_statistics(
    cleaned_dir: str | Path | None = None,
    reports_dir: str | Path | None = None,
) -> dict[str, dict[str, Any]]:
    root = Path(cleaned_dir) if cleaned_dir else Path(__file__).resolve().parents[1] / "Dataset" / "cleaned"
    output = Path(reports_dir) if reports_dir else Path(__file__).resolve().parents[1] / "reports"
    output.mkdir(parents=True, exist_ok=True)
    summary = {}
    for feeder_id in ("MH01", "BR02"):
        daily = pd.read_csv(root / f"{feeder_id}_daily.csv", parse_dates=["date"])
        summary[feeder_id] = describe_daily(daily)
    (output / "statistics_summary.json").write_text(
        json.dumps(summary, indent=2, allow_nan=False), encoding="utf-8"
    )
    lines = ["# Descriptive Statistics", ""]
    for feeder_id, stats in summary.items():
        lines.extend(
            [
                f"## {feeder_id}",
                "",
                f"- Observed daily values: {stats['count']}",
                f"- Mean / median (kWh): {stats['mean']:.3f} / {stats['median']:.3f}",
                f"- Standard deviation (kWh): {stats['std']:.3f}",
                f"- IQR (kWh): {stats['iqr']:.3f}",
                f"- Skewness / excess kurtosis: {stats['skewness']:.3f} / {stats['kurtosis_excess']:.3f}",
                f"- Peak-to-average ratio: {stats['peak_to_average_ratio']}",
                f"- Weekday vs weekend mean (kWh): {stats['weekday_vs_weekend']['weekday_mean_kwh']} / {stats['weekday_vs_weekend']['weekend_mean_kwh']}",
                f"- Lag autocorrelations (1, 7, 30 days): {stats['lag_autocorrelations']}",
                "",
            ]
        )
    (output / "statistics_summary.md").write_text("\n".join(lines), encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(generate_statistics(), indent=2))
