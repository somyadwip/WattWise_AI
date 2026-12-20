"""Source-isolated WattWise REST endpoints."""

from __future__ import annotations

import json
import io
import re
from datetime import date
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from api.database import (
    Appliance,
    Bill,
    Upload,
    UserDailyObservation,
    UserHourlyObservation,
    UserProfile,
    get_db,
)
from api.workspaces import WorkspacePrincipal, get_workspace
from model.isolation_forest import ScratchIsolationForest
from model.metrics import mae, mape, r2_score, rmse
from model.predict import predict_feeder
from model.random_forest import ScratchRandomForestRegressor
from model.ridge import ScratchRidgeRegression
from src.preprocess import (
    ScratchStandardScaler,
    build_anomaly_features,
    build_next_day_features,
    build_time_series_features,
)


ROOT = Path(__file__).resolve().parents[1]
CLEANED_DIR = ROOT / "Dataset" / "cleaned"
ARTIFACTS_DIR = ROOT / "model" / "artifacts"
REPORTS_DIR = ROOT / "reports"
PROVENANCE_NAME = "CEEW Historical Study (2019–2021)"
MINIMUM_USER_DAYS = 15
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

router = APIRouter(prefix="/api", tags=["WattWise"])
MeterSource = Literal["MH01", "BR02", "user"]

SAMPLE_TARIFF: dict[str, Any] = {
    "name": "UPPCL Domestic LMV-1 (sample estimate)",
    "is_sample_tariff": True,
    "billing_unit": "INR/kWh",
    "fixed_monthly_charge_inr": 0.0,
    "tiers": [
        {"up_to_kwh": 100.0, "rate_inr_per_kwh": 3.35},
        {"up_to_kwh": 150.0, "rate_inr_per_kwh": 3.85},
        {"up_to_kwh": 300.0, "rate_inr_per_kwh": 5.0},
        {"up_to_kwh": None, "rate_inr_per_kwh": 6.0},
    ],
}

METER_INFO = {
    "MH01": {
        "location": "Mathura",
        "feeder_type": "Peri-Urban",
    },
    "BR02": {
        "location": "Bareilly",
        "feeder_type": "Urban Municipal",
    },
}

TIMESTAMP_CANDIDATES = ("timestamp", "datetime", "date_time", "x_timestamp", "date")
CONSUMPTION_CANDIDATES = (
    "consumption_kwh",
    "kwh",
    "t_kwh",
    "energy_kwh",
    "energy_consumption_kwh",
    "consumption",
)


class TariffTier(BaseModel):
    up_to_kwh: float | None = Field(default=None, gt=0)
    rate_inr_per_kwh: float = Field(ge=0)


class TariffUpdate(BaseModel):
    name: str = Field(default="User custom tariff", min_length=1, max_length=120)
    fixed_monthly_charge_inr: float = Field(default=0, ge=0)
    tiers: list[TariffTier] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def final_tier_is_open_ended(self) -> "TariffUpdate":
        if self.tiers[-1].up_to_kwh is not None:
            raise ValueError("The final tariff tier must have up_to_kwh=null.")
        if any(tier.up_to_kwh is None for tier in self.tiers[:-1]):
            raise ValueError("Only the final tariff tier can be open-ended.")
        limits = [
            tier.up_to_kwh for tier in self.tiers if tier.up_to_kwh is not None
        ]
        if limits != sorted(set(limits)):
            raise ValueError("Tariff tier limits must be strictly increasing.")
        return self


class BillCreate(BaseModel):
    period_start: date
    period_end: date
    consumption_kwh: float = Field(ge=0)
    amount_inr: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_period(self) -> "BillCreate":
        if self.period_end < self.period_start:
            raise ValueError("period_end must not precede period_start.")
        return self


class ApplianceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    rated_watts: float = Field(gt=0, le=100_000)
    hours_per_day: float = Field(ge=0, le=24)
    quantity: int = Field(default=1, ge=1, le=500)


class SavingsRequest(BaseModel):
    reduction_percent: float = Field(default=10, gt=0, le=100)


def _read_ceew_metadata() -> dict[str, dict[str, Any]]:
    path = CLEANED_DIR / "dataset_metadata.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Verified CEEW coverage metadata is not available.",
        ) from error


def _source_payload(meter_id: str) -> dict[str, Any]:
    if meter_id == "user":
        return {
            "meter_id": "user",
            "source": "Anonymous workspace's own data",
            "source_type": "user_provided",
            "is_live_telemetry": False,
            "location": None,
            "feeder_type": None,
            "coverage": None,
        }
    if meter_id not in METER_INFO:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="meter_id must be MH01, BR02, or user.",
        )
    metadata = _read_ceew_metadata()
    if meter_id not in metadata:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Coverage metadata for {meter_id} is unavailable.",
        )
    return {
        "meter_id": meter_id,
        "source": PROVENANCE_NAME,
        "source_type": "historical_study",
        "is_live_telemetry": False,
        "location": METER_INFO[meter_id]["location"],
        "feeder_type": METER_INFO[meter_id]["feeder_type"],
        "coverage": metadata[meter_id],
    }


