import { AlertCircle, LoaderCircle, Zap } from "lucide-react";
import type { ReactNode } from "react";
import { useEffect, useState } from "react";
import { api, errorMessage, type MeterId } from "../lib/api";

export function useResource<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!path) {
      setLoading(false);
      setData(null);
      setError(null);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);
    api<T>(path)
      .then((result) => {
        if (active) setData(result);
      })
      .catch((reason: unknown) => {
        if (active) setError(errorMessage(reason));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [path]);

  return { data, error, loading, setData };
}

export function PageHeader({ eyebrow, title, description, actions }: {
  eyebrow?: string;
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <header className="page-header">
      <div>
        {eyebrow && <p className="eyebrow">{eyebrow}</p>}
        <h1>{title}</h1>
        {description && <p className="page-description">{description}</p>}
      </div>
      {actions && <div className="header-actions">{actions}</div>}
    </header>
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <section className={`card ${className}`}>{children}</section>;
}

export function Loading({ label = "Loading your energy data" }: { label?: string }) {
  return (
    <div className="loading-state" role="status">
      <LoaderCircle size={22} className="spin" />
      <span>{label}</span>
      <span className="loading-skeleton" aria-hidden="true" />
    </div>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="error-banner" role="alert">
      <AlertCircle size={18} />
      <span>{message}</span>
    </div>
  );
}

export function EmptyState({ reason, onUpload }: { reason?: string; onUpload?: () => void }) {
  return (
    <div className="empty-state">
      <div className="empty-icon"><Zap size={22} /></div>
      <h3>Let’s get your energy story started</h3>
      <p>{reason || "Add daily consumption data or monthly bills to see your personal insights."}</p>
      <div className="onboarding-steps">
        <span><b>Daily CSV</b> — upload 15+ chronological observed days to unlock ML forecasting.</span>
        <span><b>Monthly bills</b> — track billing history separately from daily forecast eligibility.</span>
      </div>
      {onUpload && <button className="button button-primary" onClick={onUpload}>Add my data</button>}
    </div>
  );
}

export function SourceBanner({ meterId, source, coverage }: {
  meterId: MeterId;
  source?: string;
  coverage?: Record<string, number | string> | null;
}) {
  if (meterId === "user") {
    return (
      <div className="source-banner personal">
        <span className="source-dot" />
        <div><strong>My Data (user)</strong><small>Authenticated account data only · private to your account</small></div>
      </div>
    );
  }
  const locality = meterId === "MH01"
    ? "Mathura (Peri-Urban)"
    : "Bareilly (Urban Municipal)";
  return (
    <div className="source-banner">
      <span className="source-dot" />
      <div className="source-copy">
        <strong>{locality}</strong>
        <small>{source || "CEEW Historical Study (2019–2021)"} · historical study, not live utility telemetry</small>
        {coverage && (
          <div className="coverage-line">
            {`Coverage: ${coverage.calendar_days} calendar days · ${coverage.observed_dates} observed dates · ${coverage.complete_observed_days} complete observed days · ${coverage.incomplete_observed_days} incomplete observed days · ${coverage.missing_calendar_days} missing calendar days`}
          </div>
        )}
      </div>
      <span className="provenance-badge">CEEW Historical Study (2019–2021)</span>
    </div>
  );
}

export function KpiCard({ label, value, note, icon }: {
  label: string;
  value: string;
  note?: string;
  icon?: ReactNode;
}) {
  return (
    <Card className="kpi-card">
      <div className="kpi-top"><span>{label}</span><span className="kpi-icon">{icon || <Zap size={18} />}</span></div>
      <strong>{value}</strong>
      {note && <small>{note}</small>}
    </Card>
  );
}

export function formatKwh(value: number | null | undefined): string {
  return value == null || !Number.isFinite(value)
    ? "—"
    : `${new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 }).format(value)} kWh`;
}
