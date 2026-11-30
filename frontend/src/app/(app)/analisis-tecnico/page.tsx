"use client";

import type { Data, Layout } from "plotly.js";
import { useMemo, useState } from "react";
import Plot, { COLORS } from "@/components/Plot";
import { AssetPicker, candleTrace, lineTrace, type OhlcRow } from "@/components/finance";
import { Badge, Button, Card, ErrorBox, Field, Loading, Note, PageHeader, Stat } from "@/components/ui";
import { useApi } from "@/lib/api";
import { dt, pct, price, tone } from "@/lib/format";

type Row = OhlcRow & Record<string, number | null | string>;
type Tech = {
  symbol: string; name: string; source: string; has_ohlc: boolean; has_volume: boolean; rows: Row[];
  support_resistance: { supports: { level: number; touches: number }[]; resistances: { level: number; touches: number }[] };
  crossovers: { date: string; type: string; price: number }[]; period_returns: Record<string, number | null>;
  monthly_returns: { date: string; ret: number }[]; annual_returns: { date: string; ret: number }[]; weekly_returns: { date: string; ret: number }[];
  trend: { trend: string; strength: string | null; adx: number | null }; docs: Record<string, { nombre: string; significado: string; limitaciones: string }>;
};

const DEFAULTS = { days: 365, sma_fast: 20, sma_mid: 50, sma_slow: 200, rsi: 14, bb_n: 20, bb_k: 2, atr: 14, adx: 14, mom: 10, vol: 30, macd_fast: 12, macd_slow: 26, macd_signal: 9 };

