"""Leakage-free daily time-series features and NumPy preprocessing helpers."""

from __future__ import annotations

import numpy as np
import pandas as pd


LAG_OBSERVATIONS = (1, 2, 3, 7, 14)
ROLLING_OBSERVATIONS = (7, 14)


class ScratchStandardScaler:
    """A small standard scaler with safe handling of constant columns."""

    def __init__(self) -> None:
        self.mean_: np.ndarray | None = None
        self.scale_: np.ndarray | None = None

    def fit(self, values: np.ndarray) -> "ScratchStandardScaler":
        array = np.asarray(values, dtype=float)
        if array.ndim != 2 or array.shape[0] == 0:
            raise ValueError("Scaler input must be a non-empty 2D array.")
        if not np.isfinite(array).all():
            raise ValueError("Scaler input must contain only finite values.")
        self.mean_ = array.mean(axis=0)
        standard_deviation = array.std(axis=0)
        self.scale_ = np.where(standard_deviation == 0, 1.0, standard_deviation)
        return self

    def _check_fitted(self) -> tuple[np.ndarray, np.ndarray]:
        if self.mean_ is None or self.scale_ is None:
            raise RuntimeError("Scaler must be fitted before use.")
        return self.mean_, self.scale_

    def transform(self, values: np.ndarray) -> np.ndarray:
        mean, scale = self._check_fitted()
        array = np.asarray(values, dtype=float)
        if array.ndim != 2 or array.shape[1] != mean.shape[0]:
            raise ValueError("Input feature count does not match the fitted scaler.")
        return (array - mean) / scale

    def inverse_transform(self, values: np.ndarray) -> np.ndarray:
        mean, scale = self._check_fitted()
        array = np.asarray(values, dtype=float)
        if array.ndim != 2 or array.shape[1] != mean.shape[0]:
            raise ValueError("Input feature count does not match the fitted scaler.")
        return array * scale + mean


