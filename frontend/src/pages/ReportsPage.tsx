import { Download, ExternalLink, FileText } from "lucide-react";
import { Card, ErrorBanner, Loading, PageHeader, useResource } from "../components/ui";
import { apiUrl } from "../lib/api";

interface ReportResponse {
  status: string;
  report: string;
  figures: string[];
  source: string;
}

export default function ReportsPage() {
  const { data, error, loading } = useResource<ReportResponse>("/api/reports/ml");
  async function download() {
    if (!data) return;
    const blob = new Blob([data.report], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "WattWise_ML_REPORT.md";
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <>
      <PageHeader eyebrow="RESEARCH & TRANSPARENCY" title="Academic report & figures" description="Phase 1 exploratory figures and transparent from-scratch model evaluation." actions={<button className="button button-secondary" onClick={() => void download()} disabled={!data}><Download size={16} /> Download report</button>} />
      {error && <ErrorBanner message={error} />}
      {loading && <Loading label="Loading the persisted report" />}
      {data && (
        <>
          <div className="source-banner"><span className="source-dot" /><div><strong>{data.source}</strong><small>Research dataset provenance · not live utility telemetry</small></div><span className="provenance-badge">{data.figures.length} EDA figures</span></div>
          <section className="stats-section"><div className="section-title"><div><h2>Exploratory data analysis</h2><p>Static Stage 3 figures from the historical feeder datasets.</p></div></div>
            <div className="figure-grid">{data.figures.map((figure) => (
              <Card className="figure-card" key={figure}><a href={apiUrl(`/reports/figures/${encodeURIComponent(figure)}`)} target="_blank" rel="noreferrer" className="figure-link"><img src={apiUrl(`/reports/figures/${encodeURIComponent(figure)}`)} alt={figure.replace(/[_-]/g, " ").replace(/\.png$/i, "")} loading="lazy" /><span><b>{figure.replace(/[_-]/g, " ").replace(/\.png$/i, "")}</b><ExternalLink size={15} /></span></a></Card>
            ))}</div>
          </section>
          <Card className="markdown-card"><div className="card-heading"><div><h2><FileText size={18} /> Stage 5 ML report</h2><p>Persisted report output</p></div></div><pre>{data.report}</pre></Card>
        </>
      )}
    </>
  );
}
