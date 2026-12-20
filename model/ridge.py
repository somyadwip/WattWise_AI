"""L2-regularized linear regression implemented with NumPy."""

from __future__ import annotations

import numpy as np


class ScratchRidgeRegression:
    """Ridge regression with an unpenalized intercept term."""

    def __init__(self, alpha: float = 1.0, fit_intercept: bool = True) -> None:
        if alpha < 0:
            raise ValueError("alpha must be non-negative.")
        self.alpha = float(alpha)
        self.fit_intercept = bool(fit_intercept)
        self.coef_: np.ndarray | None = None
        self.intercept_: float = 0.0

    def fit(self, features: np.ndarray, target: np.ndarray) -> "ScratchRidgeRegression":
        x = np.asarray(features, dtype=float)
        y = np.asarray(target, dtype=float).reshape(-1)
        if x.ndim != 2 or x.shape[0] != y.size or y.size == 0:
            raise ValueError("Expected 2D features and a matching non-empty target.")
        if not np.isfinite(x).all() or not np.isfinite(y).all():
            raise ValueError("Training data must contain only finite values.")
        design = np.column_stack((np.ones(x.shape[0]), x)) if self.fit_intercept else x
        penalty = np.eye(design.shape[1]) * self.alpha
        if self.fit_intercept:
            penalty[0, 0] = 0.0
        gram = design.T @ design + penalty
        right_hand = design.T @ y
        try:
            coefficients = np.linalg.solve(gram, right_hand)
        except np.linalg.LinAlgError:
            coefficients = np.linalg.lstsq(gram, right_hand, rcond=None)[0]
        if self.fit_intercept:
            self.intercept_ = float(coefficients[0])
            self.coef_ = coefficients[1:]
        else:
            self.intercept_ = 0.0
            self.coef_ = coefficients
        return self

    def predict(self, features: np.ndarray) -> np.ndarray:
        if self.coef_ is None:
            raise RuntimeError("Model must be fitted before prediction.")
        x = np.asarray(features, dtype=float)
        if x.ndim != 2 or x.shape[1] != self.coef_.shape[0]:
            raise ValueError("Prediction feature count does not match training data.")
        return x @ self.coef_ + self.intercept_

    def to_dict(self) -> dict[str, object]:
        if self.coef_ is None:
            raise RuntimeError("Cannot serialize an unfitted model.")
        return {
            "alpha": self.alpha,
            "fit_intercept": self.fit_intercept,
            "intercept": self.intercept_,
            "coefficients": self.coef_.tolist(),
        }

    @classmethod
    def from_dict(cls, state: dict[str, object]) -> "ScratchRidgeRegression":
        model = cls(float(state["alpha"]), bool(state["fit_intercept"]))
        model.intercept_ = float(state["intercept"])
        model.coef_ = np.asarray(state["coefficients"], dtype=float)
        return model
