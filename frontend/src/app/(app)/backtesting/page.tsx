"use client";

import { useState } from "react";
import DataTable from "@/components/DataTable";
import Plot, { COLORS } from "@/components/Plot";
import { AssetPicker } from "@/components/finance";
import { Badge, Button, Card, ErrorBox, Field, Loading, Note, PageHeader } from "@/components/ui";
import { apiSend, useApi } from "@/lib/api";
import { dt, money, num, pct, price, tone } from "@/lib/format";

type M = Record<string, number | string | null>;
type Result = { id?: number; symbol: string; strategy: string; description: string; params: Record<string, number>; split_date: string;
  optimization: { tested: number; best_params: Record<string, number>; criterion: string; results: { params: Record<string, number>; sharpe: number; total_return: number }[] } | null;
  metrics_in_sample: M; metrics_out_sample: M; metrics_full: M; benchmark_buy_hold: M; benchmark_buy_hold_out_sample: M; exposure: number;
  equity_curve: { date: string; equity: number; buy_hold: number; drawdown: number }[];
  trades: { entry_date: string; exit_date: string | null; entry_price: number; exit_price: number | null; quantity: number; pnl: number | null; return_pct: number | null; exit_reason: string; sample: string }[];
  assumptions: string[] };
type Strategies = Record<string, { description: string; defaults: Record<string, number>; grid: Record<string, number[]> }>;

const ROWS: [string, string, (v: number | null) => string][] = [
  ["total_return", "Rentabilidad acumulada", (v) => pct(v)], ["cagr", "CAGR", (v) => pct(v)], ["volatility", "Volatilidad", (v) => pct(v, 1, false)],
  ["sharpe", "Sharpe", (v) => num(v)], ["sortino", "Sortino", (v) => num(v)], ["max_drawdown", "Max. drawdown", (v) => pct(v)],
  ["trades", "Operaciones", (v) => (v === null ? "—" : String(v))], ["win_rate", "% ganadoras", (v) => pct(v, 1, false)],
  ["profit_factor", "Profit factor", (v) => num(v)], ["avg_trade_return", "Rend. medio por operacion", (v) => pct(v)], ["final_equity", "Capital final", (v) => money(v)],
];

