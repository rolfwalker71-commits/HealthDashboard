import { lazy } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Layout, MorePage } from "./components/Layout";
import { Spinner } from "./components/ui";
import { useAuth } from "./lib/auth";
import { AcceptInvitationPage, LoginPage, ResetPasswordPage } from "./pages/AuthPages";
import { DashboardPage } from "./pages/DashboardPage";
import { HealthDetailPage, HealthListPage } from "./pages/HealthPage";
import { SettingsPage } from "./pages/SettingsPage";

// Schwere Seiten (Karte, Analysen) werden erst bei Bedarf geladen.
const ActivitiesPage = lazy(() => import("./pages/ActivitiesPage").then((m) => ({ default: m.ActivitiesPage })));
const AnalysisPage = lazy(() => import("./pages/AnalysisPage").then((m) => ({ default: m.AnalysisPage })));
const SleepPage = lazy(() => import("./pages/SleepPage").then((m) => ({ default: m.SleepPage })));
const SleepNightPage = lazy(() => import("./pages/SleepPage").then((m) => ({ default: m.SleepNightPage })));
const WorkoutDetailPage = lazy(() => import("./pages/WorkoutPages").then((m) => ({ default: m.WorkoutDetailPage })));
const ComparePage = lazy(() => import("./pages/WorkoutPages").then((m) => ({ default: m.ComparePage })));
const ReportsPage = lazy(() => import("./pages/ReportsPage").then((m) => ({ default: m.ReportsPage })));
const ReportDetailPage = lazy(() => import("./pages/ReportsPage").then((m) => ({ default: m.ReportDetailPage })));
const NotificationsPage = lazy(() => import("./pages/NotificationsPage").then((m) => ({ default: m.NotificationsPage })));
const GoalsPage = lazy(() => import("./pages/GoalsPage").then((m) => ({ default: m.GoalsPage })));
const FamilyPage = lazy(() => import("./pages/FamilyPage").then((m) => ({ default: m.FamilyPage })));
const AssistantPage = lazy(() => import("./pages/AssistantPage").then((m) => ({ default: m.AssistantPage })));

function Protected({ children }: { children: React.ReactNode }) {
  const { user, ready } = useAuth();
  const loc = useLocation();
  if (!ready) return <Spinner />;
  return user ? <>{children}</> : <Navigate to="/login" replace state={{ from: loc.pathname }} />;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/einladung" element={<AcceptInvitationPage />} />
      <Route path="/passwort-zuruecksetzen" element={<ResetPasswordPage />} />
      <Route element={<Protected><Layout /></Protected>}>
        <Route index element={<DashboardPage />} />
        <Route path="gesundheit" element={<HealthListPage />} />
        <Route path="gesundheit/schlaf" element={<SleepPage />} />
        <Route path="gesundheit/schlaf/:day" element={<SleepNightPage />} />
        <Route path="gesundheit/:type" element={<HealthDetailPage />} />
        <Route path="aktivitaeten" element={<ActivitiesPage />} />
        <Route path="aktivitaeten/vergleich" element={<ComparePage />} />
        <Route path="aktivitaeten/:id" element={<WorkoutDetailPage />} />
        <Route path="analysen" element={<AnalysisPage />} />
        <Route path="assistent" element={<AssistantPage />} />
        <Route path="berichte" element={<ReportsPage />} />
        <Route path="berichte/:id" element={<ReportDetailPage />} />
        <Route path="benachrichtigungen" element={<NotificationsPage />} />
        <Route path="familie" element={<FamilyPage />} />
        <Route path="ziele" element={<GoalsPage />} />
        <Route path="einstellungen" element={<SettingsPage />} />
        <Route path="mehr" element={<MorePage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
