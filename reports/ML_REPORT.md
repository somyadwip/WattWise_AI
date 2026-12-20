# WattWise AI — Phase 1 ML Report

Evaluation uses a chronological 80/20 split. MAPE is reported as a percentage; zero-valued targets are excluded from its denominator.

## MH01

- Training samples: 306
- Test samples: 77
- Isolation Forest anomalies in test: 4 / 77 (5.19%)
- Selected Ridge alpha (internal validation): 1.0
- Selected Random Forest parameters (internal validation): {'n_estimators': 20, 'max_depth': 8, 'min_samples_split': 2}

| Model | MAE (kWh) | RMSE (kWh) | MAPE (%) | R² |
|---|---:|---:|---:|---:|
| ridge | 0.9491 | 1.1868 | 30.46 | 0.3861 |
| random_forest | 0.9052 | 1.1532 | 29.15 | 0.4204 |

## BR02

- Training samples: 312
- Test samples: 79
- Isolation Forest anomalies in test: 6 / 79 (7.59%)
- Selected Ridge alpha (internal validation): 10.0
- Selected Random Forest parameters (internal validation): {'n_estimators': 20, 'max_depth': 4, 'min_samples_split': 2}

| Model | MAE (kWh) | RMSE (kWh) | MAPE (%) | R² |
|---|---:|---:|---:|---:|
| ridge | 0.6836 | 0.8792 | 33.16 | 0.5598 |
| random_forest | 0.7770 | 0.9938 | 40.45 | 0.4375 |
