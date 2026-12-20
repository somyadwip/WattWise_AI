import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useSource } from "../context/SourceContext";
import { meterQuery } from "../lib/api";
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
interface ModelDetail { implementation: string; alpha?: number; n_estimators?: number; max_depth?: number; min_samples_split?: number; test_metrics: Metric }
interface ModelResult { models: Record<string, { ridge: ModelDetail; random_forest: ModelDetail; training_samples: number; test_samples: number }> }

export default function ForecastPage() {
  const { meterId } = useSource();
  const [horizon, setHorizon] = useState(7);
  const navigate = useNavigate();
  const forecast = useResource<ForecastResult>(`/api/ml/forecast?${meterQuery(meterId)}&horizon=${horizon}`);
  const models = useResource<ModelResult>(meterId === "user" ? null : "/api/ml/models");
  const model = models.data?.models[meterId];

  return (
    <>
      <PageHeader eyebrow="FROM-SCRATCH ML" title="Consumption forecast" description="Recursive projections from the saved Ridge and Random Forest models." actions={
        <div className="segmented-control" aria-label="Forecast horizon">
          {[1, 7, 30].map((days) => <button key={days} className={horizon === days ? "selected" : ""} onClick={() => setHorizon(days)}>{days}D</button>)}
        </div>
      } />
      {forecast.error && <ErrorBanner message={forecast.error} />}
      {forecast.data && <SourceBanner meterId={meterId} source={forecast.data.source} coverage={forecast.data.coverage} />}
      {forecast.loading && <Loading label="Generating forecast" />}
      {!forecast.loading && forecast.data?.has_data === false && (
        <>
          <div className="forecast-unavailable">Forecast unavailable — more consumption history required</div>
          <EmptyState reason={forecast.data.reason} onUpload={() => navigate("/ingestion")} />
        </>
      )}
      {!forecast.loading && forecast.data?.has_data && (
        <>
          <div className="forecast-total">
            <div><small>{horizon}-day ensemble estimate</small><strong>{forecast.data.total_predicted_consumption_kwh == null ? "Forecast unavailable — more consumption history required" : formatKwh(forecast.data.total_predicted_consumption_kwh)}</strong></div>
            <span className="forecast-pill">Model projection · not a guarantee</span>
          </div>
          <Card className="chart-card">
            <div className="card-heading"><div><h2>Model projections</h2><p>Daily forecasts from each independent model</p></div></div>
            <div className="chart-wrap">
              <ResponsiveContainer width="100%" height="100%"><AreaChart data={forecast.data.forecasts} margin={{ left: -16, right: 10 }}>
                <defs><linearGradient id="ridgeFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#10b981" stopOpacity={0.22} /><stop offset="95%" stopColor="#10b981" stopOpacity={0} /></linearGradient></defs>
                <CartesianGrid stroke="#e9eff3" vertical={false} /><XAxis dataKey="date" tickLine={false} axisLine={false} /><YAxis tickLine={false} axisLine={false} /><Tooltip formatter={(value) => [formatKwh(Number(value)), ""]} />
                <Area type="monotone" dataKey="ridge_prediction_kwh" name="Ridge" stroke="#059669" fill="url(#ridgeFill)" /><Area type="monotone" dataKey="random_forest_prediction_kwh" name="Random Forest" stroke="#0891b2" fillOpacity={0.04} fill="#06b6d4" />
              </AreaChart></ResponsiveContainer>
            </div>
          </Card>
          {meterId !== "user" && model && (
            <Card className="table-card">
              <div className="card-heading"><div><h2>From-scratch model comparison</h2><p>Persisted holdout results · {model.test_samples} test samples</p></div></div>
              <div className="table-scroll"><table><thead><tr><th>Model</th><th>Implementation</th><th>MAE</th><th>RMSE</th><th>MAPE</th><th>R²</th></tr></thead><tbody>
                <MetricRow name="Ridge Regression" model={model.ridge} />
                <MetricRow name="Random Forest" model={model.random_forest} />
              </tbody></table></div>
              <p className="table-note">Training set: {model.training_samples} samples. Metrics are historical holdout evaluation, not forecast certainty.</p>
            </Card>
          )}
          {meterId === "user" && <div className="subtle-note">Your personal forecast is trained only from your account’s valid daily observations. No historical feeder model metrics are shown.</div>}
        </>
      )}
    </>
  );
}

function MetricRow({ name, model }: { name: string; model: ModelDetail }) {
  const metrics = model.test_metrics;
  return <tr><td><b>{name}</b></td><td>{model.implementation}</td><td>{metrics.mae.toFixed(3)}</td><td>{metrics.rmse.toFixed(3)}</td><td>{(metrics.mape * 100).toFixed(1)}%</td><td>{metrics.r2.toFixed(3)}</td></tr>;
}
