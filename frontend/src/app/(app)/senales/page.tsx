"use client";

import { ChevronDown, ChevronUp, RefreshCw } from "lucide-react";
import { useState } from "react";
import DataTable from "@/components/DataTable";
import { Badge, Button, Card, ErrorBox, Field, Loading, Note, PageHeader, RISK_KIND, SIGNAL_KIND, Stat, Tabs } from "@/components/ui";
import { apiSend, useApi } from "@/lib/api";
import { CLASS_LABEL, dt, pct, price } from "@/lib/format";

type Sig = { id: number; symbol: string; name: string; asset_class: string; as_of_date: string; generated_at: string; classification: string; label: string;
  score: number; risk_level: string; horizon_days: number; price_at_signal: number; reasons: string[]; contradictions: string[]; invalidation: string[];
  indicators: Record<string, unknown>; engine_version: string; evaluated_at: string | null; outcome_return: number | null; outcome_label: string | null };
type Perf = { classification: string; evaluated: number; hit_rate: number | null; avg_return: number; median_return: number };

export default function Senales() {
  const [tab, setTab] = useState<"actual" | "historial">("actual");
  const latest = useApi<{ signals: Sig[]; disclaimer: string }>("/api/signals/latest");
  const [filter, setFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const regen = async () => { setBusy(true); try { await apiSend("/api/signals/generate", "POST"); latest.reload(); } finally { setBusy(false); } };
  const list = (latest.data?.signals ?? []).filter((s) => !filter || s.classification === filter);
  const counts = (latest.data?.signals ?? []).reduce<Record<string, number>>((a, s) => ((a[s.classification] = (a[s.classification] ?? 0) + 1), a), {});
  return (
    <div className="flex flex-col gap-4">
      <PageHeader title="Motor de senales" subtitle="Sistema de apoyo a decisiones que combina tendencia, impulso, osciladores, volumen, volatilidad, anomalias, correlacion y contexto macro. Cada senal explica que la genero, que la contradice y que la invalidaria."
        actions={<Button onClick={regen} disabled={busy}><RefreshCw className={`h-4 w-4 ${busy ? "animate-spin" : ""}`} />Regenerar</Button>} />
      <Note kind="warn">{latest.data?.disclaimer ?? "Las senales no son recomendaciones de inversion."} El sistema no ejecuta operaciones con dinero real.</Note>
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "actual", label: "Senales vigentes" }, { id: "historial", label: "Historial y desempeno" }]} />
      {tab === "actual" && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            {["posible_alcista", "posible_bajista", "esperar_confirmacion", "riesgo_elevado", "info_insuficiente"].map((c) => (
              <button key={c} onClick={() => setFilter(filter === c ? "" : c)} className={`text-left ${filter === c ? "ring-1 ring-accent rounded-xl" : ""}`}>
                <Stat label={c.replace(/_/g, " ")} value={counts[c] ?? 0} />
              </button>
            ))}
          </div>
          {latest.error && <ErrorBox error={latest.error} />}
          {!latest.data ? <Loading /> : (
            <div className="grid gap-3 lg:grid-cols-2">
              {list.map((s) => <SignalCard key={s.id} s={s} />)}
            </div>
          )}
        </>
      )}
      {tab === "historial" && <History />}
    </div>
  );
}

