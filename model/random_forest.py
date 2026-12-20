"""Decision tree and random forest regression implemented with NumPy."""

from __future__ import annotations

from typing import Any

import numpy as np


class ScratchDecisionTreeRegressor:
    """Regression tree that chooses splits by reduction in squared error."""

    def __init__(
        self,
        max_depth: int | None = 8,
        min_samples_split: int = 2,
        min_samples_leaf: int = 1,
        max_features: int | str | None = None,
        random_state: int | None = None,
    ) -> None:
        if max_depth is not None and max_depth < 1:
            raise ValueError("max_depth must be positive or None.")
        if min_samples_split < 2 or min_samples_leaf < 1:
            raise ValueError("Sample-size limits must be positive.")
        self.max_depth = max_depth
        self.min_samples_split = min_samples_split
        self.min_samples_leaf = min_samples_leaf
        self.max_features = max_features
        self.random_state = random_state
        self._rng = np.random.default_rng(random_state)
        self.tree_: dict[str, Any] | None = None
        self.n_features_in_: int | None = None

    def _feature_count(self, feature_count: int) -> int:
        if self.max_features is None:
            return feature_count
        if self.max_features == "sqrt":
            return max(1, int(np.sqrt(feature_count)))
        if isinstance(self.max_features, int):
            return min(feature_count, max(1, self.max_features))
        raise ValueError("max_features must be an integer, 'sqrt', or None.")

    def _build(self, x: np.ndarray, y: np.ndarray, depth: int) -> dict[str, Any]:
        prediction = float(y.mean())
        node: dict[str, Any] = {"value": prediction}
        if (
            y.size < self.min_samples_split
            or (self.max_depth is not None and depth >= self.max_depth)
            or np.all(y == y[0])
        ):
            return node

        feature_indices = self._rng.choice(
            x.shape[1],
            size=self._feature_count(x.shape[1]),
            replace=False,
        )
        parent_error = float(np.sum((y - prediction) ** 2))
        best_error = parent_error
        best_split: tuple[int, float, np.ndarray, np.ndarray] | None = None
        for feature in feature_indices:
            order = np.argsort(x[:, feature], kind="stable")
            sorted_x = x[order, feature]
            sorted_y = y[order]
            boundaries = np.flatnonzero(sorted_x[:-1] < sorted_x[1:]) + 1
            boundaries = boundaries[
                (boundaries >= self.min_samples_leaf)
                & (boundaries <= y.size - self.min_samples_leaf)
            ]
            if boundaries.size == 0:
                continue
            cumulative = np.cumsum(sorted_y)
            cumulative_square = np.cumsum(sorted_y**2)
            left_count = boundaries.astype(float)
            right_count = y.size - left_count
            left_sum = cumulative[boundaries - 1]
            right_sum = cumulative[-1] - left_sum
            left_sq = cumulative_square[boundaries - 1]
            right_sq = cumulative_square[-1] - left_sq
            errors = (
                left_sq - left_sum**2 / left_count
                + right_sq - right_sum**2 / right_count
            )
            best_index = int(np.argmin(errors))
            error = float(errors[best_index])
            if error < best_error:
                split_at = int(boundaries[best_index])
                # Use the first value in the right partition. A midpoint can round
                # to an endpoint for adjacent floating-point values.
                threshold = float(sorted_x[split_at])
                best_error = error
                best_split = (
                    int(feature),
                    threshold,
                    x[:, feature] < threshold,
                    x[:, feature] >= threshold,
                )

        if best_split is None:
            return node
        feature, threshold, left_mask, right_mask = best_split
        node.update(
            {
                "feature": feature,
                "threshold": threshold,
                "left": self._build(x[left_mask], y[left_mask], depth + 1),
                "right": self._build(x[right_mask], y[right_mask], depth + 1),
            }
        )
        return node

    def fit(self, features: np.ndarray, target: np.ndarray) -> "ScratchDecisionTreeRegressor":
        x = np.asarray(features, dtype=float)
        y = np.asarray(target, dtype=float).reshape(-1)
        if x.ndim != 2 or x.shape[0] != y.size or y.size == 0 or x.shape[1] == 0:
            raise ValueError("Expected non-empty 2D features and a matching target.")
        if not np.isfinite(x).all() or not np.isfinite(y).all():
            raise ValueError("Training data must contain only finite values.")
        self.n_features_in_ = x.shape[1]
        self._rng = np.random.default_rng(self.random_state)
        self.tree_ = self._build(x, y, 0)
        return self

    @staticmethod
    def _predict_one(row: np.ndarray, node: dict[str, Any]) -> float:
        if "feature" not in node:
            return float(node["value"])
        branch = "left" if row[node["feature"]] < node["threshold"] else "right"
        return ScratchDecisionTreeRegressor._predict_one(row, node[branch])

    def predict(self, features: np.ndarray) -> np.ndarray:
        if self.tree_ is None or self.n_features_in_ is None:
            raise RuntimeError("Model must be fitted before prediction.")
        x = np.asarray(features, dtype=float)
        if x.ndim != 2 or x.shape[1] != self.n_features_in_:
            raise ValueError("Prediction feature count does not match training data.")
        return np.asarray([self._predict_one(row, self.tree_) for row in x])

    def to_dict(self) -> dict[str, Any]:
        if self.tree_ is None:
            raise RuntimeError("Cannot serialize an unfitted model.")
        return {
            "max_depth": self.max_depth,
            "min_samples_split": self.min_samples_split,
            "min_samples_leaf": self.min_samples_leaf,
            "max_features": self.max_features,
            "random_state": self.random_state,
            "n_features_in": self.n_features_in_,
            "tree": self.tree_,
        }

    @classmethod
    def from_dict(cls, state: dict[str, Any]) -> "ScratchDecisionTreeRegressor":
        model = cls(
            state["max_depth"],
            state["min_samples_split"],
            state["min_samples_leaf"],
            state["max_features"],
            state["random_state"],
        )
        model.n_features_in_ = int(state["n_features_in"])
        model.tree_ = state["tree"]
        return model


