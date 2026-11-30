"use client";

import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import DataTable from "@/components/DataTable";
import Plot, { COLORS } from "@/components/Plot";
import { AssetPicker } from "@/components/finance";
import { Badge, Button, Card, ErrorBox, Field, Loading, Note, PageHeader, SourceTag, Stat, Tabs } from "@/components/ui";
import { apiSend, useApi } from "@/lib/api";
import { CLASS_LABEL, dt, money, num, pct, price, tone } from "@/lib/format";

type Holding = { asset_id: number; symbol: string; name: string; asset_class: string; sector: string | null; quantity: number; avg_cost: number; cost_usd: number;
  price: number | null; price_as_of: string | null; price_source: string | null; price_type: string | null; value_usd: number | null; unrealized_usd: number | null; unrealized_pct: number | null; weight: number };
type Summary = { fx_usd_gtq: number | null; fx_date: string | null; fx_source: string | null; total_value_usd: number; total_value_gtq: number | null; total_cost_usd: number;
  unrealized_usd: number; unrealized_pct: number | null; realized_usd: number; fees_usd: number; invested_usd: number; holdings: Holding[];
  allocation_by_class: Record<string, number>; allocation_by_sector: Record<string, number>; concentration: { hhi: number; effective_n: number; max_weight: number; level: string }; transactions: number };
type Txn = { id: number; symbol: string; side: string; quantity: number; price: number; fee: number; currency: string; trade_date: string; notes: string | null };
type Hist = { series: { date: string; value_usd: number; value_gtq: number | null; twr: number; benchmark: number | null }[]; benchmark: string; twr_total?: number; benchmark_total?: number | null; volatility?: number; max_drawdown?: number; sharpe?: number };

