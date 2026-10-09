import clsx from "clsx";
import { Loader2 } from "lucide-react";
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from "react";
import { useTranslation } from "react-i18next";

export function Card({ className, children, ...rest }: { className?: string; children: ReactNode } & React.HTMLAttributes<HTMLDivElement>) {
  return <div className={clsx("surface rounded-2xl p-4 shadow-sm", className)} {...rest}>{children}</div>;
}

export function Button({ variant = "primary", className, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" | "ghost" }) {
  const styles = {
    primary: "bg-brand-700 text-white hover:bg-brand-800 dark:bg-brand-600 dark:hover:bg-brand-500",
    secondary: "surface hover:bg-black/5 dark:hover:bg-white/5",
    danger: "bg-red-600 text-white hover:bg-red-700",
    ghost: "hover:bg-black/5 dark:hover:bg-white/10",
  }[variant];
  return (
    <button
      className={clsx("inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 text-sm font-medium transition disabled:opacity-50", styles, className)}
      {...rest}
    />
  );
}

const field = "min-h-11 w-full rounded-xl border px-3 text-base bg-[var(--surface)] border-[var(--border)]";
export function Input({ label, className, id, ...rest }: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  const fid = id ?? `f-${label.replace(/\W+/g, "-").toLowerCase()}`;
  return (
    <label htmlFor={fid} className="block space-y-1 text-sm">
      <span className="muted">{label}</span>
      <input id={fid} className={clsx(field, className)} {...rest} />
    </label>
  );
}

export function Select({ label, children, className, ...rest }: SelectHTMLAttributes<HTMLSelectElement> & { label?: string }) {
  const el = <select className={clsx(field, "pr-8", className)} aria-label={label} {...rest}>{children}</select>;
  return label ? (
    <label className="block space-y-1 text-sm"><span className="muted">{label}</span>{el}</label>
  ) : el;
}

export function Spinner({ label }: { label?: string }) {
  const { t } = useTranslation();
  return (
    <div role="status" className="flex items-center justify-center gap-2 p-6 text-sm muted">
      <Loader2 className="size-4 animate-spin" aria-hidden /> {label ?? t("common.loading")}
    </div>
  );
}

export function ErrorBox({ error }: { error: unknown }) {
  const { t } = useTranslation();
  const msg = error instanceof Error ? error.message : String(error);
  const offline = typeof navigator !== "undefined" && !navigator.onLine;
  return (
    <div role="alert" className="rounded-xl border border-red-300 bg-red-50 p-3 text-sm text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200">
      {offline ? t("common.offlineError") : msg}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded-xl border border-dashed p-6 text-center text-sm muted" style={{ borderColor: "var(--border)" }}>{children}</div>;
}

export function PageHeader({ title, actions }: { title: string; actions?: ReactNode }) {
  return (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      <div className="flex items-center gap-2">{actions}</div>
    </div>
  );
}

export function Segmented<T extends string>({ value, options, onChange, label }: {
  value: T; options: { value: T; label: string }[]; onChange: (v: T) => void; label: string;
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-xl border p-0.5" style={{ borderColor: "var(--border)" }}>
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={o.value === value} onClick={() => onChange(o.value)}
          className={clsx("min-h-9 rounded-[10px] px-3 text-sm", o.value === value ? "bg-brand-700 text-white dark:bg-brand-600" : "hover:bg-black/5 dark:hover:bg-white/10")}>
          {o.label}
        </button>
      ))}
    </div>
  );
}
