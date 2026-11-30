"use client";

import { useState } from "react";
import DataTable from "@/components/DataTable";
import Plot, { COLORS } from "@/components/Plot";
import { AssetPicker } from "@/components/finance";
import { Badge, Button, Card, ErrorBox, Field, Loading, Note, PageHeader, Stat, Tabs } from "@/components/ui";
import { apiSend, useApi } from "@/lib/api";
import { CLASS_LABEL, compact, dt, money, num, pct } from "@/lib/format";

type AssetRisk = { symbol: string; confidence: number; observations: number; var_hist_1d: number; var_hist_10d: number; var_param_1d: number; cvar_1d: number;
  volatility_ann: number; sharpe: number; sortino: number; max_drawdown: { max_drawdown: number; peak_date: string; trough_date: string; recovery_date: string | null; current_drawdown: number };
  beta: { benchmark: string; beta: number; correlation: number; r2: number } | null; liquidity: { available: boolean; adv_usd_30d?: number; amihud_illiquidity?: number; days_to_liquidate?: number; reason?: string };
  drawdown_series: { date: string; value: number }[]; histogram: { counts: number[]; edges: number[] }; rolling_vol: { date: string; value: number }[] };
type PortRisk = { total_value_usd: number; observations: number; weights: Record<string, number>; var_1d_pct: number; var_1d_usd: number; cvar_1d_pct: number; cvar_1d_usd: number; var_10d_usd: number;
  volatility_ann: number; max_drawdown: { max_drawdown: number }; beta_spx: { beta: number; r2: number }; concentration: { hhi: number; effective_n: number; level: string; max_weight: number };
  risk_contribution: Record<string, number>; correlation: { symbols: string[]; matrix: number[][] }; liquidity: Record<string, { available: boolean; adv_usd_30d?: number; days_to_liquidate?: number }>; diversification_ratio: number | null };
type MC = { method: string; n_sims: number; horizon_days: number; initial_value: number; final_percentiles: Record<string, number>; prob_loss: number; var_95: number; cvar_95: number; expected_return: number; fan: Record<string, number[]> };
type Stress = { total_value_usd: number; scenarios: { scenario: string; type: string; description: string; window: string | null; pnl_usd: number; pnl_pct: number; coverage: number }[]; note: string };
type Docs = Record<string, { nombre: string; significado: string; limitaciones: string }>;

export default function Riesgos() {
  const [tab, setTab] = useState<"activo" | "portafolio" | "montecarlo" | "estres" | "ranking" | "guia">("activo");
  return (
    <div className="flex flex-col gap-4">
      <PageHeader title="Gestion de riesgos" subtitle="VaR historico y parametrico, CVaR, drawdown, beta, volatilidad, correlacion, concentracion, liquidez, Monte Carlo y pruebas de estres." />
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "activo", label: "Por activo" }, { id: "portafolio", label: "Portafolio" }, { id: "montecarlo", label: "Monte Carlo" }, { id: "estres", label: "Estres y caidas" }, { id: "ranking", label: "Ranking" }, { id: "guia", label: "Guia de indicadores" }]} />
      {tab === "activo" && <AssetRiskView />}
      {tab === "portafolio" && <PortfolioRiskView />}
      {tab === "montecarlo" && <MonteCarloView />}
      {tab === "estres" && <StressView />}
      {tab === "ranking" && <Ranking />}
      {tab === "guia" && <Guide />}
    </div>
  );
}

