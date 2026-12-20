import { useEffect, useState, type FormEvent } from "react";
import { api, errorMessage } from "../lib/api";
import { Card, ErrorBanner, PageHeader, useResource } from "../components/ui";

interface Tier { up_to_kwh: number | null; rate_inr_per_kwh: number }
interface Tariff {
  name: string;
  is_sample_tariff: boolean;
  billing_unit: string;
  fixed_monthly_charge_inr: number;
  tiers: Tier[];
}
interface Profile { user: { id: number; email: null; workspace_id: string }; tariff: Tariff; is_sample_tariff: boolean }

export default function ProfilePage() {
  const { data, error: loadError } = useResource<Profile>("/api/profile");
  const [tariff, setTariff] = useState<Tariff | null>(null);
  const [sanctionedLoad, setSanctionedLoad] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [customTariffSaved, setCustomTariffSaved] = useState(false);

  useEffect(() => {
    if (data) setTariff({ ...data.tariff, tiers: data.tariff.tiers.map((tier) => ({ ...tier })) });
  }, [data]);
  useEffect(() => {
    if (data?.user.workspace_id) {
      setSanctionedLoad(localStorage.getItem(`wattwise_sanctioned_load_${data.user.workspace_id}`) || "");
    }
  }, [data?.user.workspace_id]);

  function updateTier(index: number, field: keyof Tier, value: string) {
    if (!tariff) return;
    const tiers = tariff.tiers.map((tier) => ({ ...tier }));
    tiers[index] = {
      ...tiers[index],
      [field]: field === "up_to_kwh" ? (value ? Number(value) : null) : Number(value),
    };
    setTariff({ ...tariff, tiers });
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!tariff) return;
    setError(null);
    setMessage(null);
    setBusy(true);
    try {
      const saved = await api<{ tariff: Tariff; is_sample_tariff: boolean }>("/api/profile", {
        method: "PUT",
        body: JSON.stringify({
          name: tariff.name || "User custom tariff",
          fixed_monthly_charge_inr: Number(tariff.fixed_monthly_charge_inr),
          tiers: tariff.tiers.map((tier, index) => ({
            up_to_kwh: index === tariff.tiers.length - 1 ? null : Number(tier.up_to_kwh),
            rate_inr_per_kwh: Number(tier.rate_inr_per_kwh),
          })),
        }),
      });
      if (data?.user.workspace_id) {
        const key = `wattwise_sanctioned_load_${data.user.workspace_id}`;
        if (sanctionedLoad) localStorage.setItem(key, sanctionedLoad);
        else localStorage.removeItem(key);
      }
      setTariff(saved.tariff);
      setCustomTariffSaved(true);
      setMessage("Your custom tariff and sanctioned load have been saved.");
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  if (loadError) return <><PageHeader title="Profile & tariff" /><ErrorBanner message={loadError} /></>;
  if (!tariff) return <><PageHeader title="Profile & tariff" /><div className="loading-state">Loading your settings…</div></>;
  const isSample = customTariffSaved ? false : (data?.is_sample_tariff ?? tariff.is_sample_tariff);

  return (
    <>
      <PageHeader eyebrow="WORKSPACE SETTINGS" title="Profile & tariff" description="Manage this browser workspace and the tariff used for bill estimates." />
      {error && <ErrorBanner message={error} />}
      {message && <div className="success-banner">{message}</div>}
      {isSample && <div className="notice-box"><b>Sample / Prototype Benchmark Defaults</b><span>UPPCL Domestic LMV-1 rates are a benchmark estimate only. Edit the values to match your bill before relying on estimates.</span></div>}
      <div className="profile-grid">
        <Card><h2>Anonymous workspace</h2><p className="profile-email">{data?.user.workspace_id}</p><p className="quiet-text">Bills, uploads, appliances, and tariff settings are isolated to this workspace ID. Keep this browser’s local storage to return to the same workspace.</p></Card>
        <Card>
          <div className="card-heading"><div><h2>Tariff & sanctioned load</h2><p>Tariff inputs are saved to this workspace. Sanctioned load is stored locally in this browser.</p></div><span className={`status-tag ${isSample ? "warn" : ""}`}>{isSample ? "Sample benchmark" : "Custom tariff"}</span></div>
          <form onSubmit={save} className="form-stack">
            <label>Tariff name<input value={tariff.name} onChange={(event) => setTariff({ ...tariff, name: event.target.value })} /></label>
            <label>Fixed monthly charge (₹)<input type="number" min="0" step="any" value={tariff.fixed_monthly_charge_inr} onChange={(event) => setTariff({ ...tariff, fixed_monthly_charge_inr: Number(event.target.value) })} /></label>
            <label>Sanctioned load (kW)<input type="number" min="0" step="any" value={sanctionedLoad} onChange={(event) => setSanctionedLoad(event.target.value)} placeholder="Optional" /></label>
            <div className="tier-editor">
              <div className="tier-header"><h3>Energy rate tiers</h3><span>₹ per kWh</span></div>
              {tariff.tiers.map((tier, index) => (
                <div className="tier-row" key={index}>
                  <label>{index === tariff.tiers.length - 1 ? "Above (kWh)" : `Up to (kWh) ${index + 1}`}<input type="number" min="0" step="any" disabled={index === tariff.tiers.length - 1} value={tier.up_to_kwh ?? ""} placeholder={index === tariff.tiers.length - 1 ? "Unlimited" : ""} onChange={(event) => updateTier(index, "up_to_kwh", event.target.value)} /></label>
                  <label>Rate (₹/kWh)<input type="number" min="0" step="any" value={tier.rate_inr_per_kwh} onChange={(event) => updateTier(index, "rate_inr_per_kwh", event.target.value)} /></label>
                </div>
              ))}
            </div>
            <button type="submit" className="button button-primary" disabled={busy}>{busy ? "Saving…" : "Save custom settings"}</button>
          </form>
        </Card>
      </div>
    </>
  );
}
