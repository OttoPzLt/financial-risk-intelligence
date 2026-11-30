"use client";

import { useState } from "react";
import DataTable from "@/components/DataTable";
import Plot, { COLORS } from "@/components/Plot";
import { AssetPicker } from "@/components/finance";
import { Badge, Card, ErrorBox, Field, Loading, Note, PageHeader, Stat, Tabs } from "@/components/ui";
import { useApi } from "@/lib/api";
import { dt, num, pct, price } from "@/lib/format";

type Anom = { series: { date: string; close: number; ret: number; zscore: number | null; votes: number }[];
  flagged: { date: string; close: number; ret: number; zscore: number | null; z_flag: boolean; iqr_flag: boolean; iforest_flag: boolean; lof_flag: boolean; votes: number }[];
  counts: Record<string, number>; explanation: Record<string, string>; params: Record<string, number> };
type Corr = { symbols: string[]; pearson: (number | null)[][]; spearman: (number | null)[][]; n_obs: number; rolling: Record<string, { date: string; value: number }[]>; note: string };
type Clusters = { k: number; silhouette: number; silhouette_by_k: Record<string, number>; features: string[]; assignments: Record<string, number | string>[]; profile: Record<string, number>[]; note: string };
type TS = { adf_log_price: { stat: number; pvalue: number; stationary: boolean }; adf_log_returns: { stat: number; pvalue: number; stationary: boolean };
  ljung_box_10: { stat: number; pvalue: number }; acf: number[]; skew: number; excess_kurtosis: number;
  arima: { order: number[]; params: Record<string, number>; aic: number; test_rmse: number; naive_zero_rmse: number; beats_baseline: boolean; n_train: number; n_test: number } };
type Regimes = { method: string; current: string; regimes?: { name: string; daily_vol_pct: number; daily_mean_pct: number }[]; expected_duration_days?: number[];
  series: { date: string; regime: string; p_turbulento_filtrada?: number; p_turbulento_suavizada?: number }[]; error?: string };

export default function Mineria() {
  const [tab, setTab] = useState<"anom" | "corr" | "clus" | "ts" | "reg">("anom");
  const [symbol, setSymbol] = useState("BTC");
  return (
    <div>
      <PageHeader title="Mineria de datos" subtitle="Deteccion de anomalias, correlaciones, agrupamiento de activos, analisis de series de tiempo y regimenes de mercado." />
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "anom", label: "Anomalias" }, { id: "corr", label: "Correlaciones" }, { id: "clus", label: "Clustering K-Means" }, { id: "ts", label: "Series de tiempo" }, { id: "reg", label: "Regimenes" }]} />
      {tab !== "corr" && tab !== "clus" && <div className="mb-4"><AssetPicker value={symbol} onChange={setSymbol} /></div>}
      {tab === "anom" && <Anomalies symbol={symbol} />}
      {tab === "corr" && <Correlations />}
      {tab === "clus" && <ClusterView />}
      {tab === "ts" && <TimeSeries symbol={symbol} />}
      {tab === "reg" && <RegimeView symbol={symbol} />}
    </div>
  );
}

