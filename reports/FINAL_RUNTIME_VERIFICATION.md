# WattWise AI Phase 3 — Final Runtime Verification

## Result

Phase 3 frontend build and local runtime checks completed against the existing Phase 2 API. Phase 1 model training artifacts and reports have since been regenerated with a chronological 70% Training / 15% Validation / 15% Test split; API and frontend contracts remain unchanged.

## Build, tests, and dependency audit

| Check | Result |
|---|---|
| `npm --prefix .\frontend run build` | Passed; TypeScript check reported 0 errors and Vite emitted no chunk-size warning |
| `python -m pytest -q` | 34 passed after the 70/15/15 retraining |
| Prohibited dependency search in source, manifests, and lockfile | 0 matches for `sklearn`, `scikit-learn`, `xgboost`, `lightgbm`, `statsmodels`, or `joblib` |
| `npm install` audit | 0 vulnerabilities |

Largest generated bundle: `charts` at 475.92 kB (135.27 kB gzip). The React vendor chunk is 223.67 kB (69.43 kB gzip); Analytics, Forecast, Anomalies, Simulator, and Reports are separate lazy-loaded route chunks.

## Verified CEEW coverage and totals

All historical source labels identify the CEEW Historical Study (2019–2021), not live utility telemetry. API hourly, daily, and monthly aggregate totals each reconciled with the corresponding cleaned CSV totals for both feeders.

| Meter | Locality label | Calendar days | Observed dates | Complete observed days | Incomplete observed days | Missing calendar days | Cleaned daily total |
|---|---|---:|---:|---:|---:|---:|---:|
| MH01 | Mathura (Peri-Urban) | 659 | 399 | 397 | 2 | 260 | 1,976.127 kWh |
| BR02 | Bareilly (Urban Municipal) | 607 | 405 | 405 | 0 | 202 | 1,997.953 kWh |

The totals are full cleaned daily CSV sums. Dashboard KPIs use valid complete observed days; coverage metadata separately retains incomplete observed days and missing calendar days.

## Persisted 70/15/15 from-scratch model evaluation

Features are kept in chronological order. `ScratchStandardScaler` is fit only on Training; Ridge and Random Forest candidates are fit on Training and selected using Validation RMSE. The selected regressors are refit on Train+Validation (85%) using the Training-fitted scaler, then evaluated on the untouched Test partition. MAPE is displayed as a percentage.

| Meter | Train / Validation / Test | Model | Partition | MAE (kWh) | RMSE (kWh) | MAPE | R² |
|---|---:|---|---|---:|---:|---:|---:|
| MH01 | 268 / 57 / 58 | Ridge | Train | 0.7739 | 1.0462 | 25.09% | 0.8112 |
| MH01 | 268 / 57 / 58 | Ridge | Validation | 1.1813 | 1.5215 | 20.89% | 0.2436 |
| MH01 | 268 / 57 / 58 | Ridge | Test | 0.9413 | 1.1876 | 34.03% | -0.2566 |
| MH01 | 268 / 57 / 58 | Random Forest | Train | 0.4203 | 0.5650 | 15.10% | 0.9449 |
| MH01 | 268 / 57 / 58 | Random Forest | Validation | 1.2118 | 1.5321 | 20.36% | 0.2329 |
| MH01 | 268 / 57 / 58 | Random Forest | Test | 0.7895 | 1.0763 | 30.18% | -0.0320 |
| BR02 | 273 / 59 / 59 | Ridge | Train | 0.8926 | 1.1757 | 24.19% | 0.8094 |
| BR02 | 273 / 59 / 59 | Ridge | Validation | 0.7701 | 0.9403 | 13.87% | 0.8606 |
| BR02 | 273 / 59 / 59 | Ridge | Test | 0.6755 | 0.8863 | 38.63% | 0.2156 |
| BR02 | 273 / 59 / 59 | Random Forest | Train | 0.4761 | 0.6235 | 12.72% | 0.9464 |
| BR02 | 273 / 59 / 59 | Random Forest | Validation | 0.8597 | 1.0717 | 14.69% | 0.8189 |
| BR02 | 273 / 59 / 59 | Random Forest | Test | 0.7832 | 1.0217 | 43.73% | -0.0424 |

Persisted Isolation Forest results, fit only on 268 MH01 and 273 BR02 Training behavior rows, flagged 6/58 (10.34%) and 2/59 (3.39%) of the untouched Test rows. Full eligible-history predictions reported 28/383 (7.31%) for MH01 and 17/391 (4.35%) for BR02.

## Live API and browser checks

- Started the local FastAPI backend at `http://127.0.0.1:8000` and Vite at `http://127.0.0.1:5173`.
- Confirmed dashboard and analytics show the correct locality labels and coverage metadata for MH01 and BR02.
- Verified hourly, daily, and monthly API totals against each cleaned CSV; all six comparisons passed.
- Verified seven-day forecasts, non-empty anomaly analyses, persisted ML model details, and the ML report endpoint for both historical meters.
- Retrieved a Stage 3 figure through `/reports/figures/`; HTTP 200. The ML report lists 8 figures.
- Registered a fresh account and checked Dashboard, Analytics Overview and Statistics, Forecast, Anomalies, Recommendations, and Savings Simulator. All returned an empty/insufficient-data response with `has_data: false`, `total_predicted_consumption_kwh: null`, and no historical location or coverage leakage.
- Browser smoke checks confirmed blank Login/Register fields, both historical dashboard labels, the My Data onboarding state on Dashboard, Analytics, Forecast, and Anomalies, the explicit “Forecast unavailable — more consumption history required” state, and the responsive mobile navigation drawer.

## Runtime commands

```powershell
python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
Set-Location frontend
& .\node_modules\.bin\vite.cmd --host 127.0.0.1 --port 5173
```

For frontend builds and tests:

```powershell
npm --prefix .\frontend run build
python -m pytest -q
```