def chronological_train_test_split(
    features: np.ndarray,
    target: np.ndarray,
    test_size: float = 0.2,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Split arrays in order, keeping the final fraction for testing."""
    x = np.asarray(features)
    y = np.asarray(target)
    if x.ndim != 2 or y.ndim not in (1, 2):
        raise ValueError("Expected 2D features and a 1D or 2D target.")
    if len(x) != len(y) or len(x) < 2:
        raise ValueError("Features and target must have equal lengths of at least two.")
    if not 0 < test_size < 1:
        raise ValueError("test_size must be between zero and one.")
    split_at = int(len(x) * (1 - test_size))
    split_at = min(max(split_at, 1), len(x) - 1)
    return x[:split_at], x[split_at:], y[:split_at], y[split_at:]


def chronological_train_validation_test_split(
    features: np.ndarray,
    target: np.ndarray,
    train_size: float = 0.7,
    validation_size: float = 0.15,
) -> tuple[
    np.ndarray,
    np.ndarray,
    np.ndarray,
    np.ndarray,
    np.ndarray,
    np.ndarray,
]:
    """Split arrays chronologically into training, validation, and test partitions."""
    x = np.asarray(features)
    y = np.asarray(target)
    if x.ndim != 2 or y.ndim not in (1, 2):
        raise ValueError("Expected 2D features and a 1D or 2D target.")
    if len(x) != len(y) or len(x) < 3:
        raise ValueError("Features and target must have equal lengths of at least three.")
    if (
        not 0 < train_size < 1
        or not 0 < validation_size < 1
        or train_size + validation_size >= 1
    ):
        raise ValueError(
            "Training and validation sizes must be positive and sum to less than one."
        )

    train_end = int(len(x) * train_size)
    validation_end = int(len(x) * (train_size + validation_size))
    if train_end < 1 or validation_end <= train_end or validation_end >= len(x):
        raise ValueError("Each chronological partition must contain at least one row.")

    return (
        x[:train_end],
        x[train_end:validation_end],
        x[validation_end:],
        y[:train_end],
        y[train_end:validation_end],
        y[validation_end:],
    )


def build_time_series_features(
    daily: pd.DataFrame,
    target_col: str = "consumption_kwh",
) -> tuple[pd.DataFrame, pd.Series]:
    """Create compact observed-day predictors using only prior consumption values."""
    if target_col not in daily.columns or "date" not in daily.columns:
        raise ValueError("Daily data requires date and target columns.")
    series = _observed_daily_series(daily, target_col)
    features = _observed_calendar_features(series)
    target = series.rename(target_col)
    valid = features.notna().all(axis=1) & target.notna()
    return features.loc[valid], target.loc[valid]


def build_next_day_features(
    daily: pd.DataFrame,
    target_col: str = "consumption_kwh",
) -> tuple[pd.DataFrame, pd.Timestamp]:
    """Build one forecast row after the latest complete observed day."""
    if target_col not in daily.columns or "date" not in daily.columns:
        raise ValueError("Daily data requires date and target columns.")
    series = _observed_daily_series(daily, target_col)
    if series.empty:
        raise ValueError("No observed daily values are available for forecasting.")
    forecast_date = pd.Timestamp(series.index[-1]).normalize() + pd.Timedelta(days=1)
    extended = pd.concat(
        [series, pd.Series([np.nan], index=pd.DatetimeIndex([forecast_date]))]
    )
    features = _observed_calendar_features(extended).loc[[forecast_date]]
    if features.isna().any(axis=None):
        raise ValueError("Insufficient observed history to build next-day features.")
    return features, forecast_date


def build_anomaly_features(
    daily: pd.DataFrame,
    hourly: pd.DataFrame,
    dates: pd.Index | None = None,
    target_col: str = "consumption_kwh",
) -> pd.DataFrame:
    """Build behavior-only anomaly features aligned to complete observed dates."""
    if not {"date", target_col}.issubset(daily.columns) or not {
        "timestamp",
        target_col,
    }.issubset(hourly.columns):
        raise ValueError("Daily and hourly tables are missing required columns.")

    series = _observed_daily_series(daily, target_col)
    prior = series.shift(1)
    prior_week_mean = prior.rolling(7, min_periods=7).mean()
    hourly_values = hourly[["timestamp", target_col]].copy()
    hourly_values["timestamp"] = pd.to_datetime(
        hourly_values["timestamp"], errors="coerce"
    )
    hourly_values[target_col] = pd.to_numeric(
        hourly_values[target_col], errors="coerce"
    )
    hourly_values = hourly_values.dropna(subset=["timestamp", target_col])
    hourly_values["date"] = hourly_values["timestamp"].dt.normalize()
    profile = hourly_values.groupby("date")[target_col].agg(["mean", "max"])
    ratio = profile["max"].div(profile["mean"].where(profile["mean"].ne(0))).fillna(0)

    features = pd.DataFrame(
        {
            "consumption_kwh": series,
            "day_over_day_change_kwh": series - prior,
            "deviation_from_7day_mean_kwh": series - prior_week_mean,
            "hourly_peak_to_mean_ratio": ratio.reindex(series.index),
        },
        index=series.index,
    )
    valid = np.isfinite(features.to_numpy(dtype=float)).all(axis=1)
    features = features.loc[valid]
    if dates is not None:
        missing = pd.Index(dates).difference(features.index)
        if not missing.empty:
            raise ValueError(
                f"Anomaly features are unavailable for {len(missing)} requested dates."
            )
        features = features.loc[pd.Index(dates)]
    return features


def _observed_daily_series(
    daily: pd.DataFrame, target_col: str
) -> pd.Series:
    frame = daily[["date", target_col]].copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame[target_col] = pd.to_numeric(frame[target_col], errors="coerce")
    valid = frame["date"].notna() & np.isfinite(frame[target_col]) & frame[
        target_col
    ].ge(0)
    if "complete" in daily.columns:
        complete = daily.loc[frame.index, "complete"]
        if complete.dtype == object:
            complete = complete.astype(str).str.strip().str.lower().eq("true")
        else:
            complete = complete.fillna(False).astype(bool)
        valid &= complete
    frame = frame.loc[valid].sort_values("date")
    frame = frame.drop_duplicates("date", keep="last")
    return frame.set_index("date")[target_col].astype(float).sort_index()


def _observed_calendar_features(series: pd.Series) -> pd.DataFrame:
    features = pd.DataFrame(index=series.index)
    for lag in LAG_OBSERVATIONS:
        features[f"lag_{lag}"] = series.shift(lag)
    prior = series.shift(1)
    features["rolling_mean_7"] = prior.rolling(7, min_periods=7).mean()
    features["rolling_std_7"] = prior.rolling(7, min_periods=7).std(ddof=0)
    features["rolling_mean_14"] = prior.rolling(14, min_periods=14).mean()
    features["days_since_prev_obs"] = (
        series.index.to_series().diff().dt.total_seconds() / (24 * 60 * 60)
    ).to_numpy()

    weekday = series.index.dayofweek.to_numpy()
    day_of_year = series.index.dayofyear.to_numpy() - 1
    days_in_year = np.where(series.index.is_leap_year, 366, 365)
    features["day_of_week_sin"] = np.sin(2 * np.pi * weekday / 7)
    features["day_of_week_cos"] = np.cos(2 * np.pi * weekday / 7)
    features["day_of_year_sin"] = np.sin(2 * np.pi * day_of_year / days_in_year)
    features["day_of_year_cos"] = np.cos(2 * np.pi * day_of_year / days_in_year)
    return features
