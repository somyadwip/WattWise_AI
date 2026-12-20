import {
  Activity, BarChart3, BookOpen, ChevronDown, CircleUserRound, FileUp, Gauge,
  LayoutDashboard, LogOut, Menu, Settings2, ShieldAlert, Sparkles, X, Zap,
} from "lucide-react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useState } from "react";
import { useAuth } from "../context/AuthContext";
import { useSource } from "../context/SourceContext";
import type { MeterId } from "../lib/api";

const groups = [
  {
    title: "Workspace",
    links: [
      { to: "/", label: "Dashboard", icon: LayoutDashboard },
      { to: "/analytics", label: "Analytics & statistics", icon: BarChart3 },
    ],
  },
  {
    title: "Intelligence",
    links: [
      { to: "/forecast", label: "Forecasting", icon: Activity },
      { to: "/anomalies", label: "Anomaly detection", icon: ShieldAlert },
      { to: "/simulator", label: "Savings simulator", icon: Sparkles },
    ],
  },
  {
    title: "My energy",
    links: [
      { to: "/ingestion", label: "Data ingestion", icon: FileUp },
      { to: "/reports", label: "Academic report", icon: BookOpen },
      { to: "/profile", label: "Profile & tariff", icon: Settings2 },
    ],
  },
];

export function AppShell() {
  const { user, logout } = useAuth();
  const { meterId, setMeterId } = useSource();
  const [drawer, setDrawer] = useState(false);
  const navigate = useNavigate();

  function signOut() {
    logout();
    navigate("/login");
  }

  const sidebar = (sourceSelectId: string) => (
    <>
      <div className="brand">
        <div className="brand-mark"><Zap size={20} fill="currentColor" /></div>
        <div><strong>WattWise<span>AI</span></strong><small>Energy intelligence</small></div>
      </div>
      <label className="source-select-label" htmlFor={sourceSelectId}>DATA SOURCE</label>
      <div className="select-wrap">
        <select id={sourceSelectId} value={meterId} onChange={(event) => setMeterId(event.target.value as MeterId)}>
          <option value="MH01">MH01 · Mathura (Peri-Urban)</option>
          <option value="BR02">BR02 · Bareilly (Urban Municipal)</option>
          <option value="user">My Data (user)</option>
        </select>
        <ChevronDown size={15} />
      </div>
      {groups.map((group) => (
        <div className="nav-group" key={group.title}>
          <p>{group.title}</p>
          {group.links.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === "/"} onClick={() => setDrawer(false)} className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
              <Icon size={17} strokeWidth={1.8} /><span>{label}</span>
            </NavLink>
          ))}
        </div>
      ))}
      <div className="sidebar-bottom">
        <div className="privacy-note"><Gauge size={16} /><span>Private by design<br /><small>Your data stays yours</small></span></div>
        <div className="account-row">
          <div className="avatar">{user?.email.slice(0, 1).toUpperCase() || "U"}</div>
          <span className="account-email">{user?.email}</span>
          <button className="icon-button" aria-label="Sign out" onClick={signOut}><LogOut size={16} /></button>
        </div>
      </div>
    </>
  );

  return (
    <div className="app-shell">
      <aside className="sidebar">{sidebar("source-select-desktop")}</aside>
      {drawer && <div className="mobile-backdrop" onClick={() => setDrawer(false)} />}
      <aside className={`mobile-sidebar${drawer ? " open" : ""}`}>
        <button className="icon-button drawer-close" onClick={() => setDrawer(false)} aria-label="Close menu"><X size={20} /></button>
        {sidebar("source-select-mobile")}
      </aside>
      <main className="main-panel">
        <div className="mobile-topbar">
          <button className="icon-button" onClick={() => setDrawer(true)} aria-label="Open navigation"><Menu size={21} /></button>
          <span><Zap size={17} /> WattWise AI</span>
          <CircleUserRound size={20} />
        </div>
        <div className="page-content"><Outlet /></div>
        <footer className="app-footer"><span>WattWise AI · Phase 3</span><span>Historical research data · Not utility telemetry</span></footer>
      </main>
    </div>
  );
}
