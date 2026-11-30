"use client";

import { useState } from "react";
import MarketClass from "@/components/MarketClass";
import Plot, { COLORS } from "@/components/Plot";
import { Card, Loading, Note, PageHeader, Tabs } from "@/components/ui";
import { useApi } from "@/lib/api";
import { dt, num } from "@/lib/format";

const EQUITY = ["stock", "etf", "index"];
const OTHER = ["commodity", "fx"];

type Macro = { series: { code: string; name: string; category: string; unit: string; frequency: string; fred_code: string; latest: number | null; latest_date: string | null }[];
  history?: { date: string; value: number }[]; yoy_inflation?: { date: string; value: number }[] };

export default function Acciones() {
  const [tab, setTab] = useState<"acciones" | "materias" | "macro" | "fx">("acciones");
  return (
    <div className="flex flex-col gap-4">
      <PageHeader title="Acciones, indices y macroeconomia" subtitle="Acciones y ETF (Twelve Data, cierre diario), indices S&P 500 / Nasdaq / Dow Jones (FRED, solo cierre), materias primas, divisas e indicadores macro." />
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "acciones", label: "Acciones, ETF e indices" }, { id: "materias", label: "Materias primas y divisas" }, { id: "macro", label: "Indicadores macro" }, { id: "fx", label: "USD / GTQ" }]} />
      {tab === "acciones" && <MarketClass classes={EQUITY} />}
      {tab === "materias" && <MarketClass classes={OTHER} />}
      {tab === "macro" && <MacroPanel />}
      {tab === "fx" && <FxPanel />}
      <Note>Los indices de FRED publican solo el cierre (sin apertura, maximo, minimo ni volumen); por eso algunos indicadores como ATR o VWAP no estan disponibles para ellos. Los mercados de EE. UU. no cotizan fines de semana ni feriados NYSE.</Note>
    </div>
  );
}

function MacroPanel() {
  const [code, setCode] = useState("CPI");
  const m = useApi<Macro>(`/api/markets/macro?code=${code}`);
  if (!m.data) return <Loading />;
  const s = m.data.series.find((x) => x.code === code);
  return (
    <div className="grid gap-4 xl:grid-cols-[380px_1fr]">
      <Card title="Series (FRED)" pad={false}>
        <ul className="divide-y divide-line text-sm">
          {m.data.series.map((x) => (
            <li key={x.code}><button onClick={() => setCode(x.code)} className={`flex w-full justify-between px-4 py-2 text-left hover:bg-panel-2 ${x.code === code ? "bg-accent/10" : ""}`}>
              <span className="flex flex-col"><span>{x.name}</span><span className="text-[11px] text-faint">{x.category} · {x.frequency} · {x.fred_code}</span></span>
              <span className="flex flex-col items-end"><span className="num">{num(x.latest)}</span><span className="text-[11px] text-faint">{dt(x.latest_date, false)}</span></span>
            </button></li>
          ))}
        </ul>
      </Card>
      <div className="flex flex-col gap-4">
        <Card title={`${s?.name ?? code} (${s?.unit ?? ""})`}>
          {m.data.history ? <Plot height={340} data={[{ type: "scatter", mode: "lines", x: m.data.history.map((h) => h.date), y: m.data.history.map((h) => h.value), line: { color: COLORS.accent, width: 1.5 }, name: code }]} /> : <Loading />}
        </Card>
        {m.data.yoy_inflation && (
          <Card title="Inflacion interanual calculada (variacion 12 meses del indice)">
            <Plot height={260} data={[{ type: "bar", x: m.data.yoy_inflation.map((h) => h.date), y: m.data.yoy_inflation.map((h) => h.value * 100), marker: { color: COLORS.warn }, name: "% a/a" }]} layout={{ yaxis: { ticksuffix: " %" } }} />
          </Card>
        )}
      </div>
    </div>
  );
}

function FxPanel() {
  const [days, setDays] = useState(730);
  const fx = useApi<{ rows: { date: string; rate: number; source: string }[]; description: string }>(`/api/markets/fx?days=${days}`);
  return (
    <Card title="Tipo de cambio de referencia USD/GTQ" actions={
      <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
        <option value={90}>3 meses</option><option value={365}>1 anio</option><option value={730}>2 anios</option><option value={1825}>5 anios</option>
      </select>}>
      {fx.data ? (
        <>
          <Plot height={360} data={[{ type: "scatter", mode: "lines", x: fx.data.rows.map((r) => r.date), y: fx.data.rows.map((r) => r.rate), line: { color: COLORS.up, width: 1.5 }, name: "GTQ por USD" }]} layout={{ yaxis: { tickformat: ".4f" } }} />
          <p className="mt-2 text-xs text-faint">Fuente: {fx.data.rows.at(-1)?.source}. Ultimo dato: {dt(fx.data.rows.at(-1)?.date, false)} = Q{num(fx.data.rows.at(-1)?.rate, 5)}. Se usa para convertir el portafolio a quetzales.</p>
        </>
      ) : <Loading />}
    </Card>
  );
}