export default function Portafolio() {
  const [tab, setTab] = useState<"resumen" | "operaciones" | "escenarios" | "rebalanceo">("resumen");
  const s = useApi<Summary>("/api/portfolio/summary");
  const tx = useApi<Txn[]>("/api/portfolio/transactions");
  const [bench, setBench] = useState("SPX");
  const h = useApi<Hist>(`/api/portfolio/history?benchmark=${bench}`);
  const reload = () => { s.reload(); tx.reload(); h.reload(); };
  return (
    <div className="flex flex-col gap-4">
      <PageHeader title="Portafolio personal" subtitle="Registro manual de operaciones (sin conexion a bancos ni exchanges). Costo promedio ponderado, P&L realizado y no realizado, rentabilidad en USD y GTQ." />
      {s.error && <ErrorBox error={s.error} />}
      {s.data && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
          <Stat label="Valor (USD)" value={money(s.data.total_value_usd)} />
          <Stat label="Valor (GTQ)" value={money(s.data.total_value_gtq, "GTQ")} sub={s.data.fx_usd_gtq ? `Q${num(s.data.fx_usd_gtq, 4)} · ${s.data.fx_source} ${dt(s.data.fx_date, false)}` : "Sin tipo de cambio"} />
          <Stat label="Capital invertido" value={money(s.data.invested_usd)} sub={`Costo vigente ${money(s.data.total_cost_usd)}`} />
          <Stat label="No realizado" value={money(s.data.unrealized_usd)} toneClass={tone(s.data.unrealized_usd)} sub={pct(s.data.unrealized_pct)} />
          <Stat label="Realizado" value={money(s.data.realized_usd)} toneClass={tone(s.data.realized_usd)} sub={`Comisiones ${money(s.data.fees_usd)}`} />
          <Stat label="Concentracion" value={s.data.concentration.level} sub={`HHI ${num(s.data.concentration.hhi, 3)} · ${num(s.data.concentration.effective_n, 1)} posiciones efectivas`} />
        </div>
      )}
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "resumen", label: "Posiciones e historial" }, { id: "operaciones", label: "Operaciones" }, { id: "escenarios", label: "Escenarios" }, { id: "rebalanceo", label: "Rebalanceo hipotetico" }]} />
      {tab === "resumen" && s.data && (
        <>
          <Card title="Posiciones">
            <DataTable filename="posiciones" rows={s.data.holdings} empty="Sin posiciones: registre una operacion en la pestania Operaciones." columns={[
              { key: "symbol", label: "Activo", render: (r) => <span className="font-medium">{r.symbol}</span> },
              { key: "asset_class", label: "Clase", value: (r) => CLASS_LABEL[r.asset_class] }, { key: "quantity", label: "Cantidad", align: "right", render: (r) => num(r.quantity, 6) },
              { key: "avg_cost", label: "Costo medio", align: "right", render: (r) => price(r.avg_cost) },
              { key: "price", label: "Precio", align: "right", render: (r) => <span title={`${r.price_source} ${r.price_as_of}`}>{price(r.price)}</span> },
              { key: "value_usd", label: "Valor USD", align: "right", render: (r) => money(r.value_usd) },
              { key: "unrealized_usd", label: "No realizado", align: "right", render: (r) => <span className={tone(r.unrealized_usd)}>{money(r.unrealized_usd)} ({pct(r.unrealized_pct)})</span> },
              { key: "weight", label: "Peso", align: "right", render: (r) => pct(r.weight, 1, false) },
              { key: "price_as_of", label: "Dato", hideOnMobile: true, render: (r) => <SourceTag type={r.price_type} asOf={r.price_as_of} /> },
            ]} />
          </Card>
          <div className="grid gap-4 lg:grid-cols-2">
            <Card title="Distribucion por clase de activo"><Pie data={Object.fromEntries(Object.entries(s.data.allocation_by_class).map(([k, v]) => [CLASS_LABEL[k] ?? k, v]))} /></Card>
            <Card title="Exposicion por sector"><Pie data={s.data.allocation_by_sector} /></Card>
          </div>
          <Card title="Historial del portafolio vs indice de referencia (rendimiento ponderado por tiempo)" actions={
            <select value={bench} onChange={(e) => setBench(e.target.value)}><option value="SPX">S&P 500</option><option value="IXIC">Nasdaq</option><option value="BTC">Bitcoin</option></select>}>
            {h.data?.series.length ? (
              <>
                <Plot height={340} data={[
                  { type: "scatter", mode: "lines", x: h.data.series.map((p) => p.date), y: h.data.series.map((p) => p.twr * 100), name: "Portafolio (TWR)", line: { color: COLORS.accent, width: 1.6 } },
                  { type: "scatter", mode: "lines", x: h.data.series.map((p) => p.date), y: h.data.series.map((p) => (p.benchmark === null ? null : p.benchmark * 100)), name: h.data.benchmark, line: { color: COLORS.muted, width: 1.2 } },
                  { type: "scatter", mode: "lines", x: h.data.series.map((p) => p.date), y: h.data.series.map((p) => p.value_usd), name: "Valor USD", yaxis: "y2", line: { color: COLORS.up, width: 1, dash: "dot" } },
                ]} layout={{ yaxis: { ticksuffix: " %", title: { text: "Rendimiento" } }, yaxis2: { overlaying: "y", side: "right", title: { text: "USD" }, showgrid: false } }} />
                <p className="mt-2 text-xs text-muted">TWR total {pct(h.data.twr_total)} · {h.data.benchmark} {pct(h.data.benchmark_total)} · volatilidad {pct(h.data.volatility, 1, false)} · max. drawdown {pct(h.data.max_drawdown)} · Sharpe {num(h.data.sharpe)}</p>
              </>
            ) : <p className="text-sm text-muted">Sin historial: registre operaciones.</p>}
          </Card>
        </>
      )}
      {tab === "operaciones" && <Operations txns={tx.data} onChange={reload} />}
      {tab === "escenarios" && <Scenarios />}
      {tab === "rebalanceo" && s.data && <Rebalance holdings={s.data.holdings} />}
    </div>
  );
}

function Pie({ data }: { data: Record<string, number> }) {
  const e = Object.entries(data).filter(([, v]) => v > 0);
  if (!e.length) return <p className="text-sm text-muted">Sin posiciones.</p>;
  return <Plot height={280} data={[{ type: "pie", labels: e.map((x) => x[0]), values: e.map((x) => x[1]), hole: 0.55, marker: { colors: COLORS.series }, textinfo: "label+percent", sort: false }]} layout={{ showlegend: false, margin: { l: 10, r: 10, t: 10, b: 10 }, hovermode: "closest" }} />;
}