function Anomalies({ symbol }: { symbol: string }) {
  const [z, setZ] = useState(3);
  const [cont, setCont] = useState(0.02);
  const a = useApi<Anom>(`/api/analysis/${symbol}/anomalies?z=${z}&contamination=${cont}`);
  if (a.error) return <ErrorBox error={a.error} />;
  if (!a.data) return <Loading />;
  const f = a.data.flagged;
  return (
    <div className="flex flex-col gap-4">
      <Card>
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Umbral z-score"><input type="number" step={0.5} min={1.5} max={6} value={z} onChange={(e) => setZ(Number(e.target.value))} className="w-24" /></Field>
          <Field label="Contaminacion (IF / LOF)"><input type="number" step={0.005} min={0.005} max={0.1} value={cont} onChange={(e) => setCont(Number(e.target.value))} className="w-24" /></Field>
          <div className="flex gap-2">{Object.entries(a.data.counts).map(([k, v]) => <Badge key={k} kind="warn">{k.replace("_flag", "")}: {v}</Badge>)}</div>
        </div>
      </Card>
      <Card title="Precio con anomalias detectadas (color = numero de detectores que coinciden)">
        <Plot height={380} data={[
          { type: "scatter", mode: "lines", x: a.data.series.map((s) => s.date), y: a.data.series.map((s) => s.close), name: "Cierre", line: { color: COLORS.accent, width: 1.2 } },
          { type: "scatter", mode: "markers", x: f.map((s) => s.date), y: f.map((s) => s.close), name: "Anomalias", text: f.map((s) => `ret ${pct(s.ret)} · z ${num(s.zscore)}`),
            marker: { size: f.map((s) => 6 + s.votes * 3), color: f.map((s) => s.votes), colorscale: [[0, "#f5b84b"], [1, "#ff6b81"]], cmin: 1, cmax: 4, showscale: true, colorbar: { title: { text: "votos" }, thickness: 10 } } },
        ]} layout={{ hovermode: "closest" }} />
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Distribucion del z-score">
          <Plot height={280} data={[{ type: "histogram", x: a.data.series.map((s) => s.zscore).filter((v) => v !== null), xbins: { start: -10, end: 10, size: 0.25 }, marker: { color: COLORS.info }, name: "z" }]} layout={{ hovermode: "closest", bargap: 0.02 }} />
        </Card>
        <Card title="Como se interpreta cada metodo">
          <ul className="flex flex-col gap-2 text-sm">{Object.entries(a.data.explanation).map(([k, v]) => <li key={k}><b className="text-text">{k}</b>: <span className="text-muted">{v}</span></li>)}</ul>
        </Card>
      </div>
      <Card title="Dias marcados">
        <DataTable filename={`anomalias_${symbol}`} rows={f} initialSort={{ key: "date", dir: "desc" }} columns={[
          { key: "date", label: "Fecha", render: (r) => dt(r.date, false) },
          { key: "close", label: "Cierre", align: "right", render: (r) => price(r.close) },
          { key: "ret", label: "Rendimiento", align: "right", render: (r) => <span className={r.ret >= 0 ? "text-up" : "text-down"}>{pct(r.ret)}</span> },
          { key: "zscore", label: "z", align: "right", render: (r) => num(r.zscore) },
          { key: "z_flag", label: "Z", render: (r) => (r.z_flag ? "si" : "") }, { key: "iqr_flag", label: "IQR", render: (r) => (r.iqr_flag ? "si" : "") },
          { key: "iforest_flag", label: "IForest", render: (r) => (r.iforest_flag ? "si" : "") }, { key: "lof_flag", label: "LOF", render: (r) => (r.lof_flag ? "si" : "") },
          { key: "votes", label: "Votos", align: "right" },
        ]} />
      </Card>
    </div>
  );
}

function Heat({ title, symbols, m }: { title: string; symbols: string[]; m: (number | null)[][] }) {
  return (
    <Card title={title}>
      <Plot height={Math.max(380, symbols.length * 22 + 120)} data={[{ type: "heatmap", z: m, x: symbols, y: symbols, zmin: -1, zmax: 1,
        colorscale: [[0, "#ff6b81"], [0.5, "#10151c"], [1, "#2fd4a7"]], hovertemplate: "%{y} / %{x}: %{z:.2f}<extra></extra>" }]}
        layout={{ margin: { l: 70, r: 10, t: 10, b: 70 }, yaxis: { autorange: "reversed" }, hovermode: "closest" }} />
    </Card>
  );
}

