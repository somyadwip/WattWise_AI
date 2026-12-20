import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useSource } from "../context/SourceContext";
import { isEmptyDataResponse, meterQuery } from "../lib/api";
import { Card, EmptyState, ErrorBanner, formatKwh, Loading, PageHeader, SourceBanner, useResource } from "../components/ui";

interface ForecastRow {
  date: string;
  ridge_prediction_kwh: number;
  random_forest_prediction_kwh: number;
  ensemble_prediction_kwh: number;
}
interface ForecastResult {
  status: string;
  has_data: boolean;
  reason?: string;
  source?: string;
  coverage?: Record<string, number | string>;
  forecasts: ForecastRow[];
  total_predicted_consumption_kwh: number | null;
}
interface Metric { mae: number; rmse: number; mape: number; r2: number }
interface ModelDetail {
  implementation: string;
  alpha?: number;
  n_estimators?: number;
  max_depth?: number;
  min_samples_split?: number;
  train_metrics?: Metric;
  validation_metrics?: Metric;
  test_metrics: Metric;
}
interface FeederModels {
  ridge: ModelDetail;
  random_forest: ModelDetail;
  ensemble: ModelDetail;
  training_samples: number;
  train_samples: number;
  validation_samples: number;
  test_samples: number;
  final_fit_samples: number;
}
interface ModelResult { models: Record<string, FeederModels> }

export default function ForecastPage() {
  const { meterId } = useSource();
  const [horizon, setHorizon] = useState(7);
  const navigate = useNavigate();
  const forecast = useResource<ForecastResult>(`/api/ml/forecast?${meterQuery(meterId)}&horizon=${horizon}`);
  const models = useResource<ModelResult>(meterId === "user" ? null : "/api/ml/models");
  const model = models.data?.models[meterId];
  const empty = isEmptyDataResponse(forecast.data);

  return (
    <>
      <PageHeader eyebrow="MODEL FORECASTING" title="Consumption forecast" description="Recursive projections from the saved Ridge and Random Forest models." actions={
        <div className="segmented-control" aria-label="Forecast horizon">
          {[1, 7, 30].map((days) => <button key={days} className={horizon === days ? "selected" : ""} onClick={() => setHorizon(days)}>{days}D</button>)}
        </div>
      } />
      {forecast.error && <ErrorBanner message={forecast.error} />}
      {forecast.data && <SourceBanner meterId={meterId} source={forecast.data.source} coverage={forecast.data.coverage} />}
      {forecast.loading && <Loading label="Generating forecast" />}
      {!forecast.loading && empty && (
        <>
          <div className="forecast-unavailable">Forecast unavailable — more consumption history required</div>
          <EmptyState reason={forecast.data?.reason} onUpload={() => navigate("/ingestion")} />
        </>
      )}
      {!forecast.loading && forecast.data?.has_data && !empty && (
        <>
          <div className="forecast-total">
            <div><small>{horizon}-day ensemble estimate</small><strong>{forecast.data.total_predicted_consumption_kwh == null ? "Forecast unavailable — more consumption history required" : formatKwh(forecast.data.total_predicted_consumption_kwh)}</strong></div>
            <span className="forecast-pill">Model projection · not a guarantee</span>
          </div>
          <Card className="chart-card">
            <div className="card-heading"><div><h2>Model projections</h2><p>Daily forecasts from each independent model</p></div></div>
            <div className="chart-wrap">
              <ResponsiveContainer width="100%" height="100%"><AreaChart data={forecast.data.forecasts} margin={{ left: -16, right: 10 }}>
                <defs><linearGradient id="ridgeFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#10b981" stopOpacity={0.24} /><stop offset="95%" stopColor="#10b981" stopOpacity={0.01} /></linearGradient><linearGradient id="forestFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#06b6d4" stopOpacity={0.2} /><stop offset="95%" stopColor="#06b6d4" stopOpacity={0.01} /></linearGradient></defs>
                <CartesianGrid stroke="#e9eff3" strokeDasharray="4 5" vertical={false} /><XAxis dataKey="date" tickLine={false} axisLine={false} /><YAxis tickLine={false} axisLine={false} /><Tooltip formatter={(value) => [formatKwh(Number(value)), ""]} />
                <Area type="monotone" dataKey="ridge_prediction_kwh" name="Ridge" stroke="#10b981" fill="url(#ridgeFill)" /><Area type="monotone" dataKey="random_forest_prediction_kwh" name="Random Forest" stroke="#06b6d4" fill="url(#forestFill)" />
              </AreaChart></ResponsiveContainer>
            </div>
          </Card>
          {meterId !== "user" && model && (
            <section className="model-comparison">
              <div className="section-title">
                <div><h2>Model comparison</h2><p>Chronological 70% Training / 15% Validation / 15% Test · no shuffling</p></div>
                <span className="count-pill">{model.train_samples} / {model.validation_samples} / {model.test_samples} samples</span>
              </div>
              <div className="model-card-grid">
                <ModelCard title="Ridge Regression" model={model.ridge} />
                <ModelCard title="Random Forest" model={model.random_forest} />
                <ModelCard title="Equal-weight Ensemble" model={model.ensemble} />
              </div>
              <Card className="table-card">
                <div className="card-heading"><div><h2>Train · Validation · Test metrics</h2><p>Ridge and Random Forest were tuned on Validation; Test remained untouched.</p></div></div>
                <div className="table-scroll"><table><thead><tr><th>Model</th><th>Split</th><th>MAE</th><th>RMSE</th><th>MAPE</th><th>R²</th></tr></thead><tbody>
                  <MetricRow name="Ridge Regression" split="Training" metrics={model.ridge.train_metrics} />
                  <MetricRow name="Ridge Regression" split="Validation" metrics={model.ridge.validation_metrics} />
                  <MetricRow name="Ridge Regression" split="Test" metrics={model.ridge.test_metrics} />
                  <MetricRow name="Random Forest" split="Training" metrics={model.random_forest.train_metrics} />
                  <MetricRow name="Random Forest" split="Validation" metrics={model.random_forest.validation_metrics} />
                  <MetricRow name="Random Forest" split="Test" metrics={model.random_forest.test_metrics} />
                  <MetricRow name="Ensemble" split="Test" metrics={model.ensemble.test_metrics} />
                </tbody></table></div>
                <p className="table-note">Final Ridge and Random Forest estimators were refit on {model.final_fit_samples} Train+Validation samples. The equal-weight ensemble metric is calculated from persisted untouched-test predictions only.</p>
              </Card>
            </section>
          )}
          {meterId === "user" && <div className="subtle-note">Your personal forecast is trained only from this workspace’s valid daily observations. No historical feeder model metrics are shown.</div>}
        </>
      )}
    </>
  );
}