def _meter_context(
    meter_id: MeterSource,
    user: WorkspacePrincipal,
    db: Session,
) -> tuple[dict[str, Any], pd.DataFrame, pd.DataFrame | None]:
    source = _source_payload(meter_id)
    if meter_id == "user":
        observations = db.scalars(
            select(UserDailyObservation).where(
                UserDailyObservation.user_id == user.id
            )
        ).all()
        if not observations:
            return source, pd.DataFrame(columns=["date", "consumption_kwh", "complete"]), None
        grouped: dict[date, list[float]] = {}
        for observation in observations:
            grouped.setdefault(observation.date, []).append(
                float(observation.consumption_kwh)
            )
        daily = pd.DataFrame(
            [
                {
                    "date": pd.Timestamp(observed_date),
                    "consumption_kwh": float(np.mean(values)),
                    "complete": True,
                }
                for observed_date, values in sorted(grouped.items())
            ]
        )
        hours = db.scalars(
            select(UserHourlyObservation).where(
                UserHourlyObservation.user_id == user.id
            )
        ).all()
        hourly = (
            pd.DataFrame(
                [
                    {
                        "timestamp": observation.timestamp,
                        "consumption_kwh": observation.consumption_kwh,
                    }
                    for observation in hours
                ]
            )
            if hours
            else None
        )
        return source, daily, hourly

    daily_path = CLEANED_DIR / f"{meter_id}_daily.csv"
    daily = pd.read_csv(daily_path, parse_dates=["date"])
    hourly = pd.read_csv(
        CLEANED_DIR / f"{meter_id}_hourly.csv", parse_dates=["timestamp"]
    )
    return source, daily, hourly


def _user_observation_eligibility(
    source: dict[str, Any],
    db: Session,
    user: WorkspacePrincipal,
) -> dict[str, Any] | None:
    if source["meter_id"] != "user":
        return None
    valid_days = int(
        db.scalar(
            select(func.count(func.distinct(UserDailyObservation.date))).where(
                UserDailyObservation.user_id == user.id,
                UserDailyObservation.consumption_kwh >= 0,
            )
        )
        or 0
    )
    bills_count = int(
        db.scalar(select(func.count(Bill.id)).where(Bill.user_id == user.id)) or 0
    )
    if valid_days >= MINIMUM_USER_DAYS:
        return None
    no_observations = valid_days == 0
    return {
        **_empty_contract(
            source,
            reason=(
                (
                    "No daily consumption data has been scanned; monthly bills "
                    "are tracked separately."
                    if bills_count
                    else "No daily consumption data has been scanned for this workspace."
                )
                if no_observations
                else (
                    f"{MINIMUM_USER_DAYS} valid chronological observed days are "
                    f"required; {valid_days} were found."
                )
            ),
            status_value="empty" if no_observations else "insufficient_data",
            data_scanned=not no_observations,
            monthly_bills_count=bills_count,
        ),
        "valid_observed_days": valid_days,
        "forecasting_eligibility": {
            "eligible": False,
            "minimum_valid_observed_days": MINIMUM_USER_DAYS,
            "monthly_bills_count": bills_count,
            "monthly_bills_are_separate_from_daily_ml_history": True,
        },
    }


def _empty_contract(
    source: dict[str, Any],
    reason: str,
    status_value: str = "empty",
    data_scanned: bool = False,
    monthly_bills_count: int = 0,
) -> dict[str, Any]:
    return {
        "status": status_value,
        "has_data": False,
        "data_scanned": data_scanned,
        "reason": reason,
        "forecasts": [],
        "anomalies": [],
        "total_predicted_consumption_kwh": None,
        "monthly_bills_count": monthly_bills_count,
        **source,
    }


def _valid_observed_daily(daily: pd.DataFrame) -> pd.DataFrame:
    if daily.empty:
        return daily
    result = daily.copy()
    result["date"] = pd.to_datetime(result["date"], errors="coerce")
    result["consumption_kwh"] = pd.to_numeric(
        result["consumption_kwh"], errors="coerce"
    )
    valid = result["date"].notna() & np.isfinite(result["consumption_kwh"])
    if "complete" in result:
        complete = result["complete"]
        if complete.dtype == object:
            complete = complete.astype(str).str.strip().str.lower().eq("true")
        else:
            complete = complete.fillna(False).astype(bool)
        valid &= complete
    return result.loc[valid].sort_values("date").drop_duplicates("date", keep="last")


def _tariff_for_user(db: Session, user_id: int) -> dict[str, Any]:
    profile = db.scalar(
        select(UserProfile).where(UserProfile.user_id == user_id)
    )
    if profile is not None and profile.custom_tariff_json:
        tariff = json.loads(profile.custom_tariff_json)
        tariff["is_sample_tariff"] = False
        return tariff
    return json.loads(json.dumps(SAMPLE_TARIFF))


def _bill_estimate(consumption: float, tariff: dict[str, Any]) -> float:
    remaining = max(0.0, consumption)
    lower_bound = 0.0
    cost = float(tariff.get("fixed_monthly_charge_inr", 0.0))
    for tier in tariff["tiers"]:
        upper_bound = tier.get("up_to_kwh")
        tier_size = remaining if upper_bound is None else max(
            0.0, min(remaining, float(upper_bound) - lower_bound)
        )
        cost += tier_size * float(tier["rate_inr_per_kwh"])
        remaining -= tier_size
        if upper_bound is None or remaining <= 0:
            break
        lower_bound = float(upper_bound)
    return round(cost, 2)


def _iso_date(value: Any) -> str:
    return pd.Timestamp(value).date().isoformat()


def _empty_or_insufficient(
    meter_id: MeterSource,
    user: WorkspacePrincipal,
    db: Session,
    source: dict[str, Any],
) -> dict[str, Any] | None:
    if meter_id != "user":
        return None
    return _user_observation_eligibility(source, db, user)


