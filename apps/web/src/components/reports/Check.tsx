import type { InputHTMLAttributes, ReactNode } from "react";

/** Beschriftetes Kontrollkästchen mit ausreichend grosser Trefferfläche. */
export function Check({ label, hint, ...rest }: { label: ReactNode; hint?: ReactNode } & Omit<InputHTMLAttributes<HTMLInputElement>, "type">) {
  return (
    <label className="flex min-h-11 cursor-pointer items-start gap-3 py-1.5 text-sm">
      <input type="checkbox" className="mt-0.5 size-5 shrink-0 accent-[var(--accent)]" {...rest} />
      <span><span className="block">{label}</span>{hint && <span className="muted block text-xs">{hint}</span>}</span>
    </label>
  );
}
