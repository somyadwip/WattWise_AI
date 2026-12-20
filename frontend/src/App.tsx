import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { Loading } from "./components/ui";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { SourceProvider } from "./context/SourceContext";

const AuthPage = lazy(() => import("./pages/AuthPage"));
const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const AnalyticsPage = lazy(() => import("./pages/AnalyticsPage"));
const ForecastPage = lazy(() => import("./pages/ForecastPage"));
const AnomaliesPage = lazy(() => import("./pages/AnomaliesPage"));
const IngestionPage = lazy(() => import("./pages/IngestionPage"));
const SimulatorPage = lazy(() => import("./pages/SimulatorPage"));
const ReportsPage = lazy(() => import("./pages/ReportsPage"));
const ProfilePage = lazy(() => import("./pages/ProfilePage"));

function ProtectedRoute() {
  const { user, ready } = useAuth();
  const location = useLocation();
  if (!ready) return <Loading label="Checking your secure session" />;
  return user ? <Outlet /> : <Navigate to={`/login?next=${encodeURIComponent(location.pathname)}`} replace />;
}

function AppRoutes() {
  const { user, ready } = useAuth();
  if (!ready) return <Loading label="Preparing WattWise AI" />;
  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route path="/login" element={user ? <Navigate to="/" replace /> : <AuthPage />} />
        <Route path="/register" element={user ? <Navigate to="/" replace /> : <AuthPage register />} />
        <Route element={<ProtectedRoute />}>
          <Route element={<AppShell />}>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/analytics" element={<AnalyticsPage />} />
            <Route path="/forecast" element={<ForecastPage />} />
            <Route path="/anomalies" element={<AnomaliesPage />} />
            <Route path="/ingestion" element={<IngestionPage />} />
            <Route path="/simulator" element={<SimulatorPage />} />
            <Route path="/reports" element={<ReportsPage />} />
            <Route path="/profile" element={<ProfilePage />} />
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <SourceProvider>
          <AppRoutes />
        </SourceProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}
