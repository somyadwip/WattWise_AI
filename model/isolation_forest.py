"""Random isolation trees for unsupervised anomaly scoring."""

from __future__ import annotations

from typing import Any

import numpy as np


def _average_path_length(sample_count: int) -> float:
    if sample_count <= 1:
        return 0.0
    if sample_count == 2:
        return 1.0
    harmonic = sum(1.0 / value for value in range(1, sample_count))
    return float(2 * harmonic - 2 * (sample_count - 1) / sample_count)


class ScratchIsolationForest:
    """Isolation forest with random feature and split selection."""

    def __init__(
        self,
        n_estimators: int = 100,
        max_samples: int | str = "auto",
        contamination: float = 0.1,
        random_state: int | None = None,
    ) -> None:
        if n_estimators < 1:
            raise ValueError("n_estimators must be positive.")
        if not 0 < contamination <= 0.5:
            raise ValueError("contamination must be in (0, 0.5].")
        self.n_estimators = n_estimators
        self.max_samples = max_samples
        self.contamination = contamination
        self.random_state = random_state
        self.trees_: list[dict[str, Any]] = []
        self.sample_size_: int | None = None
        self.n_features_in_: int | None = None
        self.threshold_: float = 0.6

    def _build(
        self, x: np.ndarray, depth: int, max_depth: int, rng: np.random.Generator
    ) -> dict[str, Any]:
        if len(x) <= 1 or depth >= max_depth:
            return {"size": int(len(x))}
        candidates = np.flatnonzero(np.ptp(x, axis=0) > 0)
        if candidates.size == 0:
            return {"size": int(len(x))}
        feature = int(rng.choice(candidates))
        minimum = float(x[:, feature].min())
        maximum = float(x[:, feature].max())
        split = float(rng.uniform(minimum, maximum))
        left_mask = x[:, feature] < split
        if left_mask.all() or (~left_mask).all():
            return {"size": int(len(x))}
        return {
            "feature": feature,
            "split": split,
            "left": self._build(x[left_mask], depth + 1, max_depth, rng),
            "right": self._build(x[~left_mask], depth + 1, max_depth, rng),
        }

    def fit(self, features: np.ndarray) -> "ScratchIsolationForest":
        x = np.asarray(features, dtype=float)
        if x.ndim != 2 or x.shape[0] == 0 or x.shape[1] == 0:
            raise ValueError("Expected non-empty 2D features.")
        if not np.isfinite(x).all():
            raise ValueError("Training data must contain only finite values.")
        self.n_features_in_ = x.shape[1]
        self.sample_size_ = (
            min(256, len(x)) if self.max_samples == "auto" else int(self.max_samples)
        )
        if self.sample_size_ < 1:
            raise ValueError("max_samples must be positive.")
        self.sample_size_ = min(self.sample_size_, len(x))
        max_depth = int(np.ceil(np.log2(max(self.sample_size_, 2))))
        rng = np.random.default_rng(self.random_state)
        self.trees_ = []
        for _ in range(self.n_estimators):
            indices = rng.choice(len(x), size=self.sample_size_, replace=False)
            self.trees_.append(self._build(x[indices], 0, max_depth, rng))
        scores = self.score_samples(x)
        self.threshold_ = float(np.quantile(scores, 1 - self.contamination))
        return self

    @staticmethod
    def _path_length(row: np.ndarray, node: dict[str, Any], depth: int = 0) -> float:
        if "feature" not in node:
            return float(depth + _average_path_length(int(node["size"])))
        branch = "left" if row[node["feature"]] < node["split"] else "right"
        return ScratchIsolationForest._path_length(row, node[branch], depth + 1)

    def score_samples(self, features: np.ndarray) -> np.ndarray:
        if not self.trees_ or self.sample_size_ is None or self.n_features_in_ is None:
            raise RuntimeError("Model must be fitted before scoring.")
        x = np.asarray(features, dtype=float)
        if x.ndim != 2 or x.shape[1] != self.n_features_in_:
            raise ValueError("Input feature count does not match training data.")
        normalizer = _average_path_length(self.sample_size_)
        if normalizer == 0:
            return np.zeros(len(x), dtype=float)
        paths = np.asarray(
            [
                np.mean([self._path_length(row, tree) for tree in self.trees_])
                for row in x
            ]
        )
        return np.power(2.0, -paths / normalizer)

    def predict(self, features: np.ndarray) -> np.ndarray:
        scores = self.score_samples(features)
        return np.where(scores >= self.threshold_, -1, 1)

    def to_dict(self) -> dict[str, Any]:
        if not self.trees_:
            raise RuntimeError("Cannot serialize an unfitted model.")
        return {
            "n_estimators": self.n_estimators,
            "max_samples": self.max_samples,
            "contamination": self.contamination,
            "random_state": self.random_state,
            "sample_size": self.sample_size_,
            "n_features_in": self.n_features_in_,
            "threshold": self.threshold_,
            "trees": self.trees_,
        }

    @classmethod
    def from_dict(cls, state: dict[str, Any]) -> "ScratchIsolationForest":
        model = cls(
            state["n_estimators"],
            state["max_samples"],
            state["contamination"],
            state["random_state"],
        )
        model.sample_size_ = int(state["sample_size"])
        model.n_features_in_ = int(state["n_features_in"])
        model.threshold_ = float(state["threshold"])
        model.trees_ = state["trees"]
        return model