@router.get("/profile")
def get_profile(
    user: WorkspacePrincipal = Depends(get_workspace),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    tariff = _tariff_for_user(db, user.id)
    return {
        "user": {
            "id": user.id,
            "email": None,
            "workspace_id": user.workspace_id,
        },
        "tariff": tariff,
        "is_sample_tariff": tariff["is_sample_tariff"],
    }


@router.put("/profile")
def update_profile(
    update: TariffUpdate,
    user: WorkspacePrincipal = Depends(get_workspace),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile = db.scalar(
        select(UserProfile).where(UserProfile.user_id == user.id)
    )
    if profile is None:
        profile = UserProfile(user_id=user.id)
        db.add(profile)
    profile.custom_tariff_json = update.model_dump_json()
    db.commit()
    tariff = _tariff_for_user(db, user.id)
    return {"tariff": tariff, "is_sample_tariff": False}


@router.get("/dashboard/summary")
def dashboard_summary(
    meter_id: MeterSource = Query(default="MH01"),
    current_user: WorkspacePrincipal = Depends(get_workspace),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    source, raw_daily, _ = _meter_context(meter_id, current_user, db)
    if meter_id == "user":
        empty = _empty_or_insufficient(meter_id, current_user, db, source)
        if empty is not None:
            return empty
    daily = _valid_observed_daily(raw_daily)
    if daily.empty:
        return _empty_contract(source, "No valid consumption observations are available.")
    tariff = (
        _tariff_for_user(db, current_user.id)
        if meter_id == "user" and current_user is not None
        else SAMPLE_TARIFF
    )
    total = float(daily["consumption_kwh"].sum())
    recent = daily.tail(30)
    bills: list[dict[str, Any]] = []
    if meter_id == "user" and current_user is not None:
        rows = db.scalars(
            select(Bill).where(Bill.user_id == current_user.id).order_by(Bill.period_end)
        ).all()
        bills = [_bill_payload(row) for row in rows]
    return {
        "status": "ok",
        "has_data": True,
        **source,
        "kpis": {
            "observed_days": int(len(daily)),
            "total_observed_consumption_kwh": round(total, 4),
            "average_observed_daily_consumption_kwh": round(
                float(daily["consumption_kwh"].mean()), 4
            ),
            "last_observed_date": _iso_date(daily["date"].iloc[-1]),
            "estimated_tariff_inr": _bill_estimate(total, tariff),
            "is_sample_tariff": tariff["is_sample_tariff"],
        },
        "recent_consumption": [
            {
                "date": _iso_date(row["date"]),
                "consumption_kwh": float(row["consumption_kwh"]),
            }
            for row in recent.to_dict(orient="records")
        ],
        "monthly_bills": bills,
    }


@router.get("/analytics/overview")
def analytics_overview(
    meter_id: MeterSource = Query(default="MH01"),
    current_user: WorkspacePrincipal = Depends(get_workspace),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    source, raw_daily, hourly = _meter_context(meter_id, current_user, db)
    if meter_id == "user":
        empty = _empty_or_insufficient(meter_id, current_user, db, source)
        if empty is not None:
            return {
                **empty,
                "hourly_aggregations": [],
                "daily_aggregations": [],
                "monthly_aggregations": [],
                "monthly_bills": _user_bills(db, current_user.id),
            }
    daily = _valid_observed_daily(raw_daily)
    if daily.empty:
        return {
            **_empty_contract(source, "No valid consumption observations are available."),
            "hourly_aggregations": [],
            "daily_aggregations": [],
            "monthly_aggregations": [],
        }
    assert hourly is not None
    hour_table = hourly.copy()
    hour_table["timestamp"] = pd.to_datetime(hour_table["timestamp"])
    hour_table["consumption_kwh"] = pd.to_numeric(
        hour_table["consumption_kwh"], errors="coerce"
    )
    hour_table = hour_table.dropna(subset=["consumption_kwh"])
    daily_table = raw_daily.copy()
    daily_table["date"] = pd.to_datetime(daily_table["date"])
    monthly_path = CLEANED_DIR / f"{meter_id}_monthly.csv"
    if meter_id == "user":
        monthly = (
            daily_table.assign(month=daily_table["date"].dt.to_period("M").dt.to_timestamp())
            .groupby("month")["consumption_kwh"]
            .sum()
            .rename("consumption_kwh")
            .reset_index()
        )
    else:
        monthly = pd.read_csv(monthly_path, parse_dates=["month"])
    hourly_aggregations = [
        {
            "timestamp": pd.Timestamp(row["timestamp"]).isoformat(),
            "consumption_kwh": float(row["consumption_kwh"]),
        }
        for row in hour_table.to_dict(orient="records")
    ]
    daily_aggregations = [
        {
            "date": _iso_date(row["date"]),
            "consumption_kwh": (
                None
                if pd.isna(row["consumption_kwh"])
                else float(row["consumption_kwh"])
            ),
        }
        for row in daily_table.to_dict(orient="records")
    ]
    monthly_aggregations = [
        {
            "month": _iso_date(row["month"]),
            "consumption_kwh": float(row["consumption_kwh"]),
        }
        for row in monthly.to_dict(orient="records")
    ]
    total = float(daily["consumption_kwh"].sum())
    response: dict[str, Any] = {
        "status": "ok",
        "has_data": True,
        **source,
        "total_consumption_kwh": total,
        "hourly_total_consumption_kwh": float(hour_table["consumption_kwh"].sum()),
        "daily_total_consumption_kwh": float(
            daily_table["consumption_kwh"].sum(min_count=1)
        ),
        "monthly_total_consumption_kwh": float(monthly["consumption_kwh"].sum()),
        "hourly_aggregations": hourly_aggregations,
        "daily_aggregations": daily_aggregations,
        "monthly_aggregations": monthly_aggregations,
    }
    if meter_id == "user" and current_user is not None:
        response["monthly_bills"] = _user_bills(db, current_user.id)
    return response


@router.get("/analytics/statistics")
def analytics_statistics(
    meter_id: MeterSource = Query(default="MH01"),
    current_user: WorkspacePrincipal = Depends(get_workspace),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    source, daily, _ = _meter_context(meter_id, current_user, db)
    if meter_id == "user":
        empty = _empty_or_insufficient(meter_id, current_user, db, source)
        if empty is not None:
            return {**empty, "statistics": None}
    if meter_id != "user":
        path = REPORTS_DIR / "statistics_summary.json"
        try:
            summary = json.loads(path.read_text(encoding="utf-8"))[meter_id]
        except (FileNotFoundError, KeyError) as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Stage 4 statistics for {meter_id} are unavailable.",
            ) from error
    else:
        clean_daily = _valid_observed_daily(daily)
        values = clean_daily["consumption_kwh"].to_numpy(dtype=float)
        if values.size == 0:
            return {
                **_empty_contract(source, "No valid daily consumption is available."),
                "statistics": None,
            }
        mean = float(values.mean())
        dates = pd.to_datetime(clean_daily["date"])
        weekday = dates.dt.dayofweek < 5
        summary = {
            "count": int(values.size),
            "mean": mean,
            "median": float(np.median(values)),
            "std": float(np.std(values, ddof=1)) if values.size > 1 else 0.0,
            "iqr": float(np.percentile(values, 75) - np.percentile(values, 25)),
            "peak_to_average_ratio": float(values.max() / mean) if mean else None,
            "weekday_vs_weekend": {
                "weekday_mean_kwh": float(values[weekday.to_numpy()].mean())
                if weekday.any()
                else None,
                "weekend_mean_kwh": float(values[~weekday.to_numpy()].mean())
                if (~weekday).any()
                else None,
            },
            "lag_autocorrelations": {
                str(lag): (
                    float(pd.Series(values).autocorr(lag=lag))
                    if len(values) > lag
                    and np.isfinite(pd.Series(values).autocorr(lag=lag))
                    else None
                )
                for lag in (1, 7, 30)
            },
        }
    return {"status": "ok", "has_data": True, **source, "statistics": summary}


def _recursive_historical_forecast(meter_id: str, horizon: int) -> list[dict[str, Any]]:
    daily = pd.read_csv(CLEANED_DIR / f"{meter_id}_daily.csv", parse_dates=["date"])
    metadata = json.loads(
        (ARTIFACTS_DIR / f"{meter_id}_metadata.json").read_text(encoding="utf-8")
    )
    with np.load(ARTIFACTS_DIR / f"{meter_id}_scaler.npz") as saved:
        scaler = ScratchStandardScaler()
        scaler.mean_ = saved["mean"]
        scaler.scale_ = saved["scale"]
    ridge = ScratchRidgeRegression.from_dict(
        json.loads(
            (ARTIFACTS_DIR / f"{meter_id}_ridge.json").read_text(encoding="utf-8")
        )
    )
    forest = ScratchRandomForestRegressor.from_dict(
        json.loads(
            (ARTIFACTS_DIR / f"{meter_id}_random_forest.json").read_text(
                encoding="utf-8"
            )
        )
    )
    forecasts: list[dict[str, Any]] = []
    for _ in range(horizon):
        features, forecast_date = build_next_day_features(daily)
        if features.columns.tolist() != metadata["feature_names"]:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Feature schema mismatch for {meter_id}.",
            )
        scaled = scaler.transform(features.to_numpy(dtype=float))
        ridge_value = max(0.0, float(ridge.predict(scaled)[0]))
        forest_value = max(0.0, float(forest.predict(scaled)[0]))
        forecasts.append(
            {
                "date": forecast_date.date().isoformat(),
                "ridge_prediction_kwh": ridge_value,
                "random_forest_prediction_kwh": forest_value,
                "ensemble_prediction_kwh": (ridge_value + forest_value) / 2,
            }
        )
        synthetic = {
            "date": forecast_date,
            "consumption_kwh": (ridge_value + forest_value) / 2,
            "complete": True,
        }
        daily = pd.concat([daily, pd.DataFrame([synthetic])], ignore_index=True)
    return forecasts


def _recursive_user_forecast(daily: pd.DataFrame, horizon: int) -> list[dict[str, Any]]:
    from model.random_forest import ScratchRandomForestRegressor
    from model.ridge import ScratchRidgeRegression
    from src.preprocess import ScratchStandardScaler

    history = _valid_observed_daily(daily)[["date", "consumption_kwh", "complete"]].copy()
    features, target = build_time_series_features(history)
    if features.empty:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Insufficient valid history to construct forecasting features.",
        )
    x = features.to_numpy(dtype=float)
    y = target.to_numpy(dtype=float)
    scaler = ScratchStandardScaler().fit(x)
    x_scaled = scaler.transform(x)
    ridge = ScratchRidgeRegression(alpha=1.0).fit(x_scaled, y)
    forest = ScratchRandomForestRegressor(
        n_estimators=40,
        max_depth=4,
        min_samples_split=2,
        min_samples_leaf=2,
        max_features="sqrt",
        random_state=42,
    ).fit(x_scaled, y)

    result = history.copy()
    forecasts = []
    for _ in range(horizon):
        next_features, forecast_date = _next_user_features(result)
        scaled = scaler.transform(next_features.to_numpy(dtype=float))
        ridge_value = max(0.0, float(ridge.predict(scaled)[0]))
        forest_value = max(0.0, float(forest.predict(scaled)[0]))
        ensemble = (ridge_value + forest_value) / 2
        forecasts.append(
            {
                "date": forecast_date.date().isoformat(),
                "ridge_prediction_kwh": ridge_value,
                "random_forest_prediction_kwh": forest_value,
                "ensemble_prediction_kwh": ensemble,
            }
        )
        result = pd.concat(
            [
                result,
                pd.DataFrame(
                    [
                        {
                            "date": forecast_date,
                            "consumption_kwh": ensemble,
                            "complete": True,
                        }
                    ]
                ),
            ],
            ignore_index=True,
        )
    return forecasts


def _next_user_features(
    daily: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.Timestamp]:
    from src.preprocess import build_next_day_features

    features, forecast_date = build_next_day_features(daily)
    return features, forecast_date


@router.get("/ml/forecast")
def forecast(
    meter_id: MeterSource = Query(default="MH01"),
    horizon: int = Query(default=1, ge=1, le=30),
    current_user: WorkspacePrincipal = Depends(get_workspace),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    source, daily, _ = _meter_context(meter_id, current_user, db)
    if meter_id == "user":
        empty = _empty_or_insufficient(meter_id, current_user, db, source)
        if empty is not None:
            return empty
        forecasts = _recursive_user_forecast(daily, horizon)
    else:
        forecasts = _recursive_historical_forecast(meter_id, horizon)
    return {
        "status": "ok",
        "has_data": True,
        **source,
        "horizon_days": horizon,
        "forecasts": forecasts,
        "anomalies": [],
        "total_predicted_consumption_kwh": float(
            sum(row["ensemble_prediction_kwh"] for row in forecasts)
        ),
    }


def _ensemble_test_metrics(meter_id: str) -> dict[str, float]:
    path = REPORTS_DIR / "test_predictions.csv"
    try:
        predictions = pd.read_csv(path)
    except FileNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Persisted test predictions are unavailable.",
        ) from error
    required = {
        "feeder_id",
        "actual_kwh",
        "ridge_prediction_kwh",
        "random_forest_prediction_kwh",
    }
    if not required.issubset(predictions.columns):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Persisted test predictions do not match the expected schema.",
        )
    rows = predictions.loc[predictions["feeder_id"] == meter_id]
    if rows.empty:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Test predictions for {meter_id} are unavailable.",
        )
    actual = rows["actual_kwh"].to_numpy(dtype=float)
    ensemble = (
        rows["ridge_prediction_kwh"].to_numpy(dtype=float)
        + rows["random_forest_prediction_kwh"].to_numpy(dtype=float)
    ) / 2
    return {
        "mae": mae(actual, ensemble),
        "rmse": rmse(actual, ensemble),
        "mape": mape(actual, ensemble),
        "r2": r2_score(actual, ensemble),
    }


