"""Regression metrics implemented with NumPy only."""

from __future__ import annotations

import numpy as np


def _arrays(actual: np.ndarray, predicted: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    y_true = np.asarray(actual, dtype=float).reshape(-1)
    y_pred = np.asarray(predicted, dtype=float).reshape(-1)
    if y_true.shape != y_pred.shape or y_true.size == 0:
        raise ValueError("Actual and predicted values must have equal non-zero lengths.")
    if not np.isfinite(y_true).all() or not np.isfinite(y_pred).all():
        raise ValueError("Metric inputs must contain only finite values.")
    return y_true, y_pred


def mae(actual: np.ndarray, predicted: np.ndarray) -> float:
    y_true, y_pred = _arrays(actual, predicted)
    return float(np.mean(np.abs(y_true - y_pred)))


def rmse(actual: np.ndarray, predicted: np.ndarray) -> float:
    y_true, y_pred = _arrays(actual, predicted)
    return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))


def mape(actual: np.ndarray, predicted: np.ndarray) -> float:
    """Return mean absolute percentage error as a fraction, excluding zero targets."""
    y_true, y_pred = _arrays(actual, predicted)
    nonzero = y_true != 0
    if not nonzero.any():
        return 0.0
    return float(np.mean(np.abs((y_true[nonzero] - y_pred[nonzero]) / y_true[nonzero])))


def r2_score(actual: np.ndarray, predicted: np.ndarray) -> float:
    y_true, y_pred = _arrays(actual, predicted)
    residual_sum = float(np.sum((y_true - y_pred) ** 2))
    total_sum = float(np.sum((y_true - y_true.mean()) ** 2))
    if total_sum == 0:
        return 1.0 if residual_sum == 0 else 0.0
    return float(1 - residual_sum / total_sum)