function ModelCard({ title, model }: { title: string; model: ModelDetail }) {
  const metrics = model.test_metrics;
  return (
    <Card className="model-metric-card">
      <div className="model-card-top"><span>{title}</span><small>{model.implementation}</small></div>
      {(model.alpha != null || model.n_estimators != null) && (
        <p className="model-hyperparameters">{model.alpha != null ? `α ${model.alpha}` : `${model.n_estimators} trees · depth ${model.max_depth} · split ${model.min_samples_split}`}</p>
      )}
      <div className="model-test-label">Untouched test · {metrics ? "persisted" : "unavailable"}</div>
      <div className="model-metric-values">
        <span><small>MAE</small><b>{metrics.mae.toFixed(3)}</b></span>
        <span><small>RMSE</small><b>{metrics.rmse.toFixed(3)}</b></span>
        <span><small>MAPE</small><b>{(metrics.mape * 100).toFixed(1)}%</b></span>
        <span><small>R²</small><b>{metrics.r2.toFixed(3)}</b></span>
      </div>
    </Card>
  );
}

function MetricRow({ name, split, metrics }: { name: string; split: string; metrics?: Metric }) {
  return (
    <tr>
      <td><b>{name}</b></td><td>{split}</td>
      <td>{metrics ? metrics.mae.toFixed(3) : "—"}</td>
      <td>{metrics ? metrics.rmse.toFixed(3) : "—"}</td>
      <td>{metrics ? `${(metrics.mape * 100).toFixed(1)}%` : "—"}</td>
      <td>{metrics ? metrics.r2.toFixed(3) : "—"}</td>
    </tr>
  );
}