@router.get("/ml/models")
def model_inspection() -> dict[str, Any]:
    metrics_path = REPORTS_DIR / "ml_metrics.json"
    try:
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Persisted model metrics are unavailable.",
        ) from error
    models: dict[str, Any] = {}
    for meter_id in ("MH01", "BR02"):
        artifact_path = ARTIFACTS_DIR / f"{meter_id}_metadata.json"
        try:
            metadata = json.loads(artifact_path.read_text(encoding="utf-8"))
        except FileNotFoundError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Model metadata for {meter_id} is unavailable.",
            ) from error
        models[meter_id] = {
            "source": PROVENANCE_NAME,
            "location": METER_INFO[meter_id]["location"],
            "ridge": {
                "implementation": "Custom NumPy (L2 Ridge)",
                "alpha": metadata["selected_ridge_alpha"],
                "validation_rmse": metadata["ridge_validation_rmse"],
                "test_metrics": metrics[meter_id]["models"]["ridge"],
                "train_metrics": metrics[meter_id]["train_metrics"]["ridge"],
                "validation_metrics": metrics[meter_id]["validation_metrics"]["ridge"],
            },
            "random_forest": {
                "implementation": "Custom NumPy (CART Ensemble)",
                **metadata["selected_random_forest"],
                "validation_rmse": metadata["random_forest_validation_rmse"],
                "test_metrics": metrics[meter_id]["models"]["random_forest"],
                "train_metrics": metrics[meter_id]["train_metrics"]["random_forest"],
                "validation_metrics": metrics[meter_id]["validation_metrics"]["random_forest"],
            },
            "ensemble": {
                "implementation": "Equal-weight Ridge + Random Forest mean",
                "test_metrics": _ensemble_test_metrics(meter_id),
            },
            "isolation_forest": {
                "implementation": "Custom NumPy (Isolation Trees)",
                "contamination": 0.05,
                "anomaly_test_count": metrics[meter_id]["anomaly_count"],
                "anomaly_test_samples": metrics[meter_id]["anomaly_test_samples"],
                "anomaly_test_rate": metrics[meter_id]["anomaly_rate"],
            },
            "scaler": {"implementation": "Custom NumPy StandardScaler"},
            "training_samples": metrics[meter_id]["training_samples"],
            "train_samples": metrics[meter_id]["train_samples"],
            "validation_samples": metrics[meter_id]["validation_samples"],
            "test_samples": metrics[meter_id]["test_samples"],
            "final_fit_samples": metrics[meter_id]["final_fit_samples"],
        }
    return {"status": "ok", "models": models}