export default function Backtesting() {
  const strategies = useApi<Strategies>("/api/backtest/strategies");
  const runs = useApi<Record<string, unknown>[]>("/api/backtest/runs");
  const [form, setForm] = useState({ symbol: "BTC", strategy: "sma_cross", initial_capital: 10000, commission_pct: 0.1, commission_fixed: 0, slippage_pct: 0.05,
    position_pct: 100, sizing: "pct_equity", risk_per_trade: 1, atr_mult: 2, stop_loss_pct: "", take_profit_pct: "", in_sample_frac: 70, optimize: false, start: "" });
  // Parametros por estrategia: valores por defecto del servidor + ajustes del usuario (estado derivado)
  const [overrides, setOverrides] = useState<Record<string, Record<string, number>>>({});
  const params = { ...(strategies.data?.[form.strategy]?.defaults ?? {}), ...(overrides[form.strategy] ?? {}) };
  const setParams = (p: Record<string, number>) => setOverrides({ ...overrides, [form.strategy]: p });
  const [res, setRes] = useState<Result | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      setRes(await apiSend<Result>("/api/backtest/run", "POST", {
        symbol: form.symbol, strategy: form.strategy, params, initial_capital: form.initial_capital, commission_pct: form.commission_pct / 100,
        commission_fixed: form.commission_fixed, slippage_pct: form.slippage_pct / 100, position_pct: form.position_pct / 100, sizing: form.sizing,
        risk_per_trade: form.risk_per_trade / 100, atr_mult: form.atr_mult, stop_loss_pct: form.stop_loss_pct ? Number(form.stop_loss_pct) / 100 : null,
        take_profit_pct: form.take_profit_pct ? Number(form.take_profit_pct) / 100 : null, in_sample_frac: form.in_sample_frac / 100, optimize: form.optimize,
        start: form.start || null,
      }));
      runs.reload();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  const set = (k: string, v: unknown) => setForm({ ...form, [k]: v });

  return (
    <div className="flex flex-col gap-4">
      <PageHeader title="Backtesting" subtitle="Simulacion historica sin informacion futura: la senal se calcula al cierre y se ejecuta en la apertura siguiente con comision y slippage. Resultados dentro y fuera de muestra separados." />
      <Card title="Configuracion">
        <div className="flex flex-wrap items-end gap-3">
          <AssetPicker value={form.symbol} onChange={(v) => set("symbol", v)} />
          <Field label="Estrategia"><select value={form.strategy} onChange={(e) => set("strategy", e.target.value)}>
            {Object.keys(strategies.data ?? {}).filter((k) => k !== "buy_and_hold").map((k) => <option key={k} value={k}>{k}</option>)}</select></Field>
          {Object.entries(params).map(([k, v]) => <Field key={k} label={k}><input type="number" step="any" value={v} onChange={(e) => setParams({ ...params, [k]: Number(e.target.value) })} className="w-20" /></Field>)}
          <Field label="Capital inicial"><input type="number" value={form.initial_capital} onChange={(e) => set("initial_capital", Number(e.target.value))} className="w-28" /></Field>
          <Field label="Comision %"><input type="number" step={0.01} value={form.commission_pct} onChange={(e) => set("commission_pct", Number(e.target.value))} className="w-20" /></Field>
          <Field label="Comision fija"><input type="number" step={0.5} value={form.commission_fixed} onChange={(e) => set("commission_fixed", Number(e.target.value))} className="w-20" /></Field>
          <Field label="Slippage %"><input type="number" step={0.01} value={form.slippage_pct} onChange={(e) => set("slippage_pct", Number(e.target.value))} className="w-20" /></Field>
          <Field label="Tamano"><select value={form.sizing} onChange={(e) => set("sizing", e.target.value)}><option value="pct_equity">% del capital</option><option value="atr_risk">Riesgo fijo por ATR</option></select></Field>
          {form.sizing === "pct_equity" ? <Field label="% capital"><input type="number" value={form.position_pct} onChange={(e) => set("position_pct", Number(e.target.value))} className="w-20" /></Field>
            : <><Field label="Riesgo/oper. %"><input type="number" step={0.25} value={form.risk_per_trade} onChange={(e) => set("risk_per_trade", Number(e.target.value))} className="w-20" /></Field>
              <Field label="Multiplo ATR"><input type="number" step={0.5} value={form.atr_mult} onChange={(e) => set("atr_mult", Number(e.target.value))} className="w-20" /></Field></>}
          <Field label="Stop-loss %"><input type="number" placeholder="—" value={form.stop_loss_pct} onChange={(e) => set("stop_loss_pct", e.target.value)} className="w-20" /></Field>
          <Field label="Take-profit %"><input type="number" placeholder="—" value={form.take_profit_pct} onChange={(e) => set("take_profit_pct", e.target.value)} className="w-20" /></Field>
          <Field label="% dentro de muestra"><input type="number" min={30} max={90} value={form.in_sample_frac} onChange={(e) => set("in_sample_frac", Number(e.target.value))} className="w-20" /></Field>
          <Field label="Desde (opcional)"><input type="date" value={form.start} onChange={(e) => set("start", e.target.value)} /></Field>
          <label className="flex items-center gap-1.5 text-xs text-muted"><input type="checkbox" checked={form.optimize} onChange={(e) => set("optimize", e.target.checked)} />Optimizar parametros solo dentro de muestra</label>
          <Button kind="primary" onClick={run} disabled={busy}>{busy ? "Simulando..." : "Ejecutar backtest"}</Button>
        </div>
        {strategies.data && <p className="mt-2 text-xs text-muted">{strategies.data[form.strategy]?.description}</p>}
      </Card>
      {err && <ErrorBox error={{ message: err }} />}
      {res && <ResultView r={res} />}
      <Card title="Backtests guardados">
        {runs.data ? <DataTable filename="backtests" rows={runs.data} initialSort={{ key: "created_at", dir: "desc" }} columns={[
          { key: "created_at", label: "Fecha", render: (r) => dt(r.created_at as string) }, { key: "symbol", label: "Activo" }, { key: "strategy", label: "Estrategia" },
          { key: "oos", label: "Rend. fuera muestra", align: "right", value: (r) => (r.out_sample as M).total_return as number, render: (r) => <span className={tone((r.out_sample as M).total_return as number)}>{pct((r.out_sample as M).total_return as number)}</span> },
          { key: "oos_sharpe", label: "Sharpe OOS", align: "right", value: (r) => (r.out_sample as M).sharpe as number, render: (r) => num((r.out_sample as M).sharpe as number) },
          { key: "bh", label: "Buy & hold total", align: "right", value: (r) => (r.buy_hold as M).total_return as number, render: (r) => pct((r.buy_hold as M).total_return as number) },
        ]} /> : <Loading />}
      </Card>
    </div>
  );
}

