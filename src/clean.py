"""Standardize feeder data and export hourly, daily, and monthly tables."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.load import FEEDERS, load_datasets


TIMESTAMP_COLUMNS = (
    "timestamp",
    "datetime",
    "date_time",
    "time_stamp",
    "x_timestamp",
    "date",
)
VALUE_COLUMNS = (
    "consumption_kwh",
    "consumption_(kwh)",
    "kwh",
    "kwh_consumption",
    "t_kwh",
    "energy_kwh",
    "energy_(kwh)",
    "energy_consumption_(kwh)",
    "load_kwh",
    "load_(kwh)",
    "active_energy_(kwh)",
    "consumption",
    "energy",
    "active_energy",
    "units",
    "value",
)


def _normalized_columns(frame: pd.DataFrame) -> dict[str, str]:
    return {
        str(column).strip().lower().replace(" ", "_").replace("-", "_"): str(column)
        for column in frame.columns
    }


def _timestamp_series(frame: pd.DataFrame) -> pd.Series:
    columns = _normalized_columns(frame)
    if "date" in columns and "time" in columns:
        combined = (
            frame[columns["date"]].astype(str).str.strip()
            + " "
            + frame[columns["time"]].astype(str).str.strip()
        )
        parsed = pd.to_datetime(combined, errors="coerce")
        if parsed.notna().any():
            return parsed

    for candidate in TIMESTAMP_COLUMNS:
        if candidate in columns:
            parsed = pd.to_datetime(frame[columns[candidate]], errors="coerce")
            if parsed.notna().any():
                return parsed
    raise ValueError("Could not identify a parseable timestamp column.")


def _consumption_series(frame: pd.DataFrame) -> pd.Series:
    columns = _normalized_columns(frame)
    for candidate in VALUE_COLUMNS:
        if candidate in columns:
            return pd.to_numeric(frame[columns[candidate]], errors="coerce")

    energy_candidates = [
        original
        for normalized, original in columns.items()
        if "kwh" in normalized
        and any(word in normalized for word in ("energy", "consumption", "load"))
    ]
    if len(energy_candidates) == 1:
        return pd.to_numeric(frame[energy_candidates[0]], errors="coerce")

    excluded = set(TIMESTAMP_COLUMNS) | {
        "time",
        "feeder_id",
        "location",
        "feeder_type",
        "source_file",
    }
    candidates = [
        original
        for normalized, original in columns.items()
        if normalized not in excluded
        and not normalized.startswith("_")
        and pd.api.types.is_numeric_dtype(frame[original])
    ]
    if len(candidates) != 1:
        raise ValueError(
            "Could not identify one consumption column; provide a named kWh column."
        )
    return pd.to_numeric(frame[candidates[0]], errors="coerce")


def clean_feeder(
    raw: pd.DataFrame, feeder_id: str
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Clean one feeder and return hourly, daily, monthly data and coverage metadata."""
    feeder_id = feeder_id.upper()
    if feeder_id not in FEEDERS:
        raise ValueError(f"Unsupported feeder ID: {feeder_id}")
    if raw.empty:
        raise ValueError(f"Input data for {feeder_id} is empty.")

    timestamps = _timestamp_series(raw)
    values = _consumption_series(raw)
    samples = pd.DataFrame({"timestamp": timestamps, "consumption_kwh": values})
    samples = samples.dropna(subset=["timestamp"])
    if samples.empty:
        raise ValueError(f"No valid timestamps found for {feeder_id}.")

    # Normalize timezone-aware data to UTC-naive and align interval timestamps to hours.
    if isinstance(samples["timestamp"].dtype, pd.DatetimeTZDtype):
        samples["timestamp"] = samples["timestamp"].dt.tz_convert("UTC").dt.tz_localize(None)
    samples["timestamp"] = samples["timestamp"].dt.floor("s")
    samples["consumption_kwh"] = pd.to_numeric(
        samples["consumption_kwh"], errors="coerce"
    )
    samples = samples.drop_duplicates(["timestamp", "consumption_kwh"])
    samples = (
        samples.groupby("timestamp", as_index=False, sort=True)["consumption_kwh"]
        .mean()
        .sort_values("timestamp")
    )
    intervals = samples["timestamp"].diff().dropna().dt.total_seconds() / 60
    interval_minutes = float(intervals.median()) if not intervals.empty else 60.0
    if interval_minutes <= 0 or interval_minutes > 60:
        interval_minutes = 60.0
    expected_intervals_per_hour = max(1, int(round(60 / interval_minutes)))
    if not np.isclose(60 / expected_intervals_per_hour, interval_minutes, atol=1e-6):
        expected_intervals_per_hour = 1

    samples["hour"] = samples["timestamp"].dt.floor("h")
    hourly = (
        samples.groupby("hour", as_index=False)
        .agg(
            consumption_kwh=("consumption_kwh", lambda values: values.sum(min_count=1)),
            observed_intervals=("consumption_kwh", "count"),
        )
        .rename(columns={"hour": "timestamp"})
    )
    hourly["complete_hour"] = hourly["observed_intervals"].eq(
        expected_intervals_per_hour
    )
    first = hourly["timestamp"].min()
    last = hourly["timestamp"].max()
    expected = pd.date_range(first, last, freq="h", name="timestamp")
    hourly = (
        hourly.set_index("timestamp")
        .reindex(expected)
        .rename_axis("timestamp")
        .reset_index()
    )

    hourly["feeder_id"] = feeder_id
    daily = (
        hourly.assign(date=hourly["timestamp"].dt.normalize())
        .groupby("date", as_index=False)
        .agg(
            consumption_kwh=("consumption_kwh", lambda values: values.sum(min_count=1)),
            observed_hours=("consumption_kwh", "count"),
            complete_hours=("complete_hour", "sum"),
            observed_intervals=("observed_intervals", "sum"),
        )
    )
    daily["complete"] = daily["complete_hours"].eq(24)
    daily.insert(0, "feeder_id", feeder_id)
    monthly = (
        daily.assign(month=daily["date"].dt.to_period("M").dt.to_timestamp())
        .groupby("month", as_index=False)
        .agg(
            consumption_kwh=("consumption_kwh", lambda values: values.sum(min_count=1)),
            observed_days=("consumption_kwh", "count"),
        )
    )
    monthly.insert(0, "feeder_id", feeder_id)

    calendar_days = int(len(daily))
    observed_dates = int(daily["observed_hours"].gt(0).sum())
    complete_observed_days = int(daily["complete"].sum())
    observed_hours = int(hourly["consumption_kwh"].count())
    expected_hours = int(len(hourly))
    observed_intervals = int(hourly["observed_intervals"].sum())
    expected_intervals = expected_hours * expected_intervals_per_hour
    metadata = {
        "feeder_id": feeder_id,
        "location": FEEDERS[feeder_id]["location"],
        "feeder_type": FEEDERS[feeder_id]["feeder_type"],
        "start_timestamp": first.isoformat(),
        "end_timestamp": last.isoformat(),
        "calendar_days": calendar_days,
        "observed_dates": observed_dates,
        "complete_observed_days": complete_observed_days,
        "incomplete_observed_days": observed_dates - complete_observed_days,
        "missing_calendar_days": calendar_days - observed_dates,
        "interval_minutes": interval_minutes,
        "expected_intervals_per_hour": expected_intervals_per_hour,
        "expected_hours": expected_hours,
        "observed_hours": observed_hours,
        "complete_hours": int(hourly["complete_hour"].sum()),
        "incomplete_hours": int(expected_hours - hourly["complete_hour"].sum()),
        "expected_intervals": expected_intervals,
        "observed_intervals": observed_intervals,
        "missing_intervals": max(0, expected_intervals - observed_intervals),
        "coverage_pct": (
            100.0 * observed_intervals / expected_intervals
            if expected_intervals
            else 0.0
        ),
    }
    return hourly, daily, monthly, metadata