@router.get("/reports/ml")
def ml_report() -> dict[str, Any]:
    report_path = REPORTS_DIR / "ML_REPORT.md"
    try:
        report = report_path.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The persisted ML report is unavailable.",
        ) from error
    figures_dir = REPORTS_DIR / "figures"
    figures = sorted(
        path.name
        for path in figures_dir.glob("*.png")
        if path.is_file()
    )
    return {
        "status": "ok",
        "report": report,
        "figures": figures,
        "source": PROVENANCE_NAME,
    }


@router.get("/ml/anomalies")
def anomalies(
    meter_id: MeterSource = Query(default="MH01"),
    current_user: WorkspacePrincipal = Depends(get_workspace),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    source, daily, hourly = _meter_context(meter_id, current_user, db)
    if meter_id == "user":
        empty = _empty_or_insufficient(meter_id, current_user, db, source)
        if empty is not None:
            return empty
        complete_daily = _valid_observed_daily(daily)
        user_hourly = hourly
        if user_hourly is None:
            user_hourly = pd.DataFrame(
                columns=["timestamp", "consumption_kwh"]
            )
        anomaly_features = build_anomaly_features(
            complete_daily, user_hourly
        )
        training_values = anomaly_features.to_numpy(dtype=float)
        forest = ScratchIsolationForest(
            n_estimators=100, contamination=0.05, random_state=42
        ).fit(training_values)
        scores = forest.score_samples(training_values)
        labels = forest.predict(training_values)
        dates = anomaly_features.index
    else:
        predictions = predict_feeder(
            meter_id,
            cleaned_dir=CLEANED_DIR,
            artifacts_dir=ARTIFACTS_DIR,
        )
        flagged = predictions.loc[predictions["is_anomaly"]]
        return {
            "status": "ok",
            "has_data": True,
            **source,
            "anomaly_count": int(len(flagged)),
            "analyzed_days": int(len(predictions)),
            "anomaly_rate": (
                float(len(flagged) / len(predictions)) if len(predictions) else 0.0
            ),
            "anomalies": [
                {
                    "date": _iso_date(row["date"]),
                    "score": float(row["anomaly_score"]),
                }
                for row in flagged.to_dict(orient="records")
            ],
            "forecasts": [],
            "total_predicted_consumption_kwh": None,
        }
    flagged_indexes = np.flatnonzero(labels == -1)
    return {
        "status": "ok",
        "has_data": True,
        **source,
        "anomaly_count": int(len(flagged_indexes)),
        "analyzed_days": int(len(anomaly_features)),
        "anomaly_rate": float(len(flagged_indexes) / len(anomaly_features)),
        "anomalies": [
            {
                "date": _iso_date(dates[index]),
                "score": float(scores[index]),
            }
            for index in flagged_indexes
        ],
        "forecasts": [],
        "total_predicted_consumption_kwh": None,
    }


def _csv_columns(columns: list[str]) -> dict[str, str]:
    return {
        re.sub(r"[^a-z0-9]+", "_", column.strip().lower()).strip("_"): column
        for column in columns
    }


def _parse_user_csv(content: bytes) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    try:
        frame = pd.read_csv(io.BytesIO(content))
    except (
        pd.errors.EmptyDataError,
        pd.errors.ParserError,
        UnicodeDecodeError,
        ValueError,
    ) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The uploaded file is not a readable CSV.",
        ) from error
    if frame.empty:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The uploaded CSV contains no observations.",
        )
    columns = _csv_columns([str(column) for column in frame.columns])
    timestamp_column = next(
        (columns[name] for name in TIMESTAMP_CANDIDATES if name in columns), None
    )
    if timestamp_column is None and {"date", "time"}.issubset(columns):
        timestamps = pd.to_datetime(
            frame[columns["date"]].astype(str)
            + " "
            + frame[columns["time"]].astype(str),
            errors="coerce",
            utc=True,
        )
    elif timestamp_column is not None:
        timestamps = pd.to_datetime(
            frame[timestamp_column], errors="coerce", utc=True
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="CSV needs a date or timestamp column.",
        )
    consumption_column = next(
        (columns[name] for name in CONSUMPTION_CANDIDATES if name in columns), None
    )
    if consumption_column is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "CSV needs an explicit consumption column (consumption_kwh, kwh, "
                "t_kWh, or energy_kwh); cumulative meter readings are not accepted."
            ),
        )
    values = pd.to_numeric(frame[consumption_column], errors="coerce")
    valid = timestamps.notna() & values.notna() & np.isfinite(values)
    if (values[valid] < 0).any():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Consumption values must be non-negative.",
        )
    valid_frame = pd.DataFrame(
        {"timestamp": timestamps[valid], "consumption_kwh": values[valid]}
    )
    if valid_frame.empty:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="No valid chronological consumption observations were found.",
        )
    valid_frame["timestamp"] = valid_frame["timestamp"].dt.floor("h")
    hourly = (
        valid_frame.groupby("timestamp", as_index=False, sort=True).agg(
            consumption_kwh=("consumption_kwh", "sum")
        )
    )
    hourly["date"] = hourly["timestamp"].dt.date
    daily = (
        hourly.groupby("date", as_index=False, sort=True).agg(
            consumption_kwh=("consumption_kwh", "sum")
        )
    )
    return daily, hourly, int(len(valid_frame))


