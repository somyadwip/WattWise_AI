import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { Loading } from "./components/ui";
import { SourceProvider } from "./context/SourceContext";

const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const AnalyticsPage = lazy(() => import("./pages/AnalyticsPage"));
const ForecastPage = lazy(() => import("./pages/ForecastPage"));
const AnomaliesPage = lazy(() => import("./pages/AnomaliesPage"));
const IngestionPage = lazy(() => import("./pages/IngestionPage"));
const SimulatorPage = lazy(() => import("./pages/SimulatorPage"));
const ReportsPage = lazy(() => import("./pages/ReportsPage"));
const ProfilePage = lazy(() => import("./pages/ProfilePage"));

function AppRoutes() {
  return (
    <Suspense fallback={<Loading />}>
      <Routes>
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
       <Route path="/login" element={<Navigate to="/" replace />} />
       <Route path="/register" element={<Navigate to="/" replace />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <SourceProvider>
        <AppRoutes />
      </SourceProvider>
    </BrowserRouter>
  );
}