function Operations({ txns, onChange }: { txns: Txn[] | null; onChange: () => void }) {
  const [f, setF] = useState({ symbol: "BTC", side: "buy", quantity: "", price: "", fee: "0", trade_date: new Date().toISOString().slice(0, 10), notes: "" });
  const [err, setErr] = useState<string | null>(null);
  const add = async () => {
    setErr(null);
    try { await apiSend("/api/portfolio/transactions", "POST", { ...f, quantity: Number(f.quantity), price: Number(f.price), fee: Number(f.fee), notes: f.notes || null }); setF({ ...f, quantity: "", price: "", notes: "" }); onChange(); }
    catch (e) { setErr((e as Error).message); }
  };
  const del = async (id: number) => {
    if (!window.confirm("Eliminar esta operacion del registro? La accion queda en la bitacora de auditoria.")) return;
    try { await apiSend(`/api/portfolio/transactions/${id}`, "DELETE"); onChange(); } catch (e) { setErr((e as Error).message); }
  };
  return (
    <div className="flex flex-col gap-4">
      <Card title="Registrar operacion">
        <div className="flex flex-wrap items-end gap-3">
          <AssetPicker value={f.symbol} onChange={(s) => setF({ ...f, symbol: s })} />
          <Field label="Tipo"><select value={f.side} onChange={(e) => setF({ ...f, side: e.target.value })}><option value="buy">Compra</option><option value="sell">Venta</option></select></Field>
          <Field label="Cantidad"><input type="number" step="any" value={f.quantity} onChange={(e) => setF({ ...f, quantity: e.target.value })} className="w-28" /></Field>
          <Field label="Precio unitario"><input type="number" step="any" value={f.price} onChange={(e) => setF({ ...f, price: e.target.value })} className="w-28" /></Field>
          <Field label="Comision"><input type="number" step="any" value={f.fee} onChange={(e) => setF({ ...f, fee: e.target.value })} className="w-24" /></Field>
          <Field label="Fecha"><input type="date" value={f.trade_date} max={new Date().toISOString().slice(0, 10)} onChange={(e) => setF({ ...f, trade_date: e.target.value })} /></Field>
          <Field label="Nota"><input value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} maxLength={500} /></Field>
          <Button kind="primary" onClick={add} disabled={!f.quantity || !f.price}><Plus className="h-4 w-4" />Registrar</Button>
        </div>
        {err && <div className="mt-3"><ErrorBox error={{ message: err }} /></div>}
        <div className="mt-3"><Note>El precio se registra en la moneda del activo (USD; criptomonedas en USDT). Las ventas no pueden superar la tenencia acumulada.</Note></div>
      </Card>
      <Card title="Operaciones registradas">
        {!txns ? <Loading /> : <DataTable filename="operaciones_portafolio" rows={txns} columns={[
          { key: "trade_date", label: "Fecha", render: (t) => dt(t.trade_date, false) }, { key: "symbol", label: "Activo" },
          { key: "side", label: "Tipo", render: (t) => <Badge kind={t.side === "buy" ? "up" : "down"}>{t.side === "buy" ? "compra" : "venta"}</Badge> },
          { key: "quantity", label: "Cantidad", align: "right", render: (t) => num(t.quantity, 6) }, { key: "price", label: "Precio", align: "right", render: (t) => price(t.price) },
          { key: "fee", label: "Comision", align: "right", render: (t) => money(t.fee) }, { key: "total", label: "Total", align: "right", value: (t) => t.quantity * t.price, render: (t) => money(t.quantity * t.price) },
          { key: "notes", label: "Nota", hideOnMobile: true },
          { key: "actions", label: "", render: (t) => <button aria-label="Eliminar operacion" onClick={() => del(t.id)} className="text-muted hover:text-down"><Trash2 className="h-4 w-4" /></button> },
        ]} />}
      </Card>
    </div>
  );
}

