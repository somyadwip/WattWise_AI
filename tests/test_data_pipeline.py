import json

import numpy as np
import pandas as pd
import pytest

from src.clean import clean_all, clean_feeder
from src.load import FEEDERS, SOURCE_FILES, load_datasets, load_feeder
from src.validate import validate_feeder


def _write_yearly_feeder_files(raw_dir, feeder_id, meter="MH01"):
    for filename in SOURCE_FILES[feeder_id]:
        pd.DataFrame(
            {
                "x_Timestamp": ["2020-01-01 00:00:00", "2020-01-01 00:03:00"],
                "t_kWh": [0.2, 0.3],
                "z_Avg Voltage (Volt)": [240, 241],
                "z_Avg Current (Amp)": [1, 1],
                "y_Freq (Hz)": [50, 50],
                "meter": [meter, "OTHER"],
            }
        ).to_csv(raw_dir / filename, index=False)


def _raw_hours() -> pd.DataFrame:
    timestamps = pd.date_range("2020-01-01", periods=48, freq="h")
    frame = pd.DataFrame(
        {"timestamp": timestamps, "consumption_kwh": np.ones(len(timestamps))}
    )
    return pd.concat([frame.drop(index=5), frame.iloc[[0]]], ignore_index=True)


def test_load_feeder_finds_named_source_csvs(tmp_path):
    _write_yearly_feeder_files(tmp_path, "MH01")
    pd.DataFrame(
        {
            "x_Timestamp": ["2020-01-01 00:00:00"],
            "t_kWh": [999.0],
            "meter": ["MH01"],
        }
    ).to_csv(tmp_path / "SM Cleaned Data MH Aggregated.csv", index=False)
    loaded = load_feeder("mh01", tmp_path)
    assert len(loaded) == 3
    assert loaded["meter"].eq("MH01").all()
    assert set(loaded["_source_file"]) == set(SOURCE_FILES["MH01"])
    assert loaded["_location"].iloc[0] == "Mathura"
    assert loaded["_feeder_type"].iloc[0] == "Peri-Urban"
    assert "BR02" in FEEDERS
    assert callable(load_datasets)


def test_load_feeder_reports_missing_sources(tmp_path):
    with pytest.raises(FileNotFoundError, match="MH01"):
        load_feeder("MH01", tmp_path)


def test_load_feeder_extracts_only_bareilly_meter(tmp_path):
    _write_yearly_feeder_files(tmp_path, "BR02", meter="BR02")
    loaded = load_feeder("BR02", tmp_path)
    assert loaded["meter"].eq("BR02").all()
    assert loaded["_feeder_type"].iloc[0] == "Urban Municipal"


def test_clean_feeder_combines_separate_date_and_time_columns():
    raw = pd.DataFrame(
        {
            "Date": ["2020-01-01", "2020-01-01"],
            "Time": ["00:00", "01:00"],
            "Energy Consumption (kWh)": [1.25, 2.5],
        }
    )
    hourly, _, _, _ = clean_feeder(raw, "BR02")
    assert hourly["timestamp"].tolist() == list(
        pd.date_range("2020-01-01", periods=2, freq="h")
    )
    assert hourly["consumption_kwh"].tolist() == [1.25, 2.5]


def test_clean_feeder_fills_intervals_and_computes_coverage():
    hourly, daily, monthly, metadata = clean_feeder(_raw_hours(), "MH01")
    assert len(hourly) == 48
    assert hourly["consumption_kwh"].isna().sum() == 1
    assert metadata["calendar_days"] == 2
    assert metadata["observed_dates"] == 2
    assert metadata["complete_observed_days"] == 1
    assert metadata["incomplete_observed_days"] == 1
    assert metadata["missing_calendar_days"] == 0
    assert metadata["missing_intervals"] == 1
    assert daily["consumption_kwh"].tolist() == [23.0, 24.0]
    assert monthly["consumption_kwh"].tolist() == [47.0]


def test_clean_feeder_sums_three_minute_kwh_to_hourly_energy():
    raw = pd.DataFrame(
        {
            "x_Timestamp": pd.date_range(
                "2020-01-01 00:00:00", periods=40, freq="3min"
            ),
            "t_kWh": np.full(40, 0.01),
        }
    )
    hourly, daily, _, metadata = clean_feeder(raw, "MH01")
    assert hourly["consumption_kwh"].tolist() == pytest.approx([0.2, 0.2])
    assert daily.loc[0, "consumption_kwh"] == pytest.approx(0.4)
    assert metadata["interval_minutes"] == 3
    assert metadata["expected_intervals_per_hour"] == 20
    assert metadata["complete_observed_days"] == 0
    assert metadata["incomplete_observed_days"] == 1
    assert metadata["missing_calendar_days"] == 0


def test_clean_all_exports_three_resolutions_and_metadata(tmp_path):
    raw_dir = tmp_path / "raw"
    cleaned_dir = tmp_path / "cleaned"
    raw_dir.mkdir()
    _write_yearly_feeder_files(raw_dir, "MH01")
    _write_yearly_feeder_files(raw_dir, "BR02", meter="BR02")
    metadata = clean_all(raw_dir, cleaned_dir)
    assert set(metadata) == {"MH01", "BR02"}
    assert metadata["MH01"]["complete_observed_days"] == 0
    assert metadata["MH01"]["incomplete_observed_days"] == 1
    assert metadata["MH01"]["missing_calendar_days"] == 0
    for feeder in ("MH01", "BR02"):
        assert (cleaned_dir / f"{feeder}_hourly.csv").is_file()
        assert (cleaned_dir / f"{feeder}_daily.csv").is_file()
        assert (cleaned_dir / f"{feeder}_monthly.csv").is_file()
    assert json.loads((cleaned_dir / "dataset_metadata.json").read_text())


def test_validate_accepts_reconciled_tables_and_rejects_bad_totals():
    hourly, daily, monthly, _ = clean_feeder(_raw_hours(), "BR02")
    assert validate_feeder(hourly, daily, monthly)["valid"]
    wrong_daily = daily.copy()
    wrong_daily.loc[0, "consumption_kwh"] += 1
    with pytest.raises(ValueError, match="do not reconcile"):
        validate_feeder(hourly, wrong_daily, monthly)


def test_validate_rejects_negative_values_and_unordered_time():
    hourly, daily, monthly, _ = clean_feeder(_raw_hours(), "MH01")
    hourly.loc[0, "consumption_kwh"] = -1
    with pytest.raises(ValueError, match="negative"):
        validate_feeder(hourly, daily, monthly)

    hourly, daily, monthly, _ = clean_feeder(_raw_hours(), "MH01")
    hourly = hourly.iloc[::-1].reset_index(drop=True)
    with pytest.raises(ValueError, match="monotonic"):
        validate_feeder(hourly, daily, monthly)