@router.post("/ingestion/upload-csv", status_code=status.HTTP_201_CREATED)
async def upload_csv(
    file: UploadFile = File(...),
    user: WorkspacePrincipal = Depends(get_workspace),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    filename = Path(file.filename or "upload.csv").name[:255]
    if Path(filename).suffix.lower() != ".csv":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only CSV uploads are supported.",
        )
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    await file.close()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"CSV uploads are limited to {MAX_UPLOAD_BYTES} bytes.",
        )
    daily, hourly, source_rows = _parse_user_csv(content)
    upload = Upload(
        user_id=user.id,
        filename=filename,
        row_count=source_rows,
        valid_days=len(daily),
        start_date=daily["date"].min(),
        end_date=daily["date"].max(),
    )
    db.add(upload)
    db.flush()
    db.add_all(
        [
            UserDailyObservation(
                user_id=user.id,
                upload_id=upload.id,
                date=row["date"],
                consumption_kwh=float(row["consumption_kwh"]),
            )
            for row in daily.to_dict(orient="records")
        ]
    )
    db.add_all(
        [
            UserHourlyObservation(
                user_id=user.id,
                upload_id=upload.id,
                timestamp=pd.Timestamp(row["timestamp"]).to_pydatetime(),
                consumption_kwh=float(row["consumption_kwh"]),
            )
            for row in hourly.to_dict(orient="records")
        ]
    )
    db.commit()
    valid_days = _user_valid_day_count(db, user.id)
    return {
        "id": upload.id,
        "filename": upload.filename,
        "source_rows": source_rows,
        "valid_observed_days": valid_days,
        "forecasting_eligible": valid_days >= MINIMUM_USER_DAYS,
        "minimum_valid_observed_days": MINIMUM_USER_DAYS,
        "start_date": upload.start_date.isoformat() if upload.start_date else None,
        "end_date": upload.end_date.isoformat() if upload.end_date else None,
    }