function Correlations() {
  const [days, setDays] = useState(365);
  const c = useApi<Corr>(`/api/analysis/correlations?days=${days}`);
  if (c.error) return <ErrorBox error={c.error} />;
  if (!c.data) return <Loading />;
  const roll = c.data.rolling.BTC_SPX;
  return (
    <div className="flex flex-col gap-4">
      <Card><div className="flex items-end gap-3">
        <Field label="Ventana historica"><select value={days} onChange={(e) => setDays(Number(e.target.value))}>{[180, 365, 730, 1825].map((d) => <option key={d} value={d}>{d} dias</option>)}</select></Field>
        <span className="text-xs text-muted">{c.data.n_obs} observaciones conjuntas · {c.data.note}</span>
      </div></Card>
      <div className="grid gap-4 xl:grid-cols-2">
        <Heat title="Pearson (lineal)" symbols={c.data.symbols} m={c.data.pearson} />
        <Heat title="Spearman (rangos, robusta a valores extremos)" symbols={c.data.symbols} m={c.data.spearman} />
      </div>
      {roll && <Card title="Correlacion movil 60 dias: Bitcoin vs S&P 500"><Plot height={260} data={[{ type: "scatter", mode: "lines", x: roll.map((r) => r.date), y: roll.map((r) => r.value), line: { color: COLORS.warn }, name: "corr" }]} layout={{ yaxis: { range: [-1, 1] } }} /></Card>}
    </div>
  );
}

function ClusterView() {
  const c = useApi<Clusters>("/api/analysis/clusters");
  if (c.error) return <ErrorBox error={c.error} />;
  if (!c.data) return <Loading />;
  const groups = Array.from(new Set(c.data.assignments.map((a) => a.cluster)));
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Grupos (k)" value={c.data.k} />
        <Stat label="Silueta" value={c.data.silhouette.toFixed(3)} sub="-1 a 1; mayor = grupos mejor separados" />
        <Stat label="Activos" value={c.data.assignments.length} />
        <Stat label="Variables" value={c.data.features.length} sub={c.data.features.join(", ")} />
      </div>
      <Card title="Volatilidad vs rendimiento anual compuesto, coloreado por grupo">
        <Plot height={420} data={groups.map((g, i) => {
          const pts = c.data!.assignments.filter((a) => a.cluster === g);
          return { type: "scatter", mode: "text+markers", name: `Grupo ${g}`, x: pts.map((p) => Number(p.volatility) * 100), y: pts.map((p) => Number(p.cagr) * 100),
            text: pts.map((p) => String(p.symbol)), textposition: "top center", marker: { size: 12, color: COLORS.series[i] } };
        })} layout={{ xaxis: { title: { text: "Volatilidad anual %" } }, yaxis: { title: { text: "CAGR %" } }, hovermode: "closest" }} />
      </Card>
      <Card title="Perfil medio de cada grupo">
        <DataTable filename="clusters_perfil" searchable={false} rows={c.data.profile} columns={[
          { key: "cluster", label: "Grupo" },
          ...c.data.features.map((f) => ({ key: f, label: f, align: "right" as const, render: (r: Record<string, number>) => (f === "beta_spx" || f === "skew" ? num(r[f]) : pct(r[f])) })),
        ]} />
        <p className="mt-2 text-xs text-muted">{c.data.note}</p>
      </Card>
    </div>
  );
}

