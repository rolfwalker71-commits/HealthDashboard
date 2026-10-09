import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { HeartPulse } from "lucide-react";
import { Button, Card, ErrorBox, Input } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";

function Shell({ title, children }: { title: string; children: React.ReactNode }) {
  const { t } = useTranslation();
  return (
    <div className="safe-top safe-bottom flex min-h-full items-center justify-center p-4">
      <div className="w-full max-w-sm space-y-6">
        <div className="flex flex-col items-center gap-2 text-center">
          <HeartPulse className="size-10 text-brand-600" aria-hidden />
          <h1 className="text-2xl font-semibold">{title}</h1>
          <p className="muted text-sm">{t("auth.tagline")}</p>
        </div>
        <Card>{children}</Card>
      </div>
    </div>
  );
}

export function LoginPage() {
  const { t } = useTranslation();
  const { user, login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/" replace />;
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setError(null);
    try { await login(email.trim(), password); } catch (err) { setError(err); } finally { setBusy(false); }
  };
  return (
    <Shell title={t("auth.loginTitle")}>
      <form onSubmit={submit} className="space-y-4">
        <Input label={t("auth.email")} type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <Input label={t("auth.password")} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        {error ? <ErrorBox error={error} /> : null}
        <Button type="submit" className="w-full" disabled={busy}>{t("auth.login")}</Button>
        <p className="muted text-xs">{t("auth.inviteOnly")}</p>
      </form>
    </Shell>
  );
}

export function AcceptInvitationPage() {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const nav = useNavigate();
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const token = params.get("token") ?? "";
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setError(null);
    try { await api("/auth/accept-invitation", { body: { token, display_name: name, password }, auth: false }); nav("/login", { replace: true }); }
    catch (err) { setError(err); }
  };
  return (
    <Shell title={t("auth.inviteTitle")}>
      <form onSubmit={submit} className="space-y-4">
        <Input label={t("auth.displayName")} required value={name} onChange={(e) => setName(e.target.value)} />
        <Input label={t("auth.newPassword")} type="password" autoComplete="new-password" required minLength={12} value={password} onChange={(e) => setPassword(e.target.value)} />
        <p className="muted text-xs">{t("auth.passwordHint")}</p>
        {error ? <ErrorBox error={error} /> : null}
        <Button type="submit" className="w-full" disabled={!token}>{t("auth.createAccount")}</Button>
      </form>
    </Shell>
  );
}

export function ResetPasswordPage() {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const nav = useNavigate();
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setError(null);
    try { await api("/auth/password-reset/confirm", { body: { token: params.get("token") ?? "", new_password: password }, auth: false }); nav("/login", { replace: true }); }
    catch (err) { setError(err); }
  };
  return (
    <Shell title={t("auth.resetTitle")}>
      <form onSubmit={submit} className="space-y-4">
        <Input label={t("auth.newPassword")} type="password" autoComplete="new-password" required minLength={12} value={password} onChange={(e) => setPassword(e.target.value)} />
        <p className="muted text-xs">{t("auth.passwordHint")}</p>
        {error ? <ErrorBox error={error} /> : null}
        <Button type="submit" className="w-full">{t("auth.setPassword")}</Button>
      </form>
    </Shell>
  );
}
