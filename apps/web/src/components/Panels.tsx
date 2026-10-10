import { ArrowLeft, X } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { useTranslation } from "react-i18next";
import { useLocation } from "react-router-dom";

/** Was das Fly-in gerade zeigt. «coach» trägt nur Kennungen als Kontext, nie Werte. */
export type PanelState =
  | { kind: "metric"; type: string }
  | { kind: "group"; group: string }
  | { kind: "term"; term: string }
  | { kind: "coach"; context?: CoachContext; prompt?: string; nonce?: number };
export interface CoachContext { metric?: string; group?: string; screen?: string }

interface Api {
  current: PanelState | null;
  depth: number;
  open: (p: PanelState) => void;
  openMetric: (type: string) => void;
  openGroup: (group: string) => void;
  openTerm: (term: string) => void;
  openCoach: (context?: CoachContext, prompt?: string) => void;
  back: () => void;
  close: () => void;
}
const Ctx = createContext<Api | null>(null);

export function usePanels(): Api {
  const v = useContext(Ctx);
  if (!v) throw new Error("usePanels braucht PanelProvider");
  return v;
}

export function PanelProvider({ children }: { children: ReactNode }) {
  const [stack, setStack] = useState<PanelState[]>([]);
  const { pathname } = useLocation();
  const open = useCallback((p: PanelState) => setStack((s) => [...s, p]), []);
  const api = useMemo<Api>(() => ({
    current: stack[stack.length - 1] ?? null,
    depth: stack.length,
    open,
    openMetric: (type) => open({ kind: "metric", type }),
    openGroup: (group) => open({ kind: "group", group }),
    openTerm: (term) => open({ kind: "term", term }),
    openCoach: (context, prompt) => open({ kind: "coach", context, prompt, nonce: Date.now() }),
    back: () => setStack((s) => s.slice(0, -1)),
    close: () => setStack([]),
  }), [stack, open]);
  useEffect(() => { setStack([]); }, [pathname]); // Seitenwechsel schliesst das Fly-in
  return <Ctx.Provider value={api}>{children}</Ctx.Provider>;
}

const FOCUSABLE = 'a[href],button:not([disabled]),textarea,input,select,[tabindex]:not([tabindex="-1"])';

/** Fly-in von rechts: Esc oder Klick daneben schliesst, Fokus bleibt im Panel und kehrt zurück. */
/** Dauer der Ein- und Ausfahrt in Millisekunden (muss zu den Animationen in index.css passen). */
export const PANEL_MS = 260;

export function SidePanel({ title, eyebrow, accent, onClose, onBack, children, footer, wide = false, closing = false, onExited }: {
  title: string; eyebrow?: string; accent?: string; onClose: () => void; onBack?: () => void; children: ReactNode; footer?: ReactNode; wide?: boolean;
  /** Das Panel fährt gerade hinaus; nach der Animation wird `onExited` aufgerufen. */
  closing?: boolean; onExited?: () => void;
}) {
  const { t } = useTranslation();
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!closing) return;
    const reduce = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
    const id = window.setTimeout(() => onExited?.(), reduce ? 0 : PANEL_MS);
    return () => window.clearTimeout(id);
  }, [closing, onExited]);
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    ref.current?.querySelector<HTMLElement>("[data-autofocus]")?.focus({ preventScroll: true });
    if (!ref.current?.contains(document.activeElement)) ref.current?.focus({ preventScroll: true });
    return () => prev?.focus?.({ preventScroll: true });
  }, []);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.stopPropagation(); onClose(); return; }
      if (e.key !== "Tab" || !ref.current) return;
      const items = [...ref.current.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((x) => x.offsetParent !== null);
      if (items.length === 0) return;
      const first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  return createPortal(
    <div className={`fixed inset-0 z-50 ${closing ? "pointer-events-none" : ""}`} aria-hidden={closing || undefined}>
      <div className={`${closing ? "side-veil-out" : "side-veil"} absolute inset-0 bg-black/45`} onClick={onClose} aria-hidden />
      <div ref={ref} role="dialog" aria-modal="true" aria-label={title} tabIndex={-1}
        className={`${closing ? "side-panel-out" : "side-panel"} absolute inset-y-0 right-0 flex w-full flex-col outline-none ${wide ? "sm:w-[min(760px,100vw)]" : "sm:w-[min(620px,100vw)]"}`}
        style={{ background: "var(--surface)", color: "var(--text)", boxShadow: "-18px 0 48px -20px rgba(0,0,0,.55)" }}>
        <header className="flex items-start justify-between gap-3 px-5 pb-3 sm:px-7" style={{ paddingTop: "max(1.25rem, env(safe-area-inset-top))" }}>
          <div className="min-w-0">
            {onBack && (
              <button type="button" onClick={onBack} className="muted mb-1 inline-flex min-h-8 items-center gap-1 text-sm font-semibold hover:underline">
                <ArrowLeft className="size-4" aria-hidden />{t("panel.back")}
              </button>
            )}
            {eyebrow && <p className="text-xs font-bold uppercase tracking-[.12em]" style={{ color: accent ?? "var(--muted)" }}>{eyebrow}</p>}
            <h2 className="mt-1 text-2xl font-bold leading-tight text-balance">{title}</h2>
          </div>
          <button type="button" data-autofocus onClick={onClose} aria-label={t("common.close")}
            className="hover-bg grid size-11 shrink-0 place-items-center rounded-full border" style={{ borderColor: "var(--border)" }}>
            <X className="size-5" aria-hidden />
          </button>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 pb-6 sm:px-7">{children}</div>
        {footer && <footer className="safe-bottom border-t px-5 py-3 sm:px-7" style={{ borderColor: "var(--border)" }}>{footer}</footer>}
      </div>
    </div>,
    document.body,
  );
}