function TimeSeries({ symbol }: { symbol: string }) {
  const t = useApi<TS>(`/api/analysis/${symbol}/timeseries`);
  if (t.error) return <ErrorBox error={t.error} />;
  if (!t.data) return <Loading label="Estimando pruebas estadisticas y ARIMA..." />;
  const d = t.data;
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="ADF log-precio (p)" value={num(d.adf_log_price.pvalue, 3)} sub={d.adf_log_price.stationary ? "estacionaria" : "no estacionaria (raiz unitaria)"} />
        <Stat label="ADF log-rendimientos (p)" value={num(d.adf_log_returns.pvalue, 4)} sub={d.adf_log_returns.stationary ? "estacionaria" : "no estacionaria"} />
        <Stat label="Ljung-Box 10 rezagos (p)" value={num(d.ljung_box_10.pvalue, 3)} sub={d.ljung_box_10.pvalue < 0.05 ? "hay autocorrelacion" : "sin autocorrelacion significativa"} />
        <Stat label="Asimetria / curtosis exceso" value={`${num(d.skew)} / ${num(d.excess_kurtosis)}`} sub="colas gruesas si curtosis > 0" />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Autocorrelacion de rendimientos (ACF, 20 rezagos)">
          <Plot height={280} data={[{ type: "bar", x: d.acf.map((_, i) => i + 1), y: d.acf, marker: { color: COLORS.accent }, name: "ACF" }]}
            layout={{ shapes: [1, -1].map((s) => ({ type: "line", xref: "paper", x0: 0, x1: 1, y0: (s * 1.96) / Math.sqrt(d.arima.n_train + d.arima.n_test), y1: (s * 1.96) / Math.sqrt(d.arima.n_train + d.arima.n_test), line: { color: COLORS.warn, dash: "dash", width: 1 } })), hovermode: "closest" }} />
        </Card>
        <Card title="ARIMA(1,0,1) sobre rendimientos: evaluacion fuera de muestra">
          <dl className="grid grid-cols-2 gap-2 text-sm">
            <dt className="text-muted">RMSE ARIMA</dt><dd className="num">{d.arima.test_rmse.toFixed(5)}</dd>
            <dt className="text-muted">RMSE referencia (pronostico 0)</dt><dd className="num">{d.arima.naive_zero_rmse.toFixed(5)}</dd>
            <dt className="text-muted">Supera la referencia</dt><dd><Badge kind={d.arima.beats_baseline ? "up" : "warn"}>{d.arima.beats_baseline ? "si" : "no"}</Badge></dd>
            <dt className="text-muted">AIC</dt><dd className="num">{num(d.arima.aic, 1)}</dd>
            <dt className="text-muted">Entrenamiento / prueba</dt><dd className="num">{d.arima.n_train} / {d.arima.n_test}</dd>
          </dl>
          <div className="mt-3"><Note>Parametros estimados solo con el tramo de entrenamiento; en prueba cada pronostico usa unicamente informacion previa. Que el ARIMA no supere al pronostico cero es habitual: los rendimientos diarios se parecen mucho a ruido.</Note></div>
        </Card>
      </div>
    </div>
  );
}

function RegimeView({ symbol }: { symbol: string }) {
  const r = useApi<Regimes>(`/api/analysis/${symbol}/regimes`);
  if (r.error) return <ErrorBox error={r.error} />;
  if (!r.data) return <Loading label="Estimando modelo de Markov..." />;
  const s = r.data.series;
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Regimen actual" value={<Badge kind={r.data.current === "turbulento" ? "down" : "up"}>{r.data.current}</Badge>} sub={r.data.method} />
        {r.data.regimes?.map((g, i) => <Stat key={g.name} label={`Regimen ${g.name}`} value={`${g.daily_vol_pct.toFixed(2)} %`} sub={`vol. diaria · duracion esperada ${r.data!.expected_duration_days?.[i]?.toFixed(0) ?? "—"} dias`} />)}
      </div>
      {s[0]?.p_turbulento_filtrada !== undefined && (
        <Card title="Probabilidad de regimen turbulento (ultimos 500 dias)">
          <Plot height={300} data={[
            { type: "scatter", mode: "lines", x: s.map((p) => p.date), y: s.map((p) => p.p_turbulento_filtrada ?? null), name: "Filtrada (solo datos hasta t)", line: { color: COLORS.down, width: 1.4 } },
            { type: "scatter", mode: "lines", x: s.map((p) => p.date), y: s.map((p) => p.p_turbulento_suavizada ?? null), name: "Suavizada (usa toda la muestra)", line: { color: COLORS.muted, width: 1, dash: "dot" } },
          ]} layout={{ yaxis: { range: [0, 1] } }} />
        </Card>
      )}
      <Note>Modelo de Markov con cambio de varianza (statsmodels). La probabilidad filtrada es la unica utilizable en tiempo real; la suavizada mira el futuro y sirve solo para analisis historico.{r.data.error ? ` Respaldo usado: ${r.data.error}` : ""}</Note>
    </div>
  );
}
