import numpy as np
import pandas as pd
import pytest

from src.preprocess import (
    ScratchStandardScaler,
    build_anomaly_features,
    build_next_day_features,
    build_time_series_features,
    chronological_train_test_split,
    chronological_train_validation_test_split,
)


def test_scaler_round_trip_and_zero_variance_guard():
    values = np.array([[1.0, 5.0], [3.0, 5.0], [5.0, 5.0]])
    scaler = ScratchStandardScaler().fit(values)
    transformed = scaler.transform(values)
    assert np.allclose(transformed.mean(axis=0), [0, 0])
    assert np.allclose(scaler.inverse_transform(transformed), values)
    assert scaler.scale_[1] == 1


def test_scaler_requires_fit_and_valid_shapes():
    with pytest.raises(RuntimeError, match="fitted"):
        ScratchStandardScaler().transform(np.ones((2, 1)))
    with pytest.raises(ValueError, match="2D"):
        ScratchStandardScaler().fit(np.ones(3))


def test_chronological_split_preserves_order():
    x = np.arange(20).reshape(10, 2)
    y = np.arange(10)
    x_train, x_test, y_train, y_test = chronological_train_test_split(x, y, 0.3)
    assert x_train[-1, 0] == 12
    assert x_test[0, 0] == 14
    assert y_test.tolist() == [7, 8, 9]


def test_chronological_train_validation_test_split_has_exact_ordered_partitions():
    x = np.arange(200).reshape(100, 2)
    y = np.arange(100)
    x_train, x_validation, x_test, y_train, y_validation, y_test = (
        chronological_train_validation_test_split(x, y)
    )

    assert (len(x_train), len(x_validation), len(x_test)) == (70, 15, 15)
    assert (len(y_train), len(y_validation), len(y_test)) == (70, 15, 15)
    assert np.array_equal(x_train, x[:70])
    assert np.array_equal(x_validation, x[70:85])
    assert np.array_equal(x_test, x[85:])
    assert np.array_equal(y_train, y[:70])
    assert np.array_equal(y_validation, y[70:85])
    assert np.array_equal(y_test, y[85:])


def test_three_way_chronological_split_rejects_empty_partitions():
    x = np.arange(6).reshape(3, 2)
    y = np.arange(3)
    with pytest.raises(ValueError, match="Each chronological partition"):
        chronological_train_validation_test_split(x, y)


def test_daily_features_use_only_prior_observations():
    daily = pd.DataFrame(
        {
            "date": pd.date_range("2020-01-01", periods=40, freq="D"),
            "consumption_kwh": np.arange(40, dtype=float),
        }
    )
    baseline_x, baseline_y = build_time_series_features(daily)
    changed = daily.copy()
    changed.loc[35, "consumption_kwh"] = 10000
    changed_x, changed_y = build_time_series_features(changed)
    assert baseline_x.loc[pd.Timestamp("2020-02-04"), "lag_1"] == 33
    assert changed_x.loc[pd.Timestamp("2020-02-04")].equals(
        baseline_x.loc[pd.Timestamp("2020-02-04")]
    )
    assert changed_y.loc[pd.Timestamp("2020-02-05")] == 10000
    assert "day_of_week_sin" in baseline_x
    assert "day_of_year_cos" in baseline_x
    assert len(baseline_x) == 26
    assert baseline_x.columns.tolist() == [
        "lag_1",
        "lag_2",
        "lag_3",
        "lag_7",
        "lag_14",
        "rolling_mean_7",
        "rolling_std_7",
        "rolling_mean_14",
        "days_since_prev_obs",
        "day_of_week_sin",
        "day_of_week_cos",
        "day_of_year_sin",
        "day_of_year_cos",
    ]


def test_features_use_compact_complete_observation_sequence_and_calendar_gaps():
    dates = pd.date_range("2020-01-01", periods=40, freq="D")
    daily = pd.DataFrame(
        {
            "date": dates,
            "consumption_kwh": np.arange(40, dtype=float),
            "complete": True,
        }
    )
    daily.loc[30, "complete"] = False
    features, target = build_time_series_features(daily)
    date_after_gap = dates[31]
    assert len(features) == 25
    assert features.loc[date_after_gap, "lag_1"] == 29
    assert features.loc[date_after_gap, "days_since_prev_obs"] == 2
    assert date_after_gap in target.index


def test_next_day_features_use_latest_observed_history():
    daily = pd.DataFrame(
        {
            "date": pd.date_range("2020-01-01", periods=35, freq="D"),
            "consumption_kwh": np.arange(35, dtype=float),
        }
    )
    features, forecast_date = build_next_day_features(daily)
    assert forecast_date == pd.Timestamp("2020-02-05")
    assert features.iloc[0]["lag_1"] == 34
    assert features.iloc[0]["lag_14"] == 21
    assert features.iloc[0]["rolling_mean_7"] == 31


def test_anomaly_features_only_encode_observed_consumption_behavior():
    dates = pd.date_range("2020-01-01", periods=24, freq="D")
    values = np.arange(1, 25, dtype=float)
    daily = pd.DataFrame(
        {"date": dates, "consumption_kwh": values, "complete": True}
    )
    timestamps = pd.date_range("2020-01-01", periods=24 * len(dates), freq="h")
    hourly = pd.DataFrame(
        {
            "timestamp": timestamps,
            "consumption_kwh": np.repeat(values / 24, 24),
        }
    )
    selected_dates = dates[14:]
    features = build_anomaly_features(daily, hourly, dates=selected_dates)
    assert features.columns.tolist() == [
        "consumption_kwh",
        "day_over_day_change_kwh",
        "deviation_from_7day_mean_kwh",
        "hourly_peak_to_mean_ratio",
    ]
    assert features.loc[dates[14], "consumption_kwh"] == 15
    assert features.loc[dates[14], "day_over_day_change_kwh"] == 1
    assert features.loc[dates[14], "deviation_from_7day_mean_kwh"] == 4
    assert features.loc[dates[14], "hourly_peak_to_mean_ratio"] == 1