function AssetRiskView() {
  const [symbol, setSymbol] = useState("BTC");
  const [conf, setConf] = useState(0.95);
  const r = useApi<AssetRisk>(`/api/risk/asset/${symbol}?confidence=${conf}`);
  return (
    <div className="flex flex-col gap-4">
      <Card><div className="flex flex-wrap items-end gap-3"><AssetPicker value={symbol} onChange={setSymbol} />
        <Field label="Confianza"><select value={conf} onChange={(e) => setConf(Number(e.target.value))}>{[0.9, 0.95, 0.975, 0.99].map((c) => <option key={c} value={c}>{c * 100} %</option>)}</select></Field></div></Card>
      {r.error && <ErrorBox error={r.error} />}
      {!r.data ? <Loading /> : (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
            <Stat label={`VaR hist. 1d ${conf * 100}%`} value={pct(r.data.var_hist_1d, 2, false)} toneClass="text-down" />
            <Stat label="VaR hist. 10d" value={pct(r.data.var_hist_10d, 2, false)} toneClass="text-down" sub="escala raiz(10)" />
            <Stat label="VaR parametrico 1d" value={pct(r.data.var_param_1d, 2, false)} sub="supone normalidad" />
            <Stat label="CVaR 1d" value={pct(r.data.cvar_1d, 2, false)} toneClass="text-down" />
            <Stat label="Volatilidad anual" value={pct(r.data.volatility_ann, 1, false)} />
            <Stat label="Max. drawdown" value={pct(r.data.max_drawdown.max_drawdown)} toneClass="text-down" sub={`actual ${pct(r.data.max_drawdown.current_drawdown)}`} />
            <Stat label={`Beta vs ${r.data.beta?.benchmark ?? "—"}`} value={num(r.data.beta?.beta)} sub={r.data.beta ? `R² ${num(r.data.beta.r2)} · corr ${num(r.data.beta.correlation)}` : "es el indice"} />
            <Stat label="Sharpe / Sortino" value={`${num(r.data.sharpe)} / ${num(r.data.sortino)}`} sub="rf = 0" />
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Card title="Distribucion de rendimientos diarios y VaR">
              <Plot height={300} data={[{ type: "bar", x: r.data.histogram.edges.slice(0, -1).map((e, i) => ((e + r.data!.histogram.edges[i + 1]) / 2) * 100), y: r.data.histogram.counts,
                marker: { color: r.data.histogram.edges.slice(0, -1).map((e) => (e < -r.data!.var_hist_1d ? COLORS.down : COLORS.accent)) }, name: "frecuencia" }]}
                layout={{ xaxis: { ticksuffix: " %" }, bargap: 0.02, hovermode: "closest", shapes: [{ type: "line", x0: -r.data.var_hist_1d * 100, x1: -r.data.var_hist_1d * 100, yref: "paper", y0: 0, y1: 1, line: { color: COLORS.down, dash: "dash" } }] }} />
            </Card>
            <Card title="Drawdown historico">
              <Plot height={300} data={[{ type: "scatter", mode: "lines", x: r.data.drawdown_series.map((d) => d.date), y: r.data.drawdown_series.map((d) => d.value * 100), fill: "tozeroy", line: { color: COLORS.down, width: 1 }, fillcolor: "rgba(255,107,129,0.15)", name: "DD" }]} layout={{ yaxis: { ticksuffix: " %" } }} />
              <p className="mt-1 text-xs text-muted">Peor caida: {dt(r.data.max_drawdown.peak_date, false)} → {dt(r.data.max_drawdown.trough_date, false)}; recuperacion: {r.data.max_drawdown.recovery_date ? dt(r.data.max_drawdown.recovery_date, false) : "pendiente"}.</p>
            </Card>
            <Card title="Volatilidad movil 30 dias (anualizada)">
              <Plot height={260} data={[{ type: "scatter", mode: "lines", x: r.data.rolling_vol.map((d) => d.date), y: r.data.rolling_vol.map((d) => d.value * 100), line: { color: COLORS.warn, width: 1.2 }, name: "vol" }]} layout={{ yaxis: { ticksuffix: " %" } }} />
            </Card>
            <Card title="Liquidez">
              {r.data.liquidity.available ? (
                <dl className="grid grid-cols-2 gap-3 text-sm">
                  <div><dt className="text-xs text-muted">Volumen medio diario (30d)</dt><dd className="num text-lg">{compact(r.data.liquidity.adv_usd_30d)} USD</dd></div>
                  <div><dt className="text-xs text-muted">Iliquidez de Amihud</dt><dd className="num text-lg">{r.data.liquidity.amihud_illiquidity?.toExponential(2)}</dd></div>
                </dl>
              ) : <p className="text-sm text-muted">{r.data.liquidity.reason}</p>}
              <div className="mt-3"><Note>Datos de {r.data.observations} sesiones. El VaR historico supone que la distribucion pasada representa el futuro.</Note></div>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}

function PortfolioRiskView() {
  const [res, setRes] = useState<PortRisk | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [custom, setCustom] = useState({ symbols: "BTC,ETH,SPY,GLD", values: "3000,2000,4000,1000" });
  const run = async (useCustom: boolean) => {
    setErr(null);
    try {
      setRes(await apiSend<PortRisk>("/api/risk/portfolio", "POST", useCustom ? { symbols: custom.symbols.split(",").map((s) => s.trim()), values_usd: custom.values.split(",").map(Number) } : {}));
    } catch (e) { setErr((e as Error).message); }
  };
  return (
    <div className="flex flex-col gap-4">
      <Card><div className="flex flex-wrap items-end gap-3">
        <Button kind="primary" onClick={() => run(false)}>Analizar mi portafolio</Button>
        <span className="text-xs text-muted">o un portafolio hipotetico:</span>
        <Field label="Simbolos"><input value={custom.symbols} onChange={(e) => setCustom({ ...custom, symbols: e.target.value.toUpperCase() })} /></Field>
        <Field label="Valores USD"><input value={custom.values} onChange={(e) => setCustom({ ...custom, values: e.target.value })} /></Field>
        <Button onClick={() => run(true)}>Analizar hipotetico</Button>
      </div></Card>
      {err && <ErrorBox error={{ message: err }} />}
      {res && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
            <Stat label="Valor" value={money(res.total_value_usd)} />
            <Stat label="VaR 1d 95%" value={money(res.var_1d_usd)} toneClass="text-down" sub={pct(res.var_1d_pct, 2, false)} />
            <Stat label="CVaR 1d 95%" value={money(res.cvar_1d_usd)} toneClass="text-down" sub={pct(res.cvar_1d_pct, 2, false)} />
            <Stat label="VaR 10d" value={money(res.var_10d_usd)} toneClass="text-down" />
            <Stat label="Volatilidad" value={pct(res.volatility_ann, 1, false)} />
            <Stat label="Max. drawdown" value={pct(res.max_drawdown.max_drawdown)} toneClass="text-down" />
            <Stat label="Beta S&P 500" value={num(res.beta_spx.beta)} sub={`R² ${num(res.beta_spx.r2)}`} />
            <Stat label="Concentracion" value={res.concentration.level} sub={`${num(res.concentration.effective_n, 1)} posiciones efectivas · ratio diversif. ${num(res.diversification_ratio)}`} />
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Card title="Peso vs contribucion al riesgo">
              <Plot height={300} data={[
                { type: "bar", name: "Peso", x: Object.keys(res.weights), y: Object.values(res.weights).map((v) => v * 100), marker: { color: COLORS.accent } },
                { type: "bar", name: "Contribucion a la varianza", x: Object.keys(res.risk_contribution), y: Object.values(res.risk_contribution).map((v) => v * 100), marker: { color: COLORS.down } },
              ]} layout={{ barmode: "group", yaxis: { ticksuffix: " %" } }} />
            </Card>
            <Card title="Correlacion entre posiciones">
              <Plot height={300} data={[{ type: "heatmap", z: res.correlation.matrix, x: res.correlation.symbols, y: res.correlation.symbols, zmin: -1, zmax: 1, colorscale: [[0, "#ff6b81"], [0.5, "#10151c"], [1, "#2fd4a7"]] }]} layout={{ yaxis: { autorange: "reversed" }, hovermode: "closest" }} />
            </Card>
          </div>
          <Card title="Liquidez por posicion (vendiendo como maximo 10 % del volumen diario)">
            <DataTable filename="liquidez" searchable={false} rows={Object.entries(res.liquidity).map(([s, l]) => ({ symbol: s, ...l }))} columns={[
              { key: "symbol", label: "Activo" }, { key: "adv_usd_30d", label: "Volumen medio USD", align: "right", render: (r) => compact(r.adv_usd_30d as number) },
              { key: "days_to_liquidate", label: "Dias para liquidar", align: "right", render: (r) => (r.available ? num(r.days_to_liquidate as number, 4) : "sin volumen") },
            ]} />
          </Card>
        </>
      )}
    </div>
  );
}

function MonteCarloView() {
  const [p, setP] = useState({ horizon_days: 252, n_sims: 5000, method: "bootstrap", symbols: "", values: "" });
  const [res, setRes] = useState<MC | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true); setErr(null);
    try {
      const body: Record<string, unknown> = { horizon_days: p.horizon_days, n_sims: p.n_sims, method: p.method };
      if (p.symbols) { body.symbols = p.symbols.split(",").map((s) => s.trim()); body.values_usd = p.values.split(",").map(Number); }
      setRes(await apiSend<MC>("/api/risk/monte-carlo", "POST", body));
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  const xs = res ? res.fan.p50.map((_, i) => Math.round((i * res.horizon_days) / (res.fan.p50.length - 1))) : [];
  return (
    <div className="flex flex-col gap-4">
      <Card><div className="flex flex-wrap items-end gap-3">
        <Field label="Horizonte (dias)"><input type="number" value={p.horizon_days} onChange={(e) => setP({ ...p, horizon_days: Number(e.target.value) })} className="w-24" /></Field>
        <Field label="Simulaciones"><input type="number" value={p.n_sims} onChange={(e) => setP({ ...p, n_sims: Number(e.target.value) })} className="w-24" /></Field>
        <Field label="Metodo"><select value={p.method} onChange={(e) => setP({ ...p, method: e.target.value })}><option value="bootstrap">Bootstrap historico</option><option value="gbm">Normal multivariada</option></select></Field>
        <Field label="Simbolos (vacio = mi portafolio)"><input value={p.symbols} onChange={(e) => setP({ ...p, symbols: e.target.value.toUpperCase() })} placeholder="BTC,SPY" /></Field>
        <Field label="Valores USD"><input value={p.values} onChange={(e) => setP({ ...p, values: e.target.value })} placeholder="5000,5000" /></Field>
        <Button kind="primary" onClick={run} disabled={busy}>{busy ? "Simulando..." : "Simular"}</Button>
      </div></Card>
      {err && <ErrorBox error={{ message: err }} />}
      {res && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            <Stat label="Mediana final" value={money(res.final_percentiles.p50)} />
            <Stat label="Percentil 5" value={money(res.final_percentiles.p5)} toneClass="text-down" />
            <Stat label="Percentil 95" value={money(res.final_percentiles.p95)} toneClass="text-up" />
            <Stat label="Prob. de perdida" value={pct(res.prob_loss, 1, false)} />
            <Stat label="VaR / CVaR 95% horizonte" value={`${pct(res.var_95, 1, false)} / ${pct(res.cvar_95, 1, false)}`} />
          </div>
          <Card title={`Abanico de trayectorias (${res.n_sims.toLocaleString("es-GT")} simulaciones, ${res.method})`}>
            <Plot height={380} data={[
              { type: "scatter", mode: "lines", x: xs, y: res.fan.p95, line: { width: 0 }, showlegend: false, hoverinfo: "skip" },
              { type: "scatter", mode: "lines", x: xs, y: res.fan.p5, fill: "tonexty", fillcolor: "rgba(109,140,255,0.12)", line: { width: 0 }, name: "p5-p95" },
              { type: "scatter", mode: "lines", x: xs, y: res.fan.p75, line: { width: 0 }, showlegend: false, hoverinfo: "skip" },
              { type: "scatter", mode: "lines", x: xs, y: res.fan.p25, fill: "tonexty", fillcolor: "rgba(109,140,255,0.25)", line: { width: 0 }, name: "p25-p75" },
              { type: "scatter", mode: "lines", x: xs, y: res.fan.p50, line: { color: COLORS.accent, width: 2 }, name: "mediana" },
            ]} layout={{ xaxis: { title: { text: "Dias" } }, yaxis: { title: { text: "Valor USD" } } }} />
          </Card>
          <Note>Bootstrap remuestrea dias historicos completos (conserva colas gruesas y correlaciones del mismo dia). No anticipa crisis sin precedentes en la muestra.</Note>
        </>
      )}
    </div>
  );
}

function StressView() {
  const [res, setRes] = useState<Stress | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [custom, setCustom] = useState({ symbols: "", values: "" });
  const run = async () => {
    setErr(null);
    try { setRes(await apiSend<Stress>("/api/risk/stress", "POST", custom.symbols ? { symbols: custom.symbols.split(","), values_usd: custom.values.split(",").map(Number) } : {})); }
    catch (e) { setErr((e as Error).message); }
  };
  return (
    <div className="flex flex-col gap-4">
      <Card><div className="flex flex-wrap items-end gap-3">
        <Field label="Simbolos (vacio = mi portafolio)"><input value={custom.symbols} onChange={(e) => setCustom({ ...custom, symbols: e.target.value.toUpperCase() })} placeholder="BTC,SPY,GLD" /></Field>
        <Field label="Valores USD"><input value={custom.values} onChange={(e) => setCustom({ ...custom, values: e.target.value })} placeholder="3000,5000,2000" /></Field>
        <Button kind="primary" onClick={run}>Ejecutar pruebas de estres</Button></div></Card>
      {err && <ErrorBox error={{ message: err }} />}
      {res && (
        <>
          <Card title="Impacto estimado por escenario">
            <Plot height={320} data={[{ type: "bar", orientation: "h", y: res.scenarios.map((s) => s.description), x: res.scenarios.map((s) => s.pnl_usd), marker: { color: res.scenarios.map((s) => (s.pnl_usd >= 0 ? COLORS.up : COLORS.down)) }, text: res.scenarios.map((s) => pct(s.pnl_pct)), textposition: "auto" }]}
              layout={{ margin: { l: 230, r: 20, t: 10, b: 40 }, xaxis: { title: { text: "P&L USD" } }, hovermode: "closest" }} />
          </Card>
          <Card title="Detalle">
            <DataTable filename="estres" searchable={false} rows={res.scenarios} columns={[
              { key: "description", label: "Escenario" }, { key: "type", label: "Tipo", render: (s) => <Badge kind={s.type === "historico" ? "info" : "accent"}>{s.type}</Badge> },
              { key: "window", label: "Ventana", render: (s) => s.window ?? "choque instantaneo" },
              { key: "pnl_usd", label: "P&L USD", align: "right", render: (s) => money(s.pnl_usd) }, { key: "pnl_pct", label: "P&L %", align: "right", render: (s) => pct(s.pnl_pct) },
              { key: "coverage", label: "Cobertura", align: "right", render: (s) => pct(s.coverage, 0, false) },
            ]} />
            <p className="mt-2 text-xs text-muted">{res.note}</p>
          </Card>
        </>
      )}
    </div>
  );
}

function Ranking() {
  const r = useApi<{ symbol: string; asset_class: string; var95_1d: number; cvar95_1d: number; volatility: number; max_drawdown_1y: number }[]>("/api/risk/overview");
  if (!r.data) return r.error ? <ErrorBox error={r.error} /> : <Loading />;
  return (
    <Card title="Ranking de riesgo (ultimos ~13 meses)">
      <DataTable filename="ranking_riesgo" rows={r.data} columns={[
        { key: "symbol", label: "Activo" }, { key: "asset_class", label: "Clase", value: (x) => CLASS_LABEL[x.asset_class] },
        { key: "var95_1d", label: "VaR 95% 1d", align: "right", render: (x) => pct(x.var95_1d, 2, false) }, { key: "cvar95_1d", label: "CVaR 95% 1d", align: "right", render: (x) => pct(x.cvar95_1d, 2, false) },
        { key: "volatility", label: "Volatilidad", align: "right", render: (x) => pct(x.volatility, 1, false) }, { key: "max_drawdown_1y", label: "Max. DD", align: "right", render: (x) => pct(x.max_drawdown_1y) },
      ]} />
    </Card>
  );
}

function Guide() {
  const d = useApi<Docs>("/api/risk/docs");
  if (!d.data) return <Loading />;
  return (
    <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
      {Object.entries(d.data).map(([k, v]) => (
        <Card key={k} title={v.nombre}><p className="text-sm text-muted">{v.significado}</p><p className="mt-2 text-xs text-warn/90">Limitacion: {v.limitaciones}</p></Card>
      ))}
    </div>
  );
}
