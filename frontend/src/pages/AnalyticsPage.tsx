import { BarChart3, CalendarDays, Gauge } from "lucide-react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useSource } from "../context/SourceContext";
import { isEmptyDataResponse, meterQuery } from "../lib/api";
import { Card, EmptyState, ErrorBanner, formatKwh, KpiCard, Loading, PageHeader, SourceBanner, useResource } from "../components/ui";

interface Point { timestamp?: string; date?: string; month?: string; consumption_kwh: number | null }
interface Stats {
  count: number;
  mean: number;
  median: number;
  std: number;
  iqr: number;
  skewness?: number;
  kurtosis_excess?: number;
  peak_to_average_ratio: number;
  weekday_vs_weekend?: { weekday_mean_kwh?: number; weekend_mean_kwh?: number };
  lag_autocorrelations: Record<string, number | null>;
}
interface Overview {
  status: string;
  has_data: boolean;
  reason?: string;
  source?: string;
  coverage?: Record<string, number | string>;
  hourly_total_consumption_kwh?: number;
  daily_total_consumption_kwh?: number;
  monthly_total_consumption_kwh?: number;
  hourly_aggregations?: Point[];
  daily_aggregations?: Point[];
  monthly_aggregations?: Point[];
}
interface StatisticsResponse { status: string; has_data: boolean; reason?: string; statistics: Stats | null }

const shortDate = (value?: string) => value ? value.slice(0, 10) : "";