function Scenarios() {
  const [shocks, setShocks] = useState<Record<string, number>>({ crypto: -30, stock: -15, etf: -12, index: -15, commodity: 5, fx: 0 });
  const [res, setRes] = useState<{ value_before: number; value_after: number; pnl: number; pnl_pct: number | null; positions: { symbol: string; shock: number; value_before: number; value_after: number }[] } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const run = async () => {
    setErr(null);
    try { setRes(await apiSend("/api/portfolio/scenario", "POST", { shocks_by_class: Object.fromEntries(Object.entries(shocks).map(([k, v]) => [k, v / 100])) })); }
    catch (e) { setErr((e as Error).message); }
  };
  return (
    <Card title="Simulacion de escenarios por clase de activo">
      <div className="flex flex-wrap items-end gap-3">
        {Object.entries(shocks).map(([k, v]) => <Field key={k} label={`${CLASS_LABEL[k]} %`}><input type="number" value={v} onChange={(e) => setShocks({ ...shocks, [k]: Number(e.target.value) })} className="w-24" /></Field>)}
        <Button kind="primary" onClick={run}>Simular</Button>
      </div>
      {err && <div className="mt-3"><ErrorBox error={{ message: err }} /></div>}
      {res && (
        <div className="mt-4 flex flex-col gap-3">
          <div className="grid grid-cols-3 gap-3"><Stat label="Antes" value={money(res.value_before)} /><Stat label="Despues" value={money(res.value_after)} /><Stat label="Impacto" value={money(res.pnl)} toneClass={tone(res.pnl)} sub={pct(res.pnl_pct)} /></div>
          <Plot height={260} data={[{ type: "bar", x: res.positions.map((p) => p.symbol), y: res.positions.map((p) => p.value_after - p.value_before), marker: { color: res.positions.map((p) => (p.value_after >= p.value_before ? COLORS.up : COLORS.down)) } }]} layout={{ yaxis: { title: { text: "Impacto USD" } }, hovermode: "closest" }} />
        </div>
      )}
    </Card>
  );
}

function Rebalance({ holdings }: { holdings: Holding[] }) {
  const [targets, setTargets] = useState<Record<string, number>>(() => Object.fromEntries(holdings.map((h) => [h.symbol, Math.round(h.weight * 100)])));
  const [extra, setExtra] = useState("ETH");
  const [res, setRes] = useState<{ total_value_usd: number; trades: { symbol: string; current_weight: number; target_weight: number; trade_value_usd: number; action: string; quantity: number | null; est_fee: number }[]; total_fees: number; note: string } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const sum = Object.values(targets).reduce((a, b) => a + b, 0);
  const run = async () => {
    setErr(null);
    try { setRes(await apiSend("/api/portfolio/rebalance", "POST", { targets: Object.fromEntries(Object.entries(targets).map(([k, v]) => [k, v / 100])) })); }
    catch (e) { setErr((e as Error).message); }
  };
  return (
    <Card title="Rebalanceo hipotetico hacia pesos objetivo">
      <div className="flex flex-wrap items-end gap-3">
        {Object.entries(targets).map(([k, v]) => <Field key={k} label={`${k} %`}><input type="number" value={v} onChange={(e) => setTargets({ ...targets, [k]: Number(e.target.value) })} className="w-20" /></Field>)}
        <AssetPicker label="Agregar activo" value={extra} onChange={setExtra} />
        <Button onClick={() => setTargets({ ...targets, [extra]: 0 })}>Agregar</Button>
        <span className={`num text-sm ${Math.abs(sum - 100) > 1 ? "text-down" : "text-up"}`}>Suma {sum} %</span>
        <Button kind="primary" onClick={run} disabled={Math.abs(sum - 100) > 1}>Calcular</Button>
      </div>
      {err && <div className="mt-3"><ErrorBox error={{ message: err }} /></div>}
      {res && (
        <div className="mt-4">
          <DataTable filename="rebalanceo" searchable={false} rows={res.trades} columns={[
            { key: "symbol", label: "Activo" }, { key: "current_weight", label: "Peso actual", align: "right", render: (t) => pct(t.current_weight, 1, false) },
            { key: "target_weight", label: "Objetivo", align: "right", render: (t) => pct(t.target_weight, 1, false) },
            { key: "action", label: "Accion", render: (t) => <Badge kind={t.action === "comprar" ? "up" : t.action === "vender" ? "down" : "muted"}>{t.action}</Badge> },
            { key: "trade_value_usd", label: "Monto USD", align: "right", render: (t) => money(t.trade_value_usd) },
            { key: "quantity", label: "Cantidad aprox.", align: "right", render: (t) => num(t.quantity, 6) }, { key: "est_fee", label: "Comision est.", align: "right", render: (t) => money(t.est_fee) },
          ]} />
          <p className="mt-2 text-xs text-muted">{res.note} Comisiones estimadas: {money(res.total_fees)}.</p>
        </div>
      )}
    </Card>
  );
}
