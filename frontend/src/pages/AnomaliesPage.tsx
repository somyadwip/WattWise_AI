import { useNavigate } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useSource } from "../context/SourceContext";
import { isEmptyDataResponse, meterQuery } from "../lib/api";
import { Card, EmptyState, ErrorBanner, Loading, PageHeader, SourceBanner, useResource } from "../components/ui";

interface Anomaly { date: string; score: number }
interface AnomalyResult {
  status: string;
  has_data: boolean;
  reason?: string;
  source?: string;
  coverage?: Record<string, number | string>;
  anomaly_count: number;
  analyzed_days: number;
  anomaly_rate: number;
  anomalies: Anomaly[];
}

export default function AnomaliesPage() {
  const { meterId } = useSource();
  const navigate = useNavigate();
  const { data, error, loading } = useResource<AnomalyResult>(`/api/ml/anomalies?${meterQuery(meterId)}`);
  const empty = isEmptyDataResponse(data);
  return (
    <>
      <PageHeader eyebrow="BEHAVIORAL OUTLIERS" title="Anomaly detection" description="Unusual daily consumption patterns identified by the Isolation Forest model." />
      {error && <ErrorBanner message={error} />}
      {data && <SourceBanner meterId={meterId} source={data.source} coverage={data.coverage} />}
      {loading && <Loading label="Scanning consumption behavior" />}
      {!loading && empty && (
        <>
          <div className="empty-telemetry">No telemetry data available</div>
          {meterId === "user"
            ? <EmptyState reason={data?.reason} onUpload={() => navigate("/ingestion")} />
            : <EmptyState reason="No telemetry data is available for this source." />}
        </>
      )}
      {!loading && data?.has_data && !empty && (
        <>
          <div className="anomaly-summary">
            <Card><small>Flagged days</small><strong>{data.anomaly_count}</strong><span>out of {data.analyzed_days} analyzed days</span></Card>
            <Card><small>Observed anomaly rate</small><strong>{(data.anomaly_rate * 100).toFixed(1)}%</strong><span>Score threshold calibrated on training data</span></Card>
          </div>
          {data.anomalies.length === 0 ? (
            <div className="success-empty"><div className="success-check">✓</div><div><h2>Analysis complete — 0 anomalies detected</h2><p>Consumption behavior was analyzed successfully. No days crossed the calibrated anomaly threshold.</p></div></div>
          ) : (
            <>
              <Card className="chart-card">
                <div className="card-heading"><div><h2>Anomaly score by flagged date</h2><p>Only dates classified as unusual are shown</p></div></div>
                <div className="chart-wrap">
                  <ResponsiveContainer width="100%" height="100%"><BarChart data={data.anomalies} margin={{ left: -16, right: 8 }}>
                    <CartesianGrid stroke="#e9eff3" strokeDasharray="4 5" vertical={false} /><XAxis dataKey="date" tickLine={false} axisLine={false} /><YAxis tickLine={false} axisLine={false} /><Tooltip formatter={(value) => [Number(value).toFixed(4), "Anomaly score"]} />
                      <Bar dataKey="score" fill="#fb7185" radius={[5, 5, 0, 0]} />
                  </BarChart></ResponsiveContainer>
                </div>
              </Card>
              <Card className="table-card"><div className="card-heading"><div><h2>Flagged dates</h2><p>Lower isolation scores indicate more unusual observations</p></div></div>
                <div className="table-scroll"><table><thead><tr><th>Date</th><th>Isolation score</th><th>Classification</th></tr></thead><tbody>{data.anomalies.map((item) => <tr key={item.date}><td>{item.date}</td><td>{item.score.toFixed(5)}</td><td><span className="status-tag warn">Anomaly</span></td></tr>)}</tbody></table></div>
              </Card>
            </>
          )}
        </>
      )}
    </>
  );
}