export default function AnalyticsPage() {
  const { meterId } = useSource();
  const query = meterQuery(meterId);
  const overview = useResource<Overview>(`/api/analytics/overview?${query}`);
  const statistics = useResource<StatisticsResponse>(`/api/analytics/statistics?${query}`);
  const empty = isEmptyDataResponse(overview.data);
  const stats = statistics.data?.statistics;

  return (
    <>
      <PageHeader eyebrow="PATTERNS & PERFORMANCE" title="Analytics & statistics" description="Explore hourly shape, daily change, seasonality, and descriptive statistics." />
      {overview.error && <ErrorBanner message={overview.error} />}
      {statistics.error && <ErrorBanner message={statistics.error} />}
      {overview.data && <SourceBanner meterId={meterId} source={overview.data.source} coverage={overview.data.coverage} />}
      {(overview.loading || statistics.loading) && <Loading label="Preparing your analytics" />}
      {!overview.loading && empty && <EmptyState reason={overview.data?.reason} />}
      {!overview.loading && overview.data?.has_data && !empty && (
        <>
          <div className="kpi-grid analytics-totals">
            <KpiCard label="Hourly total" value={formatKwh(overview.data.hourly_total_consumption_kwh)} note="Reconciles to cleaned hourly CSV" icon={<Gauge size={18} />} />
            <KpiCard label="Daily total" value={formatKwh(overview.data.daily_total_consumption_kwh)} note="Reconciles to cleaned daily CSV" icon={<CalendarDays size={18} />} />
            <KpiCard label="Monthly total" value={formatKwh(overview.data.monthly_total_consumption_kwh)} note="Reconciles to cleaned monthly CSV" icon={<BarChart3 size={18} />} />
          </div>
          <div className="chart-grid">
            <Card className="chart-card">
              <div className="card-heading"><div><h2>Daily consumption trend</h2><p>Observed dates; gaps remain visible</p></div><CalendarDays size={18} /></div>
              <div className="chart-wrap">
                <ResponsiveContainer width="100%" height="100%"><AreaChart data={overview.data.daily_aggregations || []} margin={{ left: -16, right: 8 }}>
                  <defs><linearGradient id="dailyAnalyticsFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#10b981" stopOpacity={0.28} /><stop offset="95%" stopColor="#10b981" stopOpacity={0.015} /></linearGradient></defs>
                  <CartesianGrid stroke="#e9eff3" strokeDasharray="4 5" vertical={false} /><XAxis dataKey="date" tickFormatter={shortDate} minTickGap={35} tickLine={false} axisLine={false} /><YAxis tickLine={false} axisLine={false} />
                  <Tooltip labelFormatter={(value) => String(value).slice(0, 10)} formatter={(v) => [formatKwh(Number(v)), "Daily consumption"]} />
                  <Area type="monotone" dataKey="consumption_kwh" stroke="#10b981" strokeWidth={2} fill="url(#dailyAnalyticsFill)" dot={false} connectNulls={false} />
                </AreaChart></ResponsiveContainer>
              </div>
            </Card>
            <Card className="chart-card">
              <div className="card-heading"><div><h2>Monthly seasonality</h2><p>Monthly energy totals</p></div><BarChart3 size={18} /></div>
              <div className="chart-wrap">
                <ResponsiveContainer width="100%" height="100%"><BarChart data={overview.data.monthly_aggregations || []} margin={{ left: -16, right: 8 }}>
                  <defs><linearGradient id="monthlyBars" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#06b6d4" /><stop offset="100%" stopColor="#10b981" /></linearGradient></defs>
                  <CartesianGrid stroke="#e9eff3" strokeDasharray="4 5" vertical={false} /><XAxis dataKey="month" tickFormatter={(value: string) => value.slice(0, 7)} tickLine={false} axisLine={false} /><YAxis tickLine={false} axisLine={false} />
                  <Tooltip labelFormatter={(value) => String(value).slice(0, 7)} formatter={(v) => [formatKwh(Number(v)), "Monthly consumption"]} />
                  <Bar dataKey="consumption_kwh" fill="url(#monthlyBars)" radius={[5, 5, 0, 0]} />
                </BarChart></ResponsiveContainer>
              </div>
            </Card>
            <Card className="chart-card full-width-chart">
              <div className="card-heading"><div><h2>Hourly load profile</h2><p>Hourly observed energy; source is historical, not live</p></div><Gauge size={18} /></div>
              <div className="chart-wrap short-chart">
                <ResponsiveContainer width="100%" height="100%"><LineChart data={overview.data.hourly_aggregations || []} margin={{ left: -16, right: 8 }}>
                  <CartesianGrid stroke="#e9eff3" strokeDasharray="4 5" vertical={false} /><XAxis dataKey="timestamp" tickFormatter={(value: string) => value.slice(0, 10)} minTickGap={50} tickLine={false} axisLine={false} /><YAxis tickLine={false} axisLine={false} />
                  <Tooltip labelFormatter={(value) => String(value).replace("T", " ")} formatter={(v) => [formatKwh(Number(v)), "Hourly consumption"]} />
                  <Line type="monotone" dataKey="consumption_kwh" stroke="#0e7490" strokeWidth={1.5} dot={false} />
                </LineChart></ResponsiveContainer>
              </div>
            </Card>
          </div>
          {stats && (
            <section className="stats-section">
              <div className="section-title"><div><h2>Stage 4 statistical summary</h2><p>Descriptive statistics over valid daily observations</p></div><span className="count-pill">{stats.count} days</span></div>
              <div className="stats-grid">
                <StatCard label="Mean" value={formatKwh(stats.mean)} />
                <StatCard label="Median" value={formatKwh(stats.median)} />
                <StatCard label="Standard deviation" value={formatKwh(stats.std)} />
                <StatCard label="Interquartile range" value={formatKwh(stats.iqr)} />
                <StatCard label="Skewness" value={num(stats.skewness)} />
                <StatCard label="Excess kurtosis" value={num(stats.kurtosis_excess)} />
                <StatCard label="Peak-to-average" value={`${num(stats.peak_to_average_ratio)}×`} />
                <StatCard label="Weekday average" value={formatKwh(stats.weekday_vs_weekend?.weekday_mean_kwh)} />
                <StatCard label="Weekend average" value={formatKwh(stats.weekday_vs_weekend?.weekend_mean_kwh)} />
                {Object.entries(stats.lag_autocorrelations || {}).map(([lag, value]) => <StatCard key={lag} label={`Lag ${lag} autocorrelation`} value={num(value)} />)}
              </div>
            </section>
          )}
        </>
      )}
      {!overview.loading && !overview.error && !overview.data && <Card>Analytics are not available.</Card>}
      {meterId === "user" && empty && <p className="subtle-note">Monthly bills are displayed in Data ingestion and are separate from daily analytics and ML history.</p>}
    </>
  );
}

function num(value?: number | null) {
  return value == null || !Number.isFinite(value) ? "—" : value.toFixed(2);
}

function StatCard({ label, value }: { label: string; value: string }) {
  return <Card className="stat-card"><small>{label}</small><strong>{value}</strong></Card>;
}
