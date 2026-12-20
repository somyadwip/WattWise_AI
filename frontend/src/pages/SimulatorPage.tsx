import { useEffect, useState, type FormEvent } from "react";
import { api, errorMessage, isEmptyDataResponse, meterQuery } from "../lib/api";
import { useSource } from "../context/SourceContext";
import { Card, EmptyState, ErrorBanner, PageHeader, SourceBanner, useResource } from "../components/ui";

interface Appliance {
  id: number;
  name: string;
  rated_watts: number;
  hours_per_day: number;
  quantity: number;
}
interface AppliancesResponse { appliances: Appliance[] }
interface SavingsResponse {
  status: string;
  has_data: boolean;
  reason?: string;
  source?: string;
  coverage?: Record<string, number | string>;
  baseline_monthly_consumption_kwh?: number;
  projected_monthly_consumption_kwh?: number;
  estimated_monthly_savings_inr: number | null;
  is_sample_tariff?: boolean;
}
interface RecommendationsResponse {
  status?: string;
  has_data: boolean;
  reason?: string;
  recommendations?: { title: string; description: string; estimated_reduction_percent: number | null }[];
}

export default function SimulatorPage() {
  const { meterId } = useSource();
  const [reduction, setReduction] = useState(10);
  const [applianceForm, setApplianceForm] = useState({ name: "", rated_watts: "", hours_per_day: "", quantity: "1" });
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<SavingsResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const appliances = useResource<AppliancesResponse>(meterId === "user" ? "/api/appliances" : null);
  const recommendations = useResource<RecommendationsResponse>(`/api/recommendations?${meterQuery(meterId)}`);
  const savedTariff = useResource<{ tariff: { is_sample_tariff: boolean } }>(meterId === "user" ? "/api/profile" : null);
  const emptySavings = isEmptyDataResponse(result);
  const emptyRecommendations = isEmptyDataResponse(recommendations.data);

  async function calculate(event?: FormEvent) {
    event?.preventDefault();
    setError(null);
    setBusy(true);
    try {
      setResult(await api<SavingsResponse>(`/api/simulator/savings?${meterQuery(meterId)}`, {
        method: "POST",
        body: JSON.stringify({ reduction_percent: reduction }),
      }));
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => { void calculate(); }, [meterId]);

  async function addAppliance(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await api<Appliance>("/api/appliances", {
        method: "POST",
        body: JSON.stringify({
          name: applianceForm.name,
          rated_watts: Number(applianceForm.rated_watts),
          hours_per_day: Number(applianceForm.hours_per_day),
          quantity: Number(applianceForm.quantity),
        }),
      });
      appliances.setData(await api<AppliancesResponse>("/api/appliances"));
      setApplianceForm({ name: "", rated_watts: "", hours_per_day: "", quantity: "1" });
    } catch (reason) {
      setError(errorMessage(reason));
    }
  }

  async function removeAppliance(id: number) {
    try {
      await api(`/api/appliances/${id}`, { method: "DELETE" });
      appliances.setData(await api<AppliancesResponse>("/api/appliances"));
    } catch (reason) {
      setError(errorMessage(reason));
    }
  }

  return (
    <>
      <PageHeader eyebrow="WHAT-IF PLANNING" title="Savings simulator" description="Estimate the impact of usage changes using your selected source and tariff." />
      {error && <ErrorBanner message={error} />}
      {result && <SourceBanner meterId={meterId} source={result.source} coverage={result.coverage} />}
      {result?.is_sample_tariff && <div className="notice-box"><b>Sample / Prototype Benchmark Defaults</b><span>UPPCL Domestic LMV-1 rates are a sample benchmark, not an official bill quote. Customize rates in Profile & tariff.</span></div>}
      {emptySavings && <EmptyState reason={result?.reason} />}
      <div className="simulator-grid">
        <Card>
          <div className="card-heading"><div><h2>Consumption reduction scenario</h2><p>Estimate savings from a monthly usage reduction.</p></div></div>
          <form className="form-stack" onSubmit={calculate}>
            <label>Target reduction <strong className="range-value">{reduction}%</strong><input type="range" min="1" max="50" value={reduction} onChange={(event) => setReduction(Number(event.target.value))} /></label>
            <button className="button button-primary" disabled={busy}>{busy ? "Calculating…" : "Calculate scenario"}</button>
          </form>
          {result?.has_data && !emptySavings && result.estimated_monthly_savings_inr != null && (
            <div className="savings-result"><small>Estimated monthly savings</small><strong>₹{result.estimated_monthly_savings_inr.toLocaleString("en-IN", { maximumFractionDigits: 2 })}</strong><span>Baseline {Number(result.baseline_monthly_consumption_kwh).toFixed(1)} kWh → projected {Number(result.projected_monthly_consumption_kwh).toFixed(1)} kWh</span></div>
          )}
        </Card>
        <Card>
          <div className="card-heading"><div><h2>Appliance planner</h2><p>Save personal appliance details for recommendations.</p></div></div>
          {meterId !== "user" ? <p className="quiet-text">Select My Data to manage personal appliances.</p> : (
            <>
              <form className="form-stack appliance-form" onSubmit={addAppliance}>
                <label>Appliance name<input required value={applianceForm.name} onChange={(event) => setApplianceForm({ ...applianceForm, name: event.target.value })} placeholder="Refrigerator" /></label>
                <div className="two-column-form">
                  <label>Rated watts<input required type="number" min="1" value={applianceForm.rated_watts} onChange={(event) => setApplianceForm({ ...applianceForm, rated_watts: event.target.value })} /></label>
                  <label>Hours / day<input required type="number" min="0" max="24" step="0.5" value={applianceForm.hours_per_day} onChange={(event) => setApplianceForm({ ...applianceForm, hours_per_day: event.target.value })} /></label>
                </div>
                <label>Quantity<input required type="number" min="1" value={applianceForm.quantity} onChange={(event) => setApplianceForm({ ...applianceForm, quantity: event.target.value })} /></label>
                <button className="button button-secondary">Add appliance</button>
              </form>
              <div className="list-block">{(appliances.data?.appliances || []).map((item) => (
                <div className="data-list-row" key={item.id}><span className="row-main"><b>{item.name}</b><small>{item.rated_watts} W · {item.hours_per_day} h/day · qty {item.quantity}</small></span><button className="icon-button danger" onClick={() => removeAppliance(item.id)} aria-label={`Delete ${item.name}`}>×</button></div>
              ))}</div>
            </>
          )}
        </Card>
      </div>
      {recommendations.data?.has_data && !emptyRecommendations && !!recommendations.data.recommendations?.length && (
        <section className="stats-section"><div className="section-title"><div><h2>Practical recommendations</h2><p>General suggestions from this selected data source.</p></div></div><div className="recommendation-grid">{recommendations.data.recommendations.map((item, index) => <Card key={`${item.title}-${index}`}><h3>{item.title}</h3><p>{item.description}</p>{item.estimated_reduction_percent != null && <span className="status-tag">{item.estimated_reduction_percent}% potential reduction</span>}</Card>)}</div></section>
      )}
      {emptyRecommendations && <div className="subtle-note">{recommendations.data?.reason}</div>}
      {meterId === "user" && savedTariff.data && !savedTariff.data.tariff.is_sample_tariff && <p className="subtle-note">Your custom tariff is being used for this estimate.</p>}
    </>
  );
}
