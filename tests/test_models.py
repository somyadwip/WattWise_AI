import numpy as np

from model.isolation_forest import ScratchIsolationForest
from model.metrics import mae, mape, r2_score, rmse
from model.random_forest import (
    ScratchDecisionTreeRegressor,
    ScratchRandomForestRegressor,
)
from model.ridge import ScratchRidgeRegression


def test_regression_metrics_on_known_values_and_zero_safe_mape():
    actual = np.array([1.0, 2.0, 0.0])
    predicted = np.array([2.0, 2.0, 10.0])
    assert np.isclose(mae(actual, predicted), 11 / 3)
    assert np.isclose(rmse(actual, predicted), np.sqrt(101 / 3))
    assert mape(actual, predicted) == 0.5
    assert mape(np.zeros(2), np.ones(2)) == 0
    assert r2_score([1, 2, 3], [1, 2, 3]) == 1
    assert r2_score([4, 4], [3, 5]) == 0


def test_ridge_recovers_synthetic_linear_relationship():
    x = np.arange(20, dtype=float).reshape(-1, 1)
    y = 3 + 2 * x[:, 0]
    model = ScratchRidgeRegression(alpha=0).fit(x, y)
    assert np.allclose(model.predict(x), y)
    restored = ScratchRidgeRegression.from_dict(model.to_dict())
    assert np.allclose(restored.predict(x), y)


def test_decision_tree_learns_piecewise_target():
    x = np.arange(20, dtype=float).reshape(-1, 1)
    y = np.where(x[:, 0] < 10, 0.0, 10.0)
    model = ScratchDecisionTreeRegressor(max_depth=2, random_state=4).fit(x, y)
    assert np.array_equal(model.predict(x), y)


def test_decision_tree_splits_adjacent_floating_point_values():
    x = np.array([[1e16], [1e16], [1e16 + 2], [1e16 + 2]])
    y = np.array([0.0, 0.0, 10.0, 10.0])
    model = ScratchDecisionTreeRegressor(max_depth=1, random_state=4).fit(x, y)
    assert np.array_equal(model.predict(x), y)


def test_random_forest_learns_smooth_signal_and_round_trips():
    x = np.linspace(-1, 1, 80).reshape(-1, 1)
    y = x[:, 0] ** 2
    model = ScratchRandomForestRegressor(
        n_estimators=20,
        max_depth=5,
        min_samples_leaf=2,
        max_features=None,
        random_state=7,
    ).fit(x, y)
    assert np.mean((model.predict(x) - y) ** 2) < 0.03
    restored = ScratchRandomForestRegressor.from_dict(model.to_dict())
    assert np.allclose(restored.predict(x), model.predict(x))


def test_isolation_forest_scores_far_outlier_as_anomalous():
    normal = np.random.default_rng(12).normal(size=(100, 2))
    data = np.vstack([normal, [9.0, 9.0]])
    model = ScratchIsolationForest(
        n_estimators=100, contamination=0.05, random_state=3
    ).fit(data)
    scores = model.score_samples(data)
    assert np.isclose(model.threshold_, np.quantile(scores, 0.95))
    assert scores[-1] > np.median(scores[:-1])
    assert model.predict(data)[-1] == -1
    restored = ScratchIsolationForest.from_dict(model.to_dict())
    assert np.allclose(restored.score_samples(data), scores)
