import { FileUp, Plus, Trash2 } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { api, errorMessage } from "../lib/api";
import { Card, ErrorBanner, PageHeader, useResource } from "../components/ui";
import { useSource } from "../context/SourceContext";

interface Bill {
  id: number;
  period_start: string;
  period_end: string;
  consumption_kwh: number;
  amount_inr: number | null;
}
interface BillsResponse { bills: Bill[] }
interface Upload {
  id: number;
  filename: string;
  row_count: number;
  valid_days: number;
  start_date: string | null;
  end_date: string | null;
  created_at: string;
}
interface UploadResponse { uploads: Upload[] }

export default function IngestionPage() {
  const { setMeterId } = useSource();
  const [file, setFile] = useState<File | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [billForm, setBillForm] = useState({ period_start: "", period_end: "", consumption_kwh: "", amount_inr: "" });
  const bills = useResource<BillsResponse>("/api/bills");
  const uploads = useResource<UploadResponse>("/api/ingestion/uploads");

  useEffect(() => setMeterId("user"), [setMeterId]);

  async function uploadFile(event: FormEvent) {
    event.preventDefault();
    if (!file) return;
    setError(null);
    setMessage(null);
    setBusy(true);
    try {
      const body = new FormData();
      body.append("file", file);
      const result = await api<{ valid_observed_days: number; forecasting_eligible: boolean; minimum_valid_observed_days: number }>("/api/ingestion/upload-csv", { method: "POST", body });
      setMessage(`Uploaded successfully. ${result.valid_observed_days} valid observed days found${result.forecasting_eligible ? " — ML forecasting is available." : ` — add ${result.minimum_valid_observed_days}+ days to unlock ML forecasting.`}`);
      setFile(null);
      uploads.setData(await api<UploadResponse>("/api/ingestion/uploads"));
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function addBill(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    setBusy(true);
    try {
      await api<Bill>("/api/bills", {
        method: "POST",
        body: JSON.stringify({
          period_start: billForm.period_start,
          period_end: billForm.period_end,
          consumption_kwh: Number(billForm.consumption_kwh),
          amount_inr: billForm.amount_inr ? Number(billForm.amount_inr) : null,
        }),
      });
      setBillForm({ period_start: "", period_end: "", consumption_kwh: "", amount_inr: "" });
      bills.setData(await api<BillsResponse>("/api/bills"));
      setMessage("Monthly bill saved to this workspace.");
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function removeBill(id: number) {
    try {
      await api(`/api/bills/${id}`, { method: "DELETE" });
      bills.setData(await api<BillsResponse>("/api/bills"));
    } catch (reason) {
      setError(errorMessage(reason));
    }
  }

  async function removeUpload(id: number) {
    try {
      await api(`/api/ingestion/uploads/${id}`, { method: "DELETE" });
      uploads.setData(await api<UploadResponse>("/api/ingestion/uploads"));
    } catch (reason) {
      setError(errorMessage(reason));
    }
  }

  return (
    <>
      <PageHeader eyebrow="PERSONAL DATA" title="Data ingestion" description="Upload daily CSV observations or track monthly bills. Your data is isolated to this anonymous workspace." />
      {error && <ErrorBanner message={error} />}
      {message && <div className="success-banner">{message}</div>}
      <div className="ingestion-grid">
        <Card>
          <div className="card-heading"><div><h2>Upload daily consumption CSV</h2><p>CSV needs a date or timestamp and a consumption_kwh, kWh, or t_kWh column.</p></div><FileUp size={19} /></div>
          <form onSubmit={uploadFile} className="form-stack">
            <label
              className="file-drop"
              onDragOver={(event) => event.preventDefault()}
              onDrop={(event) => {
                event.preventDefault();
                setFile(event.dataTransfer.files[0] || null);
              }}
            >
              <FileUp size={22} />
              <span>{file ? file.name : "Drop a CSV here or browse files"}</span>
              <small>Timestamp + consumption_kwh · daily observations · up to 10 MB</small>
              <input type="file" accept=".csv,text/csv" onChange={(event) => setFile(event.target.files?.[0] || null)} />
            </label>
            <div className="notice-box"><b>Forecasting eligibility</b><span>15+ valid chronological observed days are required. Cumulative meter readings are not accepted as daily consumption.</span></div>
            <button type="submit" className="button button-primary" disabled={!file || busy}>{busy ? "Uploading…" : "Upload CSV"}</button>
          </form>
          {uploads.error && <ErrorBanner message={uploads.error} />}
          {!!uploads.data?.uploads.length && <div className="list-block"><h3>Your uploads</h3>{uploads.data.uploads.map((upload) => (
            <div className="data-list-row" key={upload.id}><span className="list-symbol"><FileUp size={16} /></span><span className="row-main"><b>{upload.filename}</b><small>{upload.valid_days} valid days · {upload.start_date || "—"} to {upload.end_date || "—"}</small></span><button className="icon-button danger" title="Delete upload" onClick={() => removeUpload(upload.id)}><Trash2 size={16} /></button></div>
          ))}</div>}
        </Card>
        <Card>
          <div className="card-heading"><div><h2>Add a monthly bill</h2><p>Bill records are tracked separately and don’t unlock daily ML forecasting.</p></div><Plus size={19} /></div>
          <form onSubmit={addBill} className="form-stack two-column-form">
            <label>Period start<input type="date" required value={billForm.period_start} onChange={(event) => setBillForm({ ...billForm, period_start: event.target.value })} /></label>
            <label>Period end<input type="date" required value={billForm.period_end} onChange={(event) => setBillForm({ ...billForm, period_end: event.target.value })} /></label>
            <label>Consumption (kWh)<input type="number" min="0" step="any" required value={billForm.consumption_kwh} onChange={(event) => setBillForm({ ...billForm, consumption_kwh: event.target.value })} placeholder="e.g. 185" /></label>
            <label>Amount (₹), optional<input type="number" min="0" step="any" value={billForm.amount_inr} onChange={(event) => setBillForm({ ...billForm, amount_inr: event.target.value })} placeholder="e.g. 920" /></label>
            <button type="submit" className="button button-primary" disabled={busy}>Save bill</button>
          </form>
          {bills.error && <ErrorBanner message={bills.error} />}
          <div className="list-block"><h3>Bill history</h3>{bills.data?.bills.length ? bills.data.bills.map((bill) => (
            <div className="data-list-row" key={bill.id}><span className="list-symbol bill-symbol">₹</span><span className="row-main"><b>{bill.period_start} — {bill.period_end}</b><small>{bill.consumption_kwh} kWh{bill.amount_inr == null ? "" : ` · ₹${bill.amount_inr.toLocaleString("en-IN")}`}</small></span><button className="icon-button danger" title="Delete bill" onClick={() => removeBill(bill.id)}><Trash2 size={16} /></button></div>
          )) : <p className="quiet-text">No monthly bills yet.</p>}</div>
        </Card>
      </div>
    </>
  );
}
