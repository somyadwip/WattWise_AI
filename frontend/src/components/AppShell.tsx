import {
  Activity,
  BarChart3,
  BookOpen,
  FileUp,
  Gauge,
  LayoutDashboard,
  Menu,
  Settings2,
  ShieldAlert,
  Sparkles,
  X,
  Zap,
} from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";
import { useState } from "react";
import { useSource } from "../context/SourceContext";
import { getWorkspaceId, type MeterId } from "../lib/api";

const groups = [
  {
    title: "Overview",
    links: [
      { to: "/", label: "Dashboard", icon: LayoutDashboard },
      { to: "/analytics", label: "Analytics & statistics", icon: BarChart3 },
    ],
  },
  {
    title: "AI Models",
    links: [
      { to: "/forecast", label: "Forecasting", icon: Activity },
      { to: "/anomalies", label: "Anomaly detection", icon: ShieldAlert },
    ],
  },
  {
    title: "Personal Workspace",
    links: [
      { to: "/ingestion", label: "Data ingestion", icon: FileUp },
      { to: "/simulator", label: "Savings simulator", icon: Sparkles },
      { to: "/profile", label: "Profile & tariff", icon: Settings2 },
    ],
  },
  {
    title: "Report",
    links: [{ to: "/reports", label: "Academic report", icon: BookOpen }],
  },
];

const sources: { id: MeterId; label: string }[] = [
  { id: "MH01", label: "MH01 Mathura" },
  { id: "BR02", label: "BR02 Bareilly" },
  { id: "user", label: "My Data" },
];

function SourceSwitcher() {
  const { meterId, setMeterId } = useSource();
  return (
    <div className="source-switcher" role="group" aria-label="Data source">
      {sources.map((source) => (
        <button
          key={source.id}
          type="button"
          className={meterId === source.id ? "selected" : ""}
          aria-pressed={meterId === source.id}
          onClick={() => setMeterId(source.id)}
        >
          {source.label}
        </button>
      ))}
    </div>
  );
}

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const workspaceId = getWorkspaceId();
  return (
    <>
      <div className="brand">
        <div className="brand-mark"><Zap size={20} fill="currentColor" /></div>
        <div><strong>WattWise<span>AI</span></strong><small>Energy intelligence</small></div>
      </div>
      <nav className="sidebar-nav" aria-label="Main navigation">
        {groups.map((group) => (
          <div className="nav-group" key={group.title}>
            <p>{group.title}</p>
            {group.links.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === "/"}
                onClick={onNavigate}
                className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
              >
                <Icon size={17} strokeWidth={1.8} /><span>{label}</span>
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
      <div className="sidebar-bottom">
        <div className="privacy-note">
          <Gauge size={16} />
          <span>Anonymous workspace<br /><small>Data isolated by workspace ID</small></span>
        </div>
        <div className="workspace-id">ID · {workspaceId.slice(0, 8)}</div>
      </div>
    </>
  );
}

export function AppShell() {
  const [drawer, setDrawer] = useState(false);
  return (
    <div className="app-shell">
      <aside className="sidebar"><SidebarContent /></aside>
      {drawer && <button className="mobile-backdrop" onClick={() => setDrawer(false)} aria-label="Close navigation" />}
      <aside className={`mobile-sidebar${drawer ? " open" : ""}`} aria-label="Mobile navigation">
        <button className="icon-button drawer-close" onClick={() => setDrawer(false)} aria-label="Close menu"><X size={20} /></button>
        <SidebarContent onNavigate={() => setDrawer(false)} />
      </aside>
      <main className="main-panel">
        <header className="topbar">
          <button className="icon-button menu-button" onClick={() => setDrawer(true)} aria-label="Open navigation"><Menu size={21} /></button>
          <div className="topbar-brand"><span className="brand-mark"><Zap size={17} fill="currentColor" /></span><b>WattWise<span>AI</span></b></div>
          <div className="topbar-source"><small>DATA SOURCE</small><SourceSwitcher /></div>
          <div className="topbar-workspace"><span className="workspace-pulse" />Anonymous workspace</div>
        </header>
        <div className="page-content"><Outlet /></div>
        <footer className="app-footer"><span>WattWise AI · Energy intelligence</span><span>CEEW historical research · Not live utility telemetry</span></footer>
      </main>
    </div>
  );
}
