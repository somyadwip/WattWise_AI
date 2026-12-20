import { Download, Expand, FileText, X } from "lucide-react";
import { useEffect, useState } from "react";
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
  const [selectedFigure, setSelectedFigure] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedFigure) return;
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape") setSelectedFigure(null);
    }
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [selectedFigure]);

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
      <PageHeader eyebrow="RESEARCH & TRANSPARENCY" title="Academic report & figures" description="Exploratory analysis and transparent model evaluation of historical feeder data." actions={<button className="button button-secondary" onClick={() => void download()} disabled={!data}><Download size={16} /> Download report</button>} />
      {error && <ErrorBanner message={error} />}
      {loading && <Loading label="Loading the persisted report" />}
      {data && (
        <>
          <div className="source-banner hero-banner">
            <div className="hero-heading">
              <div className="hero-copy"><small className="hero-kicker">RESEARCH PROVENANCE</small><strong>{data.source}</strong><span>Historical research data · not live utility telemetry</span></div>
              <span className="hero-badge">{data.figures.length} EDA figures</span>
            </div>
          </div>
          <section className="stats-section"><div className="section-title"><div><h2>Exploratory data analysis</h2><p>Static Stage 3 figures from the historical feeder datasets.</p></div></div>
            <div className="figure-grid">{data.figures.map((figure) => (
              <Card className="figure-card" key={figure}><button type="button" className="figure-link" onClick={() => setSelectedFigure(figure)} aria-label={`Expand ${figure}`}><img src={apiUrl(`/reports/figures/${encodeURIComponent(figure)}`)} alt={figure.replace(/[_-]/g, " ").replace(/\.png$/i, "")} loading="lazy" /><span><b>{figure.replace(/[_-]/g, " ").replace(/\.png$/i, "")}</b><Expand size={15} /></span></button></Card>
            ))}</div>
          </section>
          <Card className="markdown-card"><div className="card-heading"><div><h2><FileText size={18} /> Stage 5 ML report</h2><p>Persisted report output</p></div></div><pre>{data.report}</pre></Card>
        </>
      )}
      {selectedFigure && (
        <div className="figure-lightbox" role="presentation" onClick={() => setSelectedFigure(null)}>
          <div className="lightbox-panel" role="dialog" aria-modal="true" aria-label={selectedFigure} onClick={(event) => event.stopPropagation()}>
            <button type="button" className="lightbox-close" onClick={() => setSelectedFigure(null)} aria-label="Close figure preview"><X size={20} /></button>
            <img src={apiUrl(`/reports/figures/${encodeURIComponent(selectedFigure)}`)} alt={selectedFigure.replace(/[_-]/g, " ").replace(/\.png$/i, "")} />
            <p>{selectedFigure.replace(/[_-]/g, " ").replace(/\.png$/i, "")}</p>
          </div>
        </div>
      )}
    </>
  );
}