def _write_frame(frame: pd.DataFrame, path: Path, date_columns: tuple[str, ...]) -> None:
    output = frame.copy()
    for column in date_columns:
        if column in output:
            output[column] = pd.to_datetime(output[column]).dt.strftime("%Y-%m-%d %H:%M:%S")
    output.to_csv(path, index=False)


def clean_all(
    raw_dir: str | Path | None = None,
    cleaned_dir: str | Path | None = None,
) -> dict[str, dict[str, Any]]:
    """Clean both feeder datasets and persist their aggregate coverage metadata."""
    if raw_dir is None:
        raw_dir = Path(__file__).resolve().parents[1] / "Dataset" / "raw"
    if cleaned_dir is None:
        cleaned_dir = Path(__file__).resolve().parents[1] / "Dataset" / "cleaned"
    output_dir = Path(cleaned_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    metadata: dict[str, dict[str, Any]] = {}
    for feeder_id, raw in load_datasets(raw_dir).items():
        hourly, daily, monthly, coverage = clean_feeder(raw, feeder_id)
        _write_frame(hourly, output_dir / f"{feeder_id}_hourly.csv", ("timestamp",))
        _write_frame(daily, output_dir / f"{feeder_id}_daily.csv", ("date",))
        _write_frame(monthly, output_dir / f"{feeder_id}_monthly.csv", ("month",))
        metadata[feeder_id] = {
            **coverage,
            "source_files": sorted(raw["_source_file"].dropna().unique().tolist()),
        }

    metadata_path = output_dir / "dataset_metadata.json"
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


if __name__ == "__main__":
    print(json.dumps(clean_all(), indent=2))
