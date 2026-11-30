"use client";

import { AlertTriangle, Info, Loader2 } from "lucide-react";
import type { ReactNode } from "react";
import { ago, DATA_TYPE_LABEL, dt } from "@/lib/format";

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-xl font-semibold tracking-tight sm:text-2xl">{title}</h1>
        {subtitle && <p className="mt-1 max-w-3xl text-sm text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Card({ title, children, actions, className = "", pad = true }: {
  title?: ReactNode; children: ReactNode; actions?: ReactNode; className?: string; pad?: boolean;
}) {
  return (
    <section className={`rounded-xl border border-line bg-panel ${className}`}>
      {(title || actions) && (
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2.5">
          <h2 className="text-sm font-medium text-text">{title}</h2>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={pad ? "p-4" : ""}>{children}</div>
    </section>
  );
}

export function Stat({ label, value, sub, toneClass = "" }: { label: string; value: ReactNode; sub?: ReactNode; toneClass?: string }) {
  return (
    <div className="rounded-xl border border-line bg-panel px-4 py-3">
      <div className="text-xs uppercase tracking-wide text-faint">{label}</div>
      <div className={`num mt-1 text-lg font-semibold sm:text-xl ${toneClass}`}>{value}</div>
      {sub && <div className="mt-0.5 text-xs text-muted">{sub}</div>}
    </div>
  );
}

const BADGE: Record<string, string> = {
  up: "bg-up/10 text-up border-up/30", down: "bg-down/10 text-down border-down/30",
  warn: "bg-warn/10 text-warn border-warn/30", info: "bg-info/10 text-info border-info/30",
  muted: "bg-panel-2 text-muted border-line-strong", accent: "bg-accent/10 text-accent border-accent/30",
};

export function Badge({ children, kind = "muted", title }: { children: ReactNode; kind?: keyof typeof BADGE | string; title?: string }) {
  return (
    <span title={title} className={`inline-flex items-center gap-1 whitespace-nowrap rounded-md border px-1.5 py-0.5 text-[11px] font-medium ${BADGE[kind] ?? BADGE.muted}`}>
      {children}
    </span>
  );
}

export function Button({ children, onClick, kind = "default", disabled, type = "button", title, small }: {
  children: ReactNode; onClick?: () => void; kind?: "default" | "primary" | "danger" | "ghost"; disabled?: boolean;
  type?: "button" | "submit"; title?: string; small?: boolean;
}) {
  const styles = {
    default: "border-line-strong bg-panel-2 hover:bg-line text-text",
    primary: "border-accent bg-accent/90 hover:bg-accent text-white",
    danger: "border-down/50 bg-down/10 hover:bg-down/20 text-down",
    ghost: "border-transparent hover:bg-panel-2 text-muted hover:text-text",
  }[kind];
  return (
    <button type={type} title={title} disabled={disabled} onClick={onClick}
      className={`inline-flex items-center justify-center gap-1.5 rounded-md border font-medium transition disabled:cursor-not-allowed disabled:opacity-50 ${small ? "px-2 py-1 text-xs" : "px-3 py-1.5 text-sm"} ${styles}`}>
      {children}
    </button>
  );
}

export function Loading({ label = "Cargando..." }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 py-8 text-sm text-muted" role="status">
      <Loader2 className="h-4 w-4 animate-spin" /> {label}
    </div>
  );
}

export function ErrorBox({ error, onRetry }: { error: { message: string } | null; onRetry?: () => void }) {
  if (!error) return null;
  return (
    <div className="flex items-start gap-2 rounded-lg border border-down/40 bg-down/10 p-3 text-sm text-down" role="alert">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="flex-1">{error.message}</div>
      {onRetry && <Button small onClick={onRetry}>Reintentar</Button>}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded-lg border border-dashed border-line-strong p-6 text-center text-sm text-muted">{children}</div>;
}

export function Note({ children, kind = "info" }: { children: ReactNode; kind?: "info" | "warn" }) {
  return (
    <div className={`flex items-start gap-2 rounded-lg border p-3 text-xs leading-relaxed ${kind === "warn" ? "border-warn/30 bg-warn/5 text-warn" : "border-info/25 bg-info/5 text-[#a9d9f5]"}`}>
      {kind === "warn" ? <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" /> : <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />}
      <div>{children}</div>
    </div>
  );
}

/** Procedencia del dato: fuente, tipo (tiempo real / retrasado / historico) y hora de actualizacion. */
export function SourceTag({ source, asOf, type }: { source?: string | null; asOf?: string | null; type?: string | null }) {
  const kind = type === "realtime" ? "up" : type === "delayed" ? "warn" : "muted";
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5 text-[11px] text-faint">
      {type && <Badge kind={kind}>{DATA_TYPE_LABEL[type] ?? type}</Badge>}
      {source && <span>{source}</span>}
      {asOf && <span title={dt(asOf)}>· {asOf.length > 10 ? ago(asOf) : dt(asOf, false)}</span>}
    </span>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: string }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="mb-4 flex gap-1 overflow-x-auto border-b border-line" role="tablist">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}
          className={`whitespace-nowrap border-b-2 px-3 py-2 text-sm transition ${value === t.id ? "border-accent text-text" : "border-transparent text-muted hover:text-text"}`}>
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="flex flex-col gap-1 text-xs text-muted">
      <span>{label}</span>
      {children}
      {hint && <span className="text-[11px] text-faint">{hint}</span>}
    </label>
  );
}

export const SIGNAL_KIND: Record<string, string> = {
  posible_alcista: "up", posible_bajista: "down", esperar_confirmacion: "info", riesgo_elevado: "warn", info_insuficiente: "muted",
};
export const RISK_KIND: Record<string, string> = { bajo: "up", medio: "info", alto: "warn", muy_alto: "down", desconocido: "muted" };