function SignalCard({ s }: { s: Sig }) {
  const [open, setOpen] = useState(false);
  const ind = s.indicators as Record<string, number | string | null>;
  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="flex items-center gap-2"><span className="text-base font-semibold">{s.symbol}</span><span className="text-xs text-faint">{s.name} · {CLASS_LABEL[s.asset_class]}</span></div>
          <div className="mt-1 flex flex-wrap gap-1.5">
            <Badge kind={SIGNAL_KIND[s.classification]}>{s.label}</Badge>
            <Badge kind={RISK_KIND[s.risk_level]}>Riesgo {s.risk_level.replace("_", " ")}</Badge>
            <Badge>Horizonte {s.horizon_days} sesiones</Badge>
          </div>
        </div>
        <div className="text-right text-xs text-muted">
          <div className="num text-sm text-text">puntaje {s.score > 0 ? "+" : ""}{s.score.toFixed(2)}</div>
          <div>datos al {dt(s.as_of_date, false)}</div>
          <div>generada {dt(s.generated_at)}</div>
        </div>
      </div>
      <div className="mt-3 grid gap-3 text-sm md:grid-cols-2">
        <div><h4 className="mb-1 text-xs font-semibold uppercase text-up/90">Condiciones que la generaron</h4><ul className="list-disc pl-4 text-xs leading-relaxed text-muted">{s.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul></div>
        <div><h4 className="mb-1 text-xs font-semibold uppercase text-down/90">Factores en contra</h4>{s.contradictions.length ? <ul className="list-disc pl-4 text-xs leading-relaxed text-muted">{s.contradictions.map((r, i) => <li key={i}>{r}</li>)}</ul> : <p className="text-xs text-faint">Ninguno detectado</p>}</div>
      </div>
      <div className="mt-3"><h4 className="mb-1 text-xs font-semibold uppercase text-warn/90">Invalidaria la hipotesis</h4><ul className="list-disc pl-4 text-xs leading-relaxed text-muted">{s.invalidation.map((r, i) => <li key={i}>{r}</li>)}</ul></div>
      <button className="mt-3 flex items-center gap-1 text-xs text-accent" onClick={() => setOpen(!open)}>{open ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}Indicadores utilizados</button>
      {open && (
        <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs sm:grid-cols-3">
          {[["Cierre", price(ind.close as number)], ["SMA50", price(ind.sma50 as number)], ["SMA200", price(ind.sma200 as number)], ["RSI14", (ind.rsi14 as number)?.toFixed(1)],
            ["MACD hist.", (ind.macd_hist as number)?.toPrecision(3)], ["ADX", (ind.adx as number)?.toFixed(1) ?? "n/d"], ["Momentum 20d", pct(ind.momentum_20d as number)],
            ["Vol. 30d", pct(ind.vol_30d_ann as number, 1, false)], ["Vol. relativa", `${(ind.vol_ratio as number)?.toFixed(2)}x`], ["z-score hoy", (ind.zscore_today as number)?.toFixed(2)],
            ["Drawdown 12m", pct(ind.current_drawdown_12m as number)], ["VaR95 1d", pct(ind.var95_1d as number, 2, false)]].map(([k, v]) => (
            <div key={k as string} className="flex justify-between border-b border-line py-0.5"><dt className="text-faint">{k}</dt><dd className="num">{v ?? "—"}</dd></div>
          ))}
        </dl>
      )}
      <p className="mt-2 text-[10px] text-faint">Motor v{s.engine_version} · precio al generar {price(s.price_at_signal)}</p>
    </Card>
  );
}

function History() {
  const [symbol, setSymbol] = useState("");
  const h = useApi<{ signals: Sig[]; performance: Perf[] }>(`/api/signals/history?limit=1000${symbol ? `&symbol=${symbol}` : ""}`);
  if (h.error) return <ErrorBox error={h.error} />;
  if (!h.data) return <Loading />;
  return (
    <div className="flex flex-col gap-4">
      <Card title="Desempeno de senales evaluadas (al vencer su horizonte)">
        {h.data.performance.length === 0 ? <p className="text-sm text-muted">Aun no hay senales con horizonte vencido. Se evaluan automaticamente cada dia en el proceso &quot;signals&quot;.</p> : (
          <DataTable filename="desempeno_senales" searchable={false} rows={h.data.performance} columns={[
            { key: "classification", label: "Clase" }, { key: "evaluated", label: "Evaluadas", align: "right" },
            { key: "hit_rate", label: "Tasa de acierto", align: "right", render: (r) => pct(r.hit_rate, 1, false) },
            { key: "avg_return", label: "Rend. medio", align: "right", render: (r) => pct(r.avg_return) },
            { key: "median_return", label: "Rend. mediano", align: "right", render: (r) => pct(r.median_return) },
          ]} />
        )}
      </Card>
      <Card title="Historial" actions={<Field label=""><input placeholder="Filtrar simbolo" value={symbol} onChange={(e) => setSymbol(e.target.value.toUpperCase())} className="w-36" /></Field>}>
        <DataTable filename="historial_senales" rows={h.data.signals} initialSort={{ key: "as_of_date", dir: "desc" }} columns={[
          { key: "as_of_date", label: "Fecha datos", render: (r) => dt(r.as_of_date, false) }, { key: "symbol", label: "Activo" },
          { key: "label", label: "Clasificacion", render: (r) => <Badge kind={SIGNAL_KIND[r.classification]}>{r.label}</Badge> },
          { key: "score", label: "Puntaje", align: "right", render: (r) => r.score.toFixed(2) },
          { key: "risk_level", label: "Riesgo", render: (r) => <Badge kind={RISK_KIND[r.risk_level]}>{r.risk_level}</Badge> },
          { key: "price_at_signal", label: "Precio", align: "right", render: (r) => price(r.price_at_signal) },
          { key: "outcome_return", label: "Resultado", align: "right", render: (r) => (r.outcome_return === null ? <span className="text-faint">pendiente</span> : pct(r.outcome_return)) },
          { key: "outcome_label", label: "Evaluacion", render: (r) => r.outcome_label ?? "—" },
        ]} />
      </Card>
    </div>
  );
}
