import clsx from "clsx";
import { Loader2 } from "lucide-react";
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from "react";
import { useTranslation } from "react-i18next";

export function Card({ className, children, ...rest }: { className?: string; children?: ReactNode } & React.HTMLAttributes<HTMLDivElement>) {
  return <div className={clsx("panel p-5", className)} {...rest}>{children}</div>;
}

export function Button({ variant = "primary", className, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" | "ghost" }) {
  const styles = {
    primary: "btn-grad",
    secondary: "surface hover-bg",
    danger: "bg-red-700 text-white hover:bg-red-800",
    ghost: "hover-bg",
  }[variant];
  return (
    <button
      className={clsx("inline-flex min-h-10 items-center justify-center gap-2 rounded-full px-4 text-sm font-semibold transition md:min-h-10 disabled:opacity-50", styles, className)}
      {...rest}
    />
  );
}

const field = "min-h-10 w-full rounded-xl border px-3 text-sm bg-[var(--surface-2)] border-[var(--border)] md:min-h-10";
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
    <div role="alert" className="rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200">
      {offline ? t("common.offlineError") : msg}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded-[18px] border border-dashed p-6 text-center text-sm muted" style={{ borderColor: "var(--border-strong)" }}>{children}</div>;
}

export function PageHeader({ title, actions }: { title: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-2">
      <h1 className="font-[family-name:var(--font-num)] text-5xl font-black uppercase leading-[.9] tracking-[-0.005em] sm:text-6xl">{title}</h1>
      <div className="flex items-center gap-2">{actions}</div>
    </div>
  );
}

export function Segmented<T extends string>({ value, options, onChange, label }: {
  value: T; options: { value: T; label: string }[]; onChange: (v: T) => void; label: string;
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex w-max max-w-none rounded-full p-1" style={{ background: "var(--surface-2)" }}>
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={o.value === value} onClick={() => onChange(o.value)}
          className={clsx("min-h-9 whitespace-nowrap rounded-full px-3.5 text-sm font-semibold md:min-h-9", o.value === value ? "btn-grad" : "hover-bg")}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** Platzhalter beim Laden (Schimmer statt Drehkreis). */
export function SkeletonBlock({ lines = 3 }: { lines?: number }) {
  const { t } = useTranslation();
  return (
    <div role="status" aria-label={t("common.loading")} className="mt-auto space-y-2 py-1">
      {Array.from({ length: lines }, (_, i) => <div key={i} className="skeleton h-3 rounded" style={{ width: `${[85, 60, 72][i % 3]}%` }} />)}
      <span className="sr-only">{t("common.loading")}</span>
    </div>
  );
}
