import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Layout, MorePage } from "./components/Layout";
import { Spinner } from "./components/ui";
import { useAuth } from "./lib/auth";
import { AcceptInvitationPage, LoginPage, ResetPasswordPage } from "./pages/AuthPages";
import { DashboardPage } from "./pages/DashboardPage";
import { HealthDetailPage, HealthListPage } from "./pages/HealthPage";
import { Pending } from "./pages/Placeholder";
import { SettingsPage } from "./pages/SettingsPage";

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
        <Route path="gesundheit/:type" element={<HealthDetailPage />} />
        <Route path="aktivitaeten" element={<Pending titleKey="nav.activities" phase={4} />} />
        <Route path="analysen" element={<Pending titleKey="nav.analysis" phase={4} />} />
        <Route path="assistent" element={<Pending titleKey="nav.assistant" phase={5} />} />
        <Route path="berichte" element={<Pending titleKey="nav.reports" phase={5} />} />
        <Route path="einstellungen" element={<SettingsPage />} />
        <Route path="mehr" element={<MorePage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
