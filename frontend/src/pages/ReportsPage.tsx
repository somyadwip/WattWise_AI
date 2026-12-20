import { Download, Expand, FileText, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Card, ErrorBanner, Loading, PageHeader, useResource } from "../components/ui";
import { apiUrl } from "../lib/api";
import { useSource } from "../context/SourceContext";

interface ReportResponse {
  status: string;
  report: string;
  figures: string[];
  source: string;
}

export default function ReportsPage() {
  const { meterId, setMeterId } = useSource();
  const { data, error, loading } = useResource<ReportResponse>(
    meterId === "user" ? null : "/api/reports/ml",
  );
  const [selectedFigure, setSelectedFigure] = useState<string | null>(null);
  const figures = useMemo(() => {
    if (!data || meterId === "user") return [];
    const activeMeter = meterId.toUpperCase();
    const otherMeter = meterId === "MH01" ? "BR02" : "MH01";
    return data.figures.filter((figure) => {
      const filename = figure.toUpperCase();
      return filename.includes(activeMeter) || !filename.includes(otherMeter);
    });
  }, [data, meterId]);

  useEffect(() => {
    setSelectedFigure(null);
  }, [meterId]);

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
      <PageHeader
        eyebrow="RESEARCH & TRANSPARENCY"
        title="Academic report & figures"
        description={meterId === "user"
          ? "Select a historical feeder to view its academic report and figures."
          : "Exploratory analysis and transparent model evaluation of historical feeder data."}
        actions={meterId === "user" ? undefined : (
          <button className="button button-secondary" onClick={() => void download()} disabled={!data}>
            <Download size={16} /> Download report
          </button>
        )}
      />
      {meterId === "user" ? (
        <Card className="academic-empty-state">
          <div className="empty-icon"><FileText size={22} /></div>
          <p className="eyebrow">HISTORICAL RESEARCH</p>
          <h2>This report covers the CEEW 2019–2021 historical study</h2>
          <p>The Academic Report includes feeder figures and model results for MH01 Mathura and BR02 Bareilly. My Data is a separate workspace, so historical reports and feeder figures are not shown here.</p>
          <div className="source-quick-actions">
            <button type="button" className="button button-secondary" onClick={() => setMeterId("MH01")}>MH01 Mathura</button>
            <button type="button" className="button button-secondary" onClick={() => setMeterId("BR02")}>BR02 Bareilly</button>
          </div>
        </Card>
      ) : (
        <>
          {error && <ErrorBanner message={error} />}
          {loading && <Loading label="Loading the persisted report" />}
          {data && (
            <>
              <div className="source-banner hero-banner">
                <div className="hero-heading">
                  <div className="hero-copy"><small className="hero-kicker">RESEARCH PROVENANCE</small><strong>{data.source}</strong><span>Historical research data · not live utility telemetry</span></div>
                  <span className="hero-badge">{figures.length} EDA figures</span>
                </div>
              </div>
              <section className="stats-section">
                <div className="section-title"><div><h2>Exploratory data analysis</h2><p>Static figures from the historical feeder datasets.</p></div></div>
                <span className="figure-source-badge">
                  {meterId === "MH01" ? "Showing MH01 · Mathura figures" : "Showing BR02 · Bareilly figures"}
                </span>
                {figures.length > 0 ? (
                  <div className="figure-grid">{figures.map((figure) => (
                    <Card className="figure-card" key={figure}><button type="button" className="figure-link" onClick={() => setSelectedFigure(figure)} aria-label={`Expand ${figure}`}><img src={apiUrl(`/reports/figures/${encodeURIComponent(figure)}`)} alt={figure.replace(/[_-]/g, " ").replace(/\.png$/i, "")} loading="lazy" /><span><b>{figure.replace(/[_-]/g, " ").replace(/\.png$/i, "")}</b><Expand size={15} /></span></button></Card>
                  ))}</div>
                ) : <p className="quiet-text">No figures are available for this feeder.</p>}
              </section>
              <Card className="markdown-card"><div className="card-heading"><div><h2><FileText size={18} /> Machine learning report</h2><p>Persisted report output</p></div></div><pre>{data.report}</pre></Card>
            </>
          )}
        </>
      )}
      {selectedFigure && meterId !== "user" && figures.includes(selectedFigure) && (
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