@router.get("/ingestion/uploads")
def list_uploads(
    user: WorkspacePrincipal = Depends(get_workspace),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    uploads = db.scalars(
        select(Upload).where(Upload.user_id == user.id).order_by(Upload.created_at.desc())
    ).all()
    return {
        "uploads": [
            {
                "id": row.id,
                "filename": row.filename,
                "row_count": row.row_count,
                "valid_days": row.valid_days,
                "start_date": row.start_date.isoformat() if row.start_date else None,
                "end_date": row.end_date.isoformat() if row.end_date else None,
                "created_at": row.created_at.isoformat(),
            }
            for row in uploads
        ]
    }


@router.delete("/ingestion/uploads/{upload_id}")
def delete_upload(
    upload_id: int,
    user: WorkspacePrincipal = Depends(get_workspace),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    upload = db.scalar(
        select(Upload).where(Upload.id == upload_id, Upload.user_id == user.id)
    )
    if upload is None:
        raise HTTPException(status_code=404, detail="Upload not found.")
    db.execute(
        delete(UserDailyObservation).where(
            UserDailyObservation.upload_id == upload_id,
            UserDailyObservation.user_id == user.id,
        )
    )
    db.execute(
        delete(UserHourlyObservation).where(
            UserHourlyObservation.upload_id == upload_id,
            UserHourlyObservation.user_id == user.id,
        )
    )
    db.delete(upload)
    db.commit()
    return {"deleted": True}


def _user_valid_day_count(db: Session, user_id: int) -> int:
    return int(
        db.scalar(
            select(func.count(func.distinct(UserDailyObservation.date))).where(
                UserDailyObservation.user_id == user_id,
                UserDailyObservation.consumption_kwh >= 0,
            )
        )
        or 0
    )


def _bill_payload(bill: Bill) -> dict[str, Any]:
    return {
        "id": bill.id,
        "period_start": bill.period_start.isoformat(),
        "period_end": bill.period_end.isoformat(),
        "consumption_kwh": bill.consumption_kwh,
        "amount_inr": bill.amount_inr,
    }


def _user_bills(db: Session, user_id: int) -> list[dict[str, Any]]:
    bills = db.scalars(
        select(Bill)
        .where(Bill.user_id == user_id)
        .order_by(Bill.period_start, Bill.id)
    ).all()
    return [_bill_payload(row) for row in bills]


@router.get("/bills")
def get_bills(
    user: WorkspacePrincipal = Depends(get_workspace),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return {"bills": _user_bills(db, user.id)}


@router.post("/bills", status_code=status.HTTP_201_CREATED)
def create_bill(
    request: BillCreate,
    user: WorkspacePrincipal = Depends(get_workspace),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    bill = Bill(user_id=user.id, **request.model_dump())
    db.add(bill)
    db.commit()
    db.refresh(bill)
    return _bill_payload(bill)


@router.delete("/bills/{bill_id}")
def delete_bill(
    bill_id: int,
    user: WorkspacePrincipal = Depends(get_workspace),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    bill = db.scalar(select(Bill).where(Bill.id == bill_id, Bill.user_id == user.id))
    if bill is None:
        raise HTTPException(status_code=404, detail="Bill not found.")
    db.delete(bill)
    db.commit()
    return {"deleted": True}


@router.get("/appliances")
def get_appliances(
    user: WorkspacePrincipal = Depends(get_workspace),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    appliances = db.scalars(
        select(Appliance).where(Appliance.user_id == user.id)
    ).all()
    return {
        "appliances": [
            {
                "id": appliance.id,
                "name": appliance.name,
                "rated_watts": appliance.rated_watts,
                "hours_per_day": appliance.hours_per_day,
                "quantity": appliance.quantity,
            }
            for appliance in appliances
        ]
    }


@router.post("/appliances", status_code=status.HTTP_201_CREATED)
def create_appliance(
    request: ApplianceCreate,
    user: WorkspacePrincipal = Depends(get_workspace),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    appliance = Appliance(user_id=user.id, **request.model_dump())
    db.add(appliance)
    db.commit()
    db.refresh(appliance)
    return {
        "id": appliance.id,
        "name": appliance.name,
        "rated_watts": appliance.rated_watts,
        "hours_per_day": appliance.hours_per_day,
        "quantity": appliance.quantity,
    }


@router.delete("/appliances/{appliance_id}")
def delete_appliance(
    appliance_id: int,
    user: WorkspacePrincipal = Depends(get_workspace),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    appliance = db.scalar(
        select(Appliance).where(
            Appliance.id == appliance_id, Appliance.user_id == user.id
        )
    )
    if appliance is None:
        raise HTTPException(status_code=404, detail="Appliance not found.")
    db.delete(appliance)
    db.commit()
    return {"deleted": True}


def _source_daily_or_empty(
    meter_id: MeterSource,
    current_user: WorkspacePrincipal,
    db: Session,
) -> tuple[dict[str, Any], pd.DataFrame, dict[str, Any] | None]:
    source, daily, _ = _meter_context(meter_id, current_user, db)
    empty = None
    if meter_id == "user":
        empty = _empty_or_insufficient(
            meter_id, current_user, db, source
        )
    return source, daily, empty


@router.post("/simulator/savings")
def simulate_savings(
    request: SavingsRequest,
    meter_id: MeterSource = Query(default="MH01"),
    current_user: WorkspacePrincipal = Depends(get_workspace),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    source, raw_daily, empty = _source_daily_or_empty(meter_id, current_user, db)
    if empty is not None:
        return {**empty, "estimated_monthly_savings_inr": None}
    daily = _valid_observed_daily(raw_daily)
    if daily.empty:
        return {
            **_empty_contract(source, "No valid consumption observations are available."),
            "estimated_monthly_savings_inr": None,
        }
    observed_daily_average = float(daily.tail(30)["consumption_kwh"].mean())
    baseline_monthly = observed_daily_average * 30
    projected_monthly = baseline_monthly * (
        1 - request.reduction_percent / 100
    )
    if meter_id == "user" and current_user is not None:
        tariff = _tariff_for_user(db, current_user.id)
    else:
        tariff = SAMPLE_TARIFF
    return {
        "status": "ok",
        "has_data": True,
        **source,
        "baseline_monthly_consumption_kwh": baseline_monthly,
        "projected_monthly_consumption_kwh": projected_monthly,
        "reduction_percent": request.reduction_percent,
        "estimated_monthly_savings_inr": round(
            _bill_estimate(baseline_monthly, tariff)
            - _bill_estimate(projected_monthly, tariff),
            2,
        ),
        "is_sample_tariff": tariff["is_sample_tariff"],
    }


@router.get("/recommendations")
def recommendations(
    meter_id: MeterSource = Query(default="MH01"),
    current_user: WorkspacePrincipal = Depends(get_workspace),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    source, raw_daily, empty = _source_daily_or_empty(meter_id, current_user, db)
    if empty is not None:
        return {**empty, "recommendations": []}
    daily = _valid_observed_daily(raw_daily)
    if daily.empty:
        return {
            **_empty_contract(source, "No valid consumption observations are available."),
            "recommendations": [],
        }
    recent_mean = float(daily.tail(30)["consumption_kwh"].mean())
    suggestions = [
        {
            "title": "Shift flexible usage away from peak hours",
            "description": (
                "Review high-consumption periods in the supplied historical data "
                "and shift flexible appliance use where practical."
            ),
            "estimated_reduction_percent": 5,
        },
        {
            "title": "Track daily consumption",
            "description": (
                "Compare daily usage with your recent baseline before changing "
                "appliance schedules."
            ),
            "estimated_reduction_percent": 3,
        },
    ]
    if meter_id == "user" and current_user is not None:
        appliances = db.scalars(
            select(Appliance).where(Appliance.user_id == current_user.id)
        ).all()
        for appliance in appliances:
            if appliance.rated_watts * appliance.hours_per_day * appliance.quantity >= 1000:
                suggestions.append(
                    {
                        "title": f"Review {appliance.name} operating hours",
                        "description": (
                            "This appliance's entered rated power and daily usage "
                            "suggest reviewing its schedule."
                        ),
                        "estimated_reduction_percent": None,
                    }
                )
    return {
        "status": "ok",
        "has_data": True,
        **source,
        "recent_average_daily_consumption_kwh": recent_mean,
        "recommendations": suggestions,
    }