export default function Tecnico() {
  // El Shell solo monta las paginas en el cliente (tras validar la sesion), por eso es seguro leer la URL aqui.
  const [symbol, setSymbol] = useState(() => new URLSearchParams(window.location.search).get("symbol")?.toUpperCase() || "BTC");
  const [p, setP] = useState(DEFAULTS);
  const [applied, setApplied] = useState(DEFAULTS);
  const [show, setShow] = useState({ sma: true, ema: false, bb: true, vwap: false, sr: true });
  const qs = new URLSearchParams(Object.entries(applied).map(([k, v]) => [k, String(v)])).toString();
  const t = useApi<Tech>(`/api/analysis/${symbol}/technical?${qs}`);

  const fig = useMemo(() => {
    if (!t.data) return null;
    const r = t.data.rows;
    const x = r.map((v) => v.date);
    const col = (k: string) => r.map((v) => (v[k] as number | null) ?? null);
    const data: Data[] = [{ ...candleTrace(r, t.data.symbol), yaxis: "y" } as Data];
    if (show.sma) data.push(lineTrace(x, col("sma_fast"), `SMA ${applied.sma_fast}`, COLORS.warn), lineTrace(x, col("sma_mid"), `SMA ${applied.sma_mid}`, COLORS.info), lineTrace(x, col("sma_slow"), `SMA ${applied.sma_slow}`, "#c084fc"));
    if (show.ema) data.push(lineTrace(x, col("ema_fast"), `EMA ${applied.macd_fast}`, "#f472b6"), lineTrace(x, col("ema_slow"), `EMA ${applied.macd_slow}`, "#a3e635"));
    if (show.bb) data.push(lineTrace(x, col("bb_upper"), "Bollinger sup.", "#64748b", { line: { color: "#64748b", width: 1, dash: "dot" } } as Partial<Data>),
      lineTrace(x, col("bb_lower"), "Bollinger inf.", "#64748b", { line: { color: "#64748b", width: 1, dash: "dot" }, fill: "tonexty", fillcolor: "rgba(100,116,139,0.07)" } as Partial<Data>));
    if (show.vwap && t.data.has_volume) data.push(lineTrace(x, col("vwap"), "VWAP 20", "#fb923c"));
    if (t.data.has_volume) data.push({ type: "bar", x, y: col("volume"), name: "Volumen", yaxis: "y2", marker: { color: r.map((v, i) => (i && v.close >= r[i - 1].close ? "rgba(47,212,167,0.45)" : "rgba(255,107,129,0.45)")) } } as Data);
    data.push({ ...lineTrace(x, col("rsi"), `RSI ${applied.rsi}`, COLORS.accent), yaxis: "y3" } as Data);
    data.push({ ...lineTrace(x, col("macd"), "MACD", COLORS.info), yaxis: "y4" } as Data, { ...lineTrace(x, col("macd_signal"), "Senal", COLORS.warn), yaxis: "y4" } as Data,
      { type: "bar", x, y: col("macd_hist"), name: "Histograma", yaxis: "y4", marker: { color: col("macd_hist").map((v) => ((v ?? 0) >= 0 ? "rgba(47,212,167,0.6)" : "rgba(255,107,129,0.6)")) } } as Data);
    const cross = t.data.crossovers.filter((c) => c.date >= x[0]);
    if (cross.length) data.push({ type: "scatter", mode: "markers", x: cross.map((c) => c.date), y: cross.map((c) => c.price), name: "Cruces 50/200", yaxis: "y",
      marker: { size: 11, symbol: cross.map((c) => (c.type === "cruce_dorado" ? "triangle-up" : "triangle-down")), color: cross.map((c) => (c.type === "cruce_dorado" ? COLORS.up : COLORS.down)) } } as Data);
    const shapes: Partial<Layout>["shapes"] = [];
    if (show.sr) {
      t.data.support_resistance.supports.forEach((s) => shapes!.push({ type: "line", xref: "paper", x0: 0, x1: 1, yref: "y", y0: s.level, y1: s.level, line: { color: "rgba(47,212,167,0.55)", dash: "dash", width: 1 } }));
      t.data.support_resistance.resistances.forEach((s) => shapes!.push({ type: "line", xref: "paper", x0: 0, x1: 1, yref: "y", y0: s.level, y1: s.level, line: { color: "rgba(255,107,129,0.55)", dash: "dash", width: 1 } }));
    }
    ["70", "30"].forEach((lv) => shapes!.push({ type: "line", xref: "paper", x0: 0, x1: 1, yref: "y3", y0: Number(lv), y1: Number(lv), line: { color: "#2b3744", dash: "dot", width: 1 } }));
    const layout: Partial<Layout> = {
      shapes, showlegend: true, hovermode: "x unified",
      xaxis: { rangeslider: { visible: false }, gridcolor: "#1f2833" },
      yaxis: { domain: [0.47, 1], gridcolor: "#1f2833", title: { text: "Precio" } },
      yaxis2: { domain: [0.36, 0.45], gridcolor: "#1f2833", showticklabels: false, title: { text: "Vol." } },
      yaxis3: { domain: [0.19, 0.34], range: [0, 100], gridcolor: "#1f2833", title: { text: "RSI" } },
      yaxis4: { domain: [0, 0.17], gridcolor: "#1f2833", title: { text: "MACD" } },
      margin: { l: 60, r: 18, t: 40, b: 30 },
    };
    return { data, layout };
  }, [t.data, show, applied]);

  const last = t.data?.rows.at(-1);
  const num = (k: string) => (last?.[k] as number | null | undefined) ?? null;
  return (
    <div className="flex flex-col gap-4">
      <PageHeader title="Analisis tecnico" subtitle="Velas japonesas con indicadores superpuestos y paneles de volumen, RSI y MACD. Parametros configurables; los indicadores se calculan con toda la historia para evitar periodos de calentamiento." />
      <Card>
        <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); setApplied(p); }}>
          <AssetPicker value={symbol} onChange={setSymbol} />
          <Field label="Dias visibles"><select value={p.days} onChange={(e) => setP({ ...p, days: Number(e.target.value) })}>{[90, 180, 365, 730, 1460].map((d) => <option key={d} value={d}>{d}</option>)}</select></Field>
          {(["sma_fast", "sma_mid", "sma_slow", "rsi", "bb_n", "bb_k", "atr", "adx", "mom", "vol", "macd_fast", "macd_slow", "macd_signal"] as const).map((k) => (
            <Field key={k} label={k.replace("_", " ").toUpperCase()}>
              <input type="number" step={k === "bb_k" ? 0.1 : 1} value={p[k]} onChange={(e) => setP({ ...p, [k]: Number(e.target.value) })} className="w-20" />
            </Field>
          ))}
          <Button type="submit" kind="primary">Aplicar</Button>
          <Button onClick={() => { setP(DEFAULTS); setApplied(DEFAULTS); }}>Restablecer</Button>
        </form>
        <div className="mt-3 flex flex-wrap gap-4 text-xs text-muted">
          {(Object.keys(show) as (keyof typeof show)[]).map((k) => (
            <label key={k} className="flex items-center gap-1.5"><input type="checkbox" checked={show[k]} onChange={(e) => setShow({ ...show, [k]: e.target.checked })} />
              {{ sma: "Medias simples", ema: "Medias exponenciales", bb: "Bandas de Bollinger", vwap: "VWAP", sr: "Soportes / resistencias" }[k]}</label>
          ))}
        </div>
      </Card>
      <ErrorBox error={t.error} onRetry={t.reload} />
      {t.loading && !t.data && <Loading />}
      {t.data && fig && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
            <Stat label="Cierre" value={price(last?.close)} sub={dt(last?.date, false)} />
            <Stat label="Tendencia" value={<Badge kind={t.data.trend.trend === "alcista" ? "up" : t.data.trend.trend === "bajista" ? "down" : "info"}>{t.data.trend.trend}</Badge>} sub={t.data.trend.strength ? `fuerza ${t.data.trend.strength}` : "ADX n/d"} />
            <Stat label="RSI" value={num("rsi")?.toFixed(1) ?? "—"} toneClass={(num("rsi") ?? 50) > 70 ? "text-down" : (num("rsi") ?? 50) < 30 ? "text-up" : ""} />
            <Stat label="ADX" value={num("adx")?.toFixed(1) ?? "n/d"} />
            <Stat label="ATR" value={price(num("atr"))} />
            <Stat label="Momentum" value={`${num("momentum")?.toFixed(2) ?? "—"} %`} toneClass={tone(num("momentum"))} />
            <Stat label="Vol. historica" value={pct(num("hist_vol"), 1, false)} />
            <Stat label="1 anio" value={pct(t.data.period_returns["1y"])} toneClass={tone(t.data.period_returns["1y"])} />
          </div>
          <Card title={`${t.data.name} · fuente ${t.data.source}`}>
            <Plot data={fig.data} layout={fig.layout} height={760} />
            {!t.data.has_ohlc && <div className="mt-2"><Note kind="warn">La fuente solo publica cierres: se muestra linea en lugar de velas y no se calculan ATR, ADX ni VWAP.</Note></div>}
          </Card>
          <div className="grid gap-4 lg:grid-cols-3">
            <Card title="Rendimientos por periodo">
              <dl className="grid grid-cols-3 gap-2 text-sm">
                {Object.entries(t.data.period_returns).map(([k, v]) => (
                  <div key={k} className="rounded-md border border-line bg-panel-2 px-2 py-1.5"><dt className="text-[11px] text-faint">{k}</dt><dd className={`num ${tone(v)}`}>{pct(v)}</dd></div>
                ))}
              </dl>
            </Card>
            <Card title="Soportes y resistencias">
              <ul className="text-sm">
                {t.data.support_resistance.resistances.map((s) => <li key={`r${s.level}`} className="flex justify-between py-0.5"><span className="text-down">Resistencia</span><span className="num">{price(s.level)} <span className="text-faint">({s.touches} toques)</span></span></li>)}
                <li className="my-1 border-t border-line" />
                {t.data.support_resistance.supports.map((s) => <li key={`s${s.level}`} className="flex justify-between py-0.5"><span className="text-up">Soporte</span><span className="num">{price(s.level)} <span className="text-faint">({s.touches} toques)</span></span></li>)}
              </ul>
            </Card>
            <Card title="Cruces de medias 50/200 recientes">
              <ul className="text-sm">
                {t.data.crossovers.length === 0 && <li className="text-muted">Sin cruces en la historia disponible.</li>}
                {t.data.crossovers.slice().reverse().map((c) => <li key={c.date} className="flex justify-between py-0.5"><span className={c.type === "cruce_dorado" ? "text-up" : "text-down"}>{c.type === "cruce_dorado" ? "Cruce dorado" : "Cruce de la muerte"}</span><span className="num">{dt(c.date, false)}</span></li>)}
              </ul>
            </Card>
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Card title="Rendimientos mensuales">
              <Plot height={260} data={[{ type: "bar", x: t.data.monthly_returns.map((m) => m.date), y: t.data.monthly_returns.map((m) => m.ret * 100), marker: { color: t.data.monthly_returns.map((m) => (m.ret >= 0 ? COLORS.up : COLORS.down)) }, name: "%" }]} layout={{ yaxis: { ticksuffix: " %" }, hovermode: "x" }} />
            </Card>
            <Card title="Rendimientos anuales y semanales">
              <Plot height={260} data={[{ type: "bar", x: t.data.annual_returns.map((m) => m.date.slice(0, 4)), y: t.data.annual_returns.map((m) => m.ret * 100), name: "Anual", marker: { color: t.data.annual_returns.map((m) => (m.ret >= 0 ? COLORS.up : COLORS.down)) } },
                { type: "box", y: t.data.weekly_returns.map((m) => m.ret * 100), name: "Semanal (dist.)", xaxis: "x2", yaxis: "y2", marker: { color: COLORS.accent } }]}
                layout={{ xaxis: { domain: [0, 0.68], type: "category" }, xaxis2: { domain: [0.75, 1] }, yaxis: { ticksuffix: " %" }, yaxis2: { anchor: "x2", ticksuffix: " %" }, showlegend: false, hovermode: "closest" }} />
            </Card>
          </div>
          <Card title="Que significa cada indicador (y sus limitaciones)">
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {Object.entries(t.data.docs).map(([k, d]) => (
                <div key={k} className="rounded-lg border border-line bg-panel-2 p-3">
                  <h3 className="text-sm font-medium">{d.nombre}</h3>
                  <p className="mt-1 text-xs leading-relaxed text-muted">{d.significado}</p>
                  <p className="mt-1.5 text-xs leading-relaxed text-warn/90">Limitacion: {d.limitaciones}</p>
                </div>
              ))}
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