function ResultView({ r }: { r: Result }) {
  const oosBeats = (r.metrics_out_sample.total_return as number) > (r.benchmark_buy_hold_out_sample.total_return as number);
  return (
    <>
      <div className={`rounded-xl border p-3 text-sm ${oosBeats ? "border-up/40 bg-up/5" : "border-warn/40 bg-warn/5"}`}>
        Fuera de muestra (desde {dt(r.split_date, false)}): estrategia {pct(r.metrics_out_sample.total_return as number)} vs buy &amp; hold {pct(r.benchmark_buy_hold_out_sample.total_return as number)}.
        {" "}{oosBeats ? "La estrategia supero al buy & hold en el tramo no utilizado para ajustar." : "La estrategia NO supero al buy & hold fuera de muestra."} Exposicion media {pct(r.exposure, 0, false)}.
      </div>
      <Card title="Curva de capital vs buy & hold">
        <Plot height={420} data={[
          { type: "scatter", mode: "lines", x: r.equity_curve.map((p) => p.date), y: r.equity_curve.map((p) => p.equity), name: `Estrategia ${r.strategy}`, line: { color: COLORS.accent, width: 1.6 } },
          { type: "scatter", mode: "lines", x: r.equity_curve.map((p) => p.date), y: r.equity_curve.map((p) => p.buy_hold), name: "Buy & hold", line: { color: COLORS.muted, width: 1.2 } },
          { type: "scatter", mode: "lines", x: r.equity_curve.map((p) => p.date), y: r.equity_curve.map((p) => p.drawdown * 100), name: "Drawdown %", yaxis: "y2", fill: "tozeroy", line: { color: COLORS.down, width: 0.8 }, fillcolor: "rgba(255,107,129,0.15)" },
        ]} layout={{ yaxis: { domain: [0.32, 1], title: { text: "Capital" } }, yaxis2: { domain: [0, 0.26], ticksuffix: " %", title: { text: "DD" } },
          shapes: [{ type: "line", x0: r.split_date, x1: r.split_date, yref: "paper", y0: 0, y1: 1, line: { color: COLORS.warn, dash: "dash", width: 1 } }],
          annotations: [{ x: r.split_date, y: 1, yref: "paper", text: "inicio fuera de muestra", showarrow: false, font: { color: COLORS.warn, size: 11 }, xanchor: "left" }] }} />
      </Card>
      <div className="grid gap-4 lg:grid-cols-[1fr_380px]">
        <Card title="Metricas">
          <div className="overflow-x-auto"><table className="w-full text-sm">
            <thead><tr className="text-xs text-muted"><th className="py-1 text-left">Metrica</th><th className="text-right">Dentro muestra</th><th className="text-right">Fuera muestra</th><th className="text-right">Periodo completo</th><th className="text-right">Buy &amp; hold</th></tr></thead>
            <tbody>{ROWS.map(([k, label, f]) => (
              <tr key={k} className="border-t border-line"><td className="py-1.5">{label}</td>
                {[r.metrics_in_sample, r.metrics_out_sample, r.metrics_full, r.benchmark_buy_hold].map((m, i) => <td key={i} className="num py-1.5 text-right">{f(m?.[k] as number | null ?? null)}</td>)}</tr>
            ))}</tbody>
          </table></div>
        </Card>
        <Card title="Supuestos y parametros">
          <ul className="list-disc pl-4 text-xs leading-relaxed text-muted">{r.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
          <p className="mt-2 text-xs">Parametros usados: <span className="num">{Object.entries(r.params).map(([k, v]) => `${k}=${v}`).join(", ") || "—"}</span></p>
          {r.optimization && (
            <div className="mt-3"><p className="text-xs text-muted">Optimizacion: {r.optimization.tested} combinaciones probadas ({r.optimization.criterion}).</p>
              <ul className="mt-1 text-xs">{r.optimization.results.slice(0, 5).map((o, i) => <li key={i} className="num flex justify-between"><span>{Object.values(o.params).join(" / ")}</span><span>Sharpe {num(o.sharpe)}</span></li>)}</ul>
              <div className="mt-2"><Note kind="warn">Optimizar sobre el pasado tiende a sobreajustar: juzgue la estrategia por el tramo fuera de muestra.</Note></div></div>
          )}
        </Card>
      </div>
      <Card title="Historial de operaciones">
        <DataTable filename={`operaciones_${r.symbol}_${r.strategy}`} rows={r.trades} columns={[
          { key: "sample", label: "Tramo", render: (t) => <Badge kind={t.sample === "out" ? "accent" : "muted"}>{t.sample === "out" ? "fuera" : "dentro"}</Badge> },
          { key: "entry_date", label: "Entrada", render: (t) => dt(t.entry_date, false) }, { key: "entry_price", label: "Precio entrada", align: "right", render: (t) => price(t.entry_price) },
          { key: "exit_date", label: "Salida", render: (t) => dt(t.exit_date, false) }, { key: "exit_price", label: "Precio salida", align: "right", render: (t) => price(t.exit_price) },
          { key: "quantity", label: "Cantidad", align: "right", render: (t) => num(t.quantity, 4) },
          { key: "pnl", label: "P&L", align: "right", render: (t) => <span className={tone(t.pnl)}>{money(t.pnl)}</span> },
          { key: "return_pct", label: "Rend.", align: "right", render: (t) => <span className={tone(t.return_pct)}>{pct(t.return_pct)}</span> },
          { key: "exit_reason", label: "Motivo salida" },
        ]} />
      </Card>
    </>
  );
}
