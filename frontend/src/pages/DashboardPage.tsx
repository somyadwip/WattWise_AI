import { ArrowUpRight, CalendarDays, Coins, Gauge, TrendingUp } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useSource } from "../context/SourceContext";
import { isEmptyDataResponse, meterQuery, type EmptyResponse, type SourceMetadata } from "../lib/api";
import { Card, EmptyState, ErrorBanner, formatKwh, KpiCard, Loading, PageHeader, SourceBanner, useResource } from "../components/ui";

interface DashboardResponse extends Partial<SourceMetadata>, Partial<EmptyResponse> {
  kpis?: {
    observed_days: number;
    total_observed_consumption_kwh: number;
    average_observed_daily_consumption_kwh: number;
    last_observed_date: string;
    estimated_tariff_inr: number;
    is_sample_tariff: boolean;
  };
  recent_consumption?: { date: string; consumption_kwh: number }[];
}

export default function DashboardPage() {
  const { meterId } = useSource();
  const navigate = useNavigate();
  const { data, error, loading } = useResource<DashboardResponse>(`/api/dashboard/summary?${meterQuery(meterId)}`);
  const empty = isEmptyDataResponse(data);

  return (
    <>
      <PageHeader eyebrow="ENERGY OVERVIEW" title="Your energy dashboard" description="A clear view of consumption, trends, and what’s next." />
      {error && <ErrorBanner message={error} />}
      {data && <SourceBanner meterId={meterId} source={data.source} coverage={data.coverage} />}
      {loading && <Loading />}
      {!loading && empty && <EmptyState reason={data?.reason} onUpload={() => navigate("/ingestion")} />}
      {!loading && data?.has_data && !empty && data.kpis && (
        <>
          <div className="kpi-grid">
            <KpiCard label="Complete observed days" value={String(data.kpis.observed_days)} note="Valid dates included in KPIs" icon={<CalendarDays size={18} />} />
            <KpiCard label="Complete-day consumption" value={formatKwh(data.kpis.total_observed_consumption_kwh)} note="Complete valid days only" icon={<Gauge size={18} />} />
            <KpiCard label="Daily average" value={formatKwh(data.kpis.average_observed_daily_consumption_kwh)} note={`Last observed ${data.kpis.last_observed_date}`} icon={<TrendingUp size={18} />} />
            <KpiCard label="Estimated bill" value={`₹${data.kpis.estimated_tariff_inr.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`} note={data.kpis.is_sample_tariff ? "Sample benchmark tariff" : "Your custom tariff"} icon={<Coins size={18} />} />
          </div>
          <div className="dashboard-grid">
            <Card className="chart-card">
              <div className="card-heading"><div><h2>Recent consumption</h2><p>Daily energy use · latest observations</p></div><Link to="/analytics" className="text-link">Explore analytics <ArrowUpRight size={15} /></Link></div>
              <div className="chart-wrap">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={data.recent_consumption || []} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
                    <defs><linearGradient id="dashboardFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#10b981" stopOpacity={0.28} /><stop offset="95%" stopColor="#10b981" stopOpacity={0.015} /></linearGradient></defs>
                    <CartesianGrid stroke="#e9eff3" strokeDasharray="4 5" vertical={false} />
                    <XAxis dataKey="date" tickFormatter={(value: string) => value.slice(5)} tickLine={false} axisLine={false} minTickGap={32} />
                    <YAxis tickLine={false} axisLine={false} />
                    <Tooltip formatter={(value) => [`${Number(value).toFixed(2)} kWh`, "Consumption"]} labelFormatter={(label) => `Date: ${label}`} />
                    <Area type="monotone" dataKey="consumption_kwh" stroke="#10b981" strokeWidth={2.5} fill="url(#dashboardFill)" dot={false} activeDot={{ r: 4, fill: "#06b6d4", stroke: "#fff", strokeWidth: 2 }} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </Card>
            <Card className="quick-card">
              <h2>Keep exploring</h2><p>Turn your meter history into practical next steps.</p>
              <Link to="/forecast" className="quick-link"><span className="quick-icon"><TrendingUp size={18} /></span><span><b>Explore a forecast</b><small>See 1, 7, or 30-day projections</small></span><ArrowUpRight size={16} /></Link>
              <Link to="/anomalies" className="quick-link"><span className="quick-icon cyan"><Gauge size={18} /></span><span><b>Review anomalies</b><small>Find unusual usage days</small></span><ArrowUpRight size={16} /></Link>
              <Link to="/simulator" className="quick-link"><span className="quick-icon amber"><Coins size={18} /></span><span><b>Simulate savings</b><small>Explore a usage reduction</small></span><ArrowUpRight size={16} /></Link>
            </Card>
          </div>
          <p className="data-note"><CalendarDays size={15} /> Historical coverage may contain missing calendar dates; charts reflect the observations available in this source.</p>
        </>
      )}
      {!loading && data?.has_data === undefined && !error && <Card><p>Dashboard data is not available.</p></Card>}
      {meterId === "user" && empty && <div className="subtle-note">Monthly bills are tracked separately and do not count toward the 15-day daily ML history requirement.</div>}
    </>
  );
}
