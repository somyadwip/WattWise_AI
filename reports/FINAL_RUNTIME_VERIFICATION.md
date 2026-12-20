# WattWise AI Phase 3 — Final Runtime Verification

## Result

Phase 3 frontend build and local runtime checks completed against the existing Phase 2 API and frozen Phase 1 artifacts. No Phase 1 model code or artifacts were changed.

## Build, tests, and dependency audit

| Check | Result |
|---|---|
| `npm --prefix .\frontend run build` | Passed; TypeScript check reported 0 errors and Vite emitted no chunk-size warning |
| `python -m pytest -q` | 30 passed |
| Prohibited dependency search in source, manifests, and lockfile | 0 matches for `sklearn`, `scikit-learn`, `xgboost`, `lightgbm`, `statsmodels`, or `joblib` |
| `npm install` audit | 0 vulnerabilities |

Largest generated bundle: `charts` at 475.92 kB (135.27 kB gzip). The React vendor chunk is 223.67 kB (69.43 kB gzip); Analytics, Forecast, Anomalies, Simulator, and Reports are separate lazy-loaded route chunks.

## Verified CEEW coverage and totals

All historical source labels identify the CEEW Historical Study (2019–2021), not live utility telemetry. API hourly, daily, and monthly aggregate totals each reconciled with the corresponding cleaned CSV totals for both feeders.

| Meter | Locality label | Calendar days | Observed dates | Complete observed days | Incomplete observed days | Missing calendar days | Cleaned daily total |
|---|---|---:|---:|---:|---:|---:|---:|
| MH01 | Mathura (Peri-Urban) — explicitly NOT urban | 659 | 399 | 397 | 2 | 260 | 1,976.127 kWh |
| BR02 | Bareilly (Urban Municipal) — explicitly NOT rural | 607 | 405 | 405 | 0 | 202 | 1,997.953 kWh |

The totals are full cleaned daily CSV sums. Dashboard KPIs use valid complete observed days; coverage metadata separately retains incomplete observed days and missing calendar days.

## Persisted from-scratch model evaluation

Metrics are persisted holdout-set results from `reports/ml_metrics.json`. MAPE is displayed as a percentage.

| Meter | Model | Test samples | MAE (kWh) | RMSE (kWh) | MAPE | R² |
|---|---|---:|---:|---:|---:|---:|
| MH01 | Scratch Ridge Regression | 77 | 0.9491 | 1.1868 | 30.46% | 0.3861 |
| MH01 | Scratch Random Forest | 77 | 0.9052 | 1.1532 | 29.15% | 0.4204 |
| BR02 | Scratch Ridge Regression | 79 | 0.6836 | 0.8792 | 33.16% | 0.5598 |
| BR02 | Scratch Random Forest | 79 | 0.7770 | 0.9938 | 40.45% | 0.4375 |

Persisted holdout Isolation Forest results were 4/77 (5.19%) for MH01 and 6/79 (7.59%) for BR02. Live `/api/ml/anomalies` scans reported 20/383 (5.22%) and 22/391 (5.63%), respectively; these are full eligible-history scans, not just holdout samples.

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