class ScratchRandomForestRegressor:
    """Bootstrap aggregation of feature-subsampled regression trees."""

    def __init__(
        self,
        n_estimators: int = 20,
        max_depth: int | None = 8,
        min_samples_split: int = 2,
        min_samples_leaf: int = 1,
        max_features: int | str | None = "sqrt",
        random_state: int | None = None,
    ) -> None:
        if n_estimators < 1:
            raise ValueError("n_estimators must be positive.")
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.min_samples_split = min_samples_split
        self.min_samples_leaf = min_samples_leaf
        self.max_features = max_features
        self.random_state = random_state
        self.estimators_: list[ScratchDecisionTreeRegressor] = []
        self.n_features_in_: int | None = None

    def fit(self, features: np.ndarray, target: np.ndarray) -> "ScratchRandomForestRegressor":
        x = np.asarray(features, dtype=float)
        y = np.asarray(target, dtype=float).reshape(-1)
        if x.ndim != 2 or x.shape[0] != y.size or y.size == 0 or x.shape[1] == 0:
            raise ValueError("Expected non-empty 2D features and a matching target.")
        if not np.isfinite(x).all() or not np.isfinite(y).all():
            raise ValueError("Training data must contain only finite values.")
        self.n_features_in_ = x.shape[1]
        rng = np.random.default_rng(self.random_state)
        self.estimators_ = []
        for _ in range(self.n_estimators):
            sample = rng.integers(0, len(y), size=len(y))
            seed = int(rng.integers(0, np.iinfo(np.int32).max))
            tree = ScratchDecisionTreeRegressor(
                self.max_depth,
                self.min_samples_split,
                self.min_samples_leaf,
                self.max_features,
                seed,
            )
            tree.fit(x[sample], y[sample])
            self.estimators_.append(tree)
        return self

    def predict(self, features: np.ndarray) -> np.ndarray:
        if not self.estimators_ or self.n_features_in_ is None:
            raise RuntimeError("Model must be fitted before prediction.")
        x = np.asarray(features, dtype=float)
        if x.ndim != 2 or x.shape[1] != self.n_features_in_:
            raise ValueError("Prediction feature count does not match training data.")
        predictions = np.vstack([tree.predict(x) for tree in self.estimators_])
        return predictions.mean(axis=0)

    def to_dict(self) -> dict[str, Any]:
        if not self.estimators_:
            raise RuntimeError("Cannot serialize an unfitted model.")
        return {
            "n_estimators": self.n_estimators,
            "max_depth": self.max_depth,
            "min_samples_split": self.min_samples_split,
            "min_samples_leaf": self.min_samples_leaf,
            "max_features": self.max_features,
            "random_state": self.random_state,
            "n_features_in": self.n_features_in_,
            "estimators": [tree.to_dict() for tree in self.estimators_],
        }

    @classmethod
    def from_dict(cls, state: dict[str, Any]) -> "ScratchRandomForestRegressor":
        model = cls(
            state["n_estimators"],
            state["max_depth"],
            state["min_samples_split"],
            state["min_samples_leaf"],
            state["max_features"],
            state["random_state"],
        )
        model.n_features_in_ = int(state["n_features_in"])
        model.estimators_ = [
            ScratchDecisionTreeRegressor.from_dict(tree)
            for tree in state["estimators"]
        ]
        return model
