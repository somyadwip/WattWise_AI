# WattWise AI — Machine Learning Report

The Ridge Regression and Random Forest estimators, Isolation Forest detector, and standardization transform use custom NumPy implementations. Evaluation uses an ordered 70% training / 15% validation / 15% test split with no shuffling. The scaler is fit on Training only. Hyperparameters are selected on Validation; selected regressors are refit on Train+Validation before final evaluation on the untouched Test partition. MAPE is reported as a percentage; zero-valued targets are excluded from its denominator.

## MH01

- Split samples: Train 268, Validation 57, Test 58
- Final regression fit samples (Train+Validation): 325
- Isolation Forest fit samples (Training only): 268
- Isolation Forest anomalies in untouched Test: 6 / 58 (10.34%)
- Selected Ridge alpha (internal validation): 0.1
- Selected Random Forest parameters (internal validation): {'n_estimators': 40, 'max_depth': 8, 'min_samples_split': 5}
- Validation RMSE: Ridge 1.5215, Random Forest 1.5321

| Model | Partition | MAE (kWh) | RMSE (kWh) | MAPE (%) | R² |
|---|---|---:|---:|---:|---:|
| Ridge Regression | Train | 0.7739 | 1.0462 | 25.09 | 0.8112 |
| Ridge Regression | Validation | 1.1813 | 1.5215 | 20.89 | 0.2436 |
| Ridge Regression | Test | 0.9413 | 1.1876 | 34.03 | -0.2566 |
| Random Forest | Train | 0.4203 | 0.5650 | 15.10 | 0.9449 |
| Random Forest | Validation | 1.2118 | 1.5321 | 20.36 | 0.2329 |
| Random Forest | Test | 0.7895 | 1.0763 | 30.18 | -0.0320 |

## BR02

- Split samples: Train 273, Validation 59, Test 59
- Final regression fit samples (Train+Validation): 332
- Isolation Forest fit samples (Training only): 273
- Isolation Forest anomalies in untouched Test: 2 / 59 (3.39%)
- Selected Ridge alpha (internal validation): 100.0
- Selected Random Forest parameters (internal validation): {'n_estimators': 40, 'max_depth': 8, 'min_samples_split': 2}
- Validation RMSE: Ridge 0.9403, Random Forest 1.0717

| Model | Partition | MAE (kWh) | RMSE (kWh) | MAPE (%) | R² |
|---|---|---:|---:|---:|---:|
| Ridge Regression | Train | 0.8926 | 1.1757 | 24.19 | 0.8094 |
| Ridge Regression | Validation | 0.7701 | 0.9403 | 13.87 | 0.8606 |
| Ridge Regression | Test | 0.6755 | 0.8863 | 38.63 | 0.2156 |
| Random Forest | Train | 0.4761 | 0.6235 | 12.72 | 0.9464 |
| Random Forest | Validation | 0.8597 | 1.0717 | 14.69 | 0.8189 |
| Random Forest | Test | 0.7832 | 1.0217 | 43.73 | -0.0424 |
