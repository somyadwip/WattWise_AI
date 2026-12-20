"""Validate cleaned schemas, time ordering, energy values, and aggregation totals."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


def validate_feeder(
    hourly: pd.DataFrame,
    daily: pd.DataFrame,
    monthly: pd.DataFrame,
    tolerance: float = 1e-6,
) -> dict[str, Any]:
    """Raise ValueError on invalid input; otherwise return concise row counts."""
    errors: list[str] = []
    required = {
        "hourly": {"timestamp", "consumption_kwh"},
        "daily": {"date", "consumption_kwh"},
        "monthly": {"month", "consumption_kwh"},
    }
    tables = {"hourly": hourly, "daily": daily, "monthly": monthly}
    for name, frame in tables.items():
        if frame.empty:
            errors.append(f"{name} table is empty")
        missing = required[name] - set(frame.columns)
        if missing:
            errors.append(f"{name} schema missing columns: {sorted(missing)}")
        if "consumption_kwh" in frame:
            values = pd.to_numeric(frame["consumption_kwh"], errors="coerce")
            if (values.dropna() < 0).any():
                errors.append(f"{name} contains negative kWh values")
            if np.isinf(values.to_numpy(dtype=float)).any():
                errors.append(f"{name} contains infinite kWh values")

    if {"timestamp", "consumption_kwh"}.issubset(hourly.columns):
        timestamps = pd.to_datetime(hourly["timestamp"], errors="coerce")
        if timestamps.isna().any():
            errors.append("hourly contains invalid timestamps")
        if not timestamps.is_monotonic_increasing:
            errors.append("hourly timestamps are not monotonic")
        if timestamps.duplicated().any():
            errors.append("hourly timestamps are not unique")

    if not errors:
        hourly_values = hourly.copy()
        hourly_values["timestamp"] = pd.to_datetime(hourly_values["timestamp"])
        expected_daily = (
            hourly_values.assign(date=hourly_values["timestamp"].dt.normalize())
            .groupby("date")["consumption_kwh"]
            .sum(min_count=1)
        )
        daily_values = daily.copy()
        daily_values["date"] = pd.to_datetime(daily_values["date"]).dt.normalize()
        actual_daily = daily_values.set_index("date")["consumption_kwh"]
        if not _totals_match(expected_daily, actual_daily, tolerance):
            errors.append("hourly and daily totals do not reconcile")

        expected_monthly = (
            daily_values.assign(month=daily_values["date"].dt.to_period("M").dt.to_timestamp())
            .groupby("month")["consumption_kwh"]
            .sum(min_count=1)
        )
        monthly_values = monthly.copy()
        monthly_values["month"] = pd.to_datetime(monthly_values["month"]).dt.to_period(
            "M"
        ).dt.to_timestamp()
        actual_monthly = monthly_values.set_index("month")["consumption_kwh"]
        if not _totals_match(expected_monthly, actual_monthly, tolerance):
            errors.append("daily and monthly totals do not reconcile")

    if errors:
        raise ValueError("Validation failed: " + "; ".join(errors))
    return {
        "hourly_rows": len(hourly),
        "daily_rows": len(daily),
        "monthly_rows": len(monthly),
        "valid": True,
    }


def _totals_match(
    expected: pd.Series, actual: pd.Series, tolerance: float
) -> bool:
    if not expected.index.equals(actual.index):
        return False
    expected_values = pd.to_numeric(expected, errors="coerce").to_numpy(dtype=float)
    actual_values = pd.to_numeric(actual, errors="coerce").to_numpy(dtype=float)
    if not np.array_equal(np.isnan(expected_values), np.isnan(actual_values)):
        return False
    valid = ~np.isnan(expected_values)
    return bool(
        np.allclose(
            expected_values[valid],
            actual_values[valid],
            rtol=tolerance,
            atol=tolerance,
        )
    )


def validate_cleaned_dataset(cleaned_dir: str | Path | None = None) -> dict[str, Any]:
    if cleaned_dir is None:
        cleaned_dir = Path(__file__).resolve().parents[1] / "Dataset" / "cleaned"
    root = Path(cleaned_dir)
    results = {}
    for feeder_id in ("MH01", "BR02"):
        hourly = pd.read_csv(root / f"{feeder_id}_hourly.csv")
        daily = pd.read_csv(root / f"{feeder_id}_daily.csv")
        monthly = pd.read_csv(root / f"{feeder_id}_monthly.csv")
        results[feeder_id] = validate_feeder(hourly, daily, monthly)
    return results


if __name__ == "__main__":
    print(validate_cleaned_dataset())
