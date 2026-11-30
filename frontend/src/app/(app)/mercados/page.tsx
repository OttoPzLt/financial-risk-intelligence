"use client";

import { Plus, Search } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import DataTable from "@/components/DataTable";
import Plot, { COLORS } from "@/components/Plot";
import { type AssetRow, dailyChange } from "@/components/finance";
import { Badge, Button, Card, ErrorBox, Field, Loading, Note, PageHeader, SourceTag, Tabs } from "@/components/ui";
import { apiGet, apiSend, useApi } from "@/lib/api";
import { CLASS_LABEL, compact, dt, pct, price, tone } from "@/lib/format";

type Source = { code: string; name: string; license_note: string; requires_key: boolean; rate_limit_per_min: number | null;
  daily_limit: number | null; data_latency: string; enabled: boolean; calls_today: number; errors_today: number; assets: number };
type Compare = { series: Record<string, { date: string; value: number }[]>; stats: { symbol: string; return: number; volatility: number; sharpe: number; max_drawdown: number }[] };

export default function Mercados() {
  const [tab, setTab] = useState<"activos" | "comparar" | "agregar" | "fuentes">("activos");
  const [cls, setCls] = useState("");
  const [inactive, setInactive] = useState(false);
  const assets = useApi<AssetRow[]>(`/api/markets/assets?include_inactive=${inactive}${cls ? `&asset_class=${cls}` : ""}`);
  return (
    <div>
      <PageHeader title="Explorador de mercados" subtitle="Todos los activos con su fuente, tipo de dato (tiempo real, retrasado o cierre) y fecha de actualizacion. Agregue nuevos activos validados contra la fuente." />
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "activos", label: "Activos" }, { id: "comparar", label: "Comparar" }, { id: "agregar", label: "Agregar activo" }, { id: "fuentes", label: "Fuentes y licencias" }]} />
      {tab === "activos" && (
        <Card>
          <div className="mb-3 flex flex-wrap items-end gap-3">
            <Field label="Clase">
              <select value={cls} onChange={(e) => setCls(e.target.value)}>
                <option value="">Todas</option>
                {Object.entries(CLASS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </Field>
            <label className="flex items-center gap-2 text-xs text-muted"><input type="checkbox" checked={inactive} onChange={(e) => setInactive(e.target.checked)} /> Incluir inactivos</label>
          </div>
          {assets.loading && !assets.data ? <Loading /> : <ErrorBox error={assets.error} onRetry={assets.reload} />}
          {assets.data && (
            <DataTable filename="activos" rows={assets.data} initialSort={{ key: "asset_class", dir: "asc" }} columns={[
              { key: "symbol", label: "Simbolo", render: (r) => <Link className="font-medium hover:text-accent" href={`/analisis-tecnico?symbol=${r.symbol}`}>{r.symbol}</Link> },
              { key: "name", label: "Nombre", hideOnMobile: true },
              { key: "asset_class", label: "Clase", value: (r) => CLASS_LABEL[r.asset_class], },
              { key: "price", label: "Precio", align: "right", render: (r) => <>{price(r.price)} <span className="text-[10px] text-faint">{r.currency}</span></> },
              { key: "chg", label: "Var. dia", align: "right", value: (r) => dailyChange(r), render: (r) => <span className={tone(dailyChange(r))}>{pct(dailyChange(r))}</span> },
              { key: "market_cap", label: "Cap. mercado", align: "right", hideOnMobile: true, render: (r) => compact(r.market_cap) },
              { key: "price_as_of", label: "Actualizacion", hideOnMobile: true, render: (r) => <SourceTag source={r.price_source} type={r.price_type} asOf={r.price_as_of} /> },
              { key: "last_daily_date", label: "Ultima vela", hideOnMobile: true, render: (r) => dt(r.last_daily_date, false) },
              { key: "is_active", label: "Estado", render: (r) => <ToggleActive row={r} onDone={assets.reload} /> },
            ]} />
          )}
        </Card>
      )}
      {tab === "comparar" && <CompareTool />}
      {tab === "agregar" && <AddAsset onAdded={() => { assets.reload(); setTab("activos"); }} />}
      {tab === "fuentes" && <Sources />}
    </div>
  );
}

function ToggleActive({ row, onDone }: { row: AssetRow; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  return (
    <button disabled={busy} title="Activar / desactivar seguimiento" onClick={async () => {
      setBusy(true);
      try { await apiSend(`/api/markets/assets/${row.symbol}`, "PATCH", { is_active: !row.is_active }); onDone(); } finally { setBusy(false); }
    }}>
      <Badge kind={row.is_active ? "up" : "muted"}>{row.is_active ? "activo" : "inactivo"}</Badge>
    </button>
  );
}

function CompareTool() {
  const [symbols, setSymbols] = useState("BTC,ETH,SPX,IXIC");
  const [start, setStart] = useState(() => new Date(Date.now() - 365 * 864e5).toISOString().slice(0, 10));
  const [q, setQ] = useState(`/api/markets/compare?symbols=BTC,ETH,SPX,IXIC&start=${start}`);
  const res = useApi<Compare>(q);
  return (
    <div className="flex flex-col gap-4">
      <Card>
        <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); setQ(`/api/markets/compare?symbols=${encodeURIComponent(symbols)}&start=${start}`); }}>
          <Field label="Simbolos (separados por coma, max. 8)"><input value={symbols} onChange={(e) => setSymbols(e.target.value.toUpperCase())} className="w-72" /></Field>
          <Field label="Desde"><input type="date" value={start} onChange={(e) => setStart(e.target.value)} /></Field>
          <Button type="submit" kind="primary">Comparar</Button>
        </form>
      </Card>
      <ErrorBox error={res.error} />
      {res.data && (
        <>
          <Card title="Rendimiento normalizado (base 100)">
            <Plot height={380} data={Object.entries(res.data.series).map(([s, pts], i) => ({ type: "scatter", mode: "lines", name: s,
              x: pts.map((p) => p.date), y: pts.map((p) => p.value), line: { width: 1.5, color: COLORS.series[i % 10] } }))} />
          </Card>
          <Card title="Estadisticas del periodo">
            <DataTable filename="comparacion" searchable={false} rows={res.data.stats} columns={[
              { key: "symbol", label: "Activo" },
              { key: "return", label: "Rendimiento", align: "right", render: (r) => <span className={tone(r.return)}>{pct(r.return)}</span> },
              { key: "volatility", label: "Volatilidad anual", align: "right", render: (r) => pct(r.volatility, 1, false) },
              { key: "sharpe", label: "Sharpe (rf=0)", align: "right", render: (r) => r.sharpe?.toFixed(2) ?? "—" },
              { key: "max_drawdown", label: "Max. drawdown", align: "right", render: (r) => <span className="text-down">{pct(r.max_drawdown)}</span> },
            ]} />
          </Card>
        </>
      )}
    </div>
  );
}

type SearchHit = { id?: string; symbol: string; name: string; exchange?: string; type?: string; currency?: string; rank?: number | null };

function AddAsset({ onAdded }: { onAdded: () => void }) {
  const [source, setSource] = useState<"coingecko" | "twelvedata">("coingecko");
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<SearchHit[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [form, setForm] = useState({ symbol: "", name: "", asset_class: "crypto", source_code: "binance", source_symbol: "", currency: "USDT", sector: "", exchange: "", coingecko_id: "" });
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<string | null>(null);

  const search = async () => {
    setErr(null);
    try { setHits(await apiGet<SearchHit[]>(`/api/markets/search?q=${encodeURIComponent(q)}&source=${source}`)); }
    catch (e) { setErr((e as Error).message); }
  };
  const pick = (h: SearchHit) => {
    if (source === "coingecko") {
      setForm({ ...form, symbol: h.symbol, name: h.name, asset_class: "crypto", source_code: "binance", source_symbol: `${h.symbol}USDT`, currency: "USDT", coingecko_id: h.id ?? "", sector: "Criptomoneda", exchange: "Binance" });
    } else {
      const cls = (h.type ?? "").toLowerCase().includes("etf") ? "etf" : "stock";
      setForm({ ...form, symbol: h.symbol.replace("/", ""), name: h.name, asset_class: cls, source_code: "twelvedata", source_symbol: h.symbol, currency: h.currency ?? "USD", exchange: h.exchange ?? "", coingecko_id: "", sector: "" });
    }
  };
  const submit = async () => {
    setBusy(true); setErr(null); setResult(null);
    try {
      const body = { ...form, sector: form.sector || null, exchange: form.exchange || null, coingecko_id: form.coingecko_id || null };
      const r = await apiSend<{ initial_load: { status: string; rows_loaded: number; error: string | null } }>("/api/markets/assets", "POST", body);
      setResult(`Activo agregado. Carga inicial: ${r.initial_load.status}, ${r.initial_load.rows_loaded} velas.${r.initial_load.error ? " " + r.initial_load.error : ""}`);
      onAdded();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="1. Buscar en la fuente">
        <div className="flex flex-wrap items-end gap-2">
          <Field label="Fuente de busqueda">
            <select value={source} onChange={(e) => setSource(e.target.value as "coingecko" | "twelvedata")}>
              <option value="coingecko">CoinGecko (criptomonedas)</option>
              <option value="twelvedata">Twelve Data (acciones / ETF)</option>
            </select>
          </Field>
          <Field label="Nombre o simbolo"><input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && search()} /></Field>
          <Button onClick={search}><Search className="h-4 w-4" />Buscar</Button>
        </div>
        {hits && (
          <ul className="mt-3 max-h-80 divide-y divide-line overflow-y-auto rounded-lg border border-line text-sm">
            {hits.length === 0 && <li className="p-3 text-muted">Sin resultados</li>}
            {hits.map((h, i) => (
              <li key={i}><button className="flex w-full justify-between px-3 py-2 text-left hover:bg-panel-2" onClick={() => pick(h)}>
                <span><b>{h.symbol}</b> · {h.name}</span><span className="text-xs text-faint">{h.exchange ?? (h.rank ? `#${h.rank}` : "")} {h.type ?? ""}</span>
              </button></li>
            ))}
          </ul>
        )}
        <div className="mt-3"><Note>Criptomonedas: el historial y la cotizacion se obtienen de Binance (par contra USDT) y la capitalizacion de CoinGecko. Acciones/ETF requieren una clave gratuita de Twelve Data. Indices y series pueden agregarse con el codigo de FRED.</Note></div>
      </Card>
      <Card title="2. Confirmar datos del activo">
        <div className="grid grid-cols-2 gap-3">
          <Field label="Simbolo interno"><input value={form.symbol} onChange={(e) => setForm({ ...form, symbol: e.target.value.toUpperCase() })} /></Field>
          <Field label="Nombre"><input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <Field label="Clase">
            <select value={form.asset_class} onChange={(e) => setForm({ ...form, asset_class: e.target.value })}>
              {Object.entries(CLASS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </Field>
          <Field label="Fuente de precios">
            <select value={form.source_code} onChange={(e) => setForm({ ...form, source_code: e.target.value })}>
              <option value="binance">Binance</option><option value="twelvedata">Twelve Data</option><option value="fred">FRED</option>
            </select>
          </Field>
          <Field label="Simbolo en la fuente" hint="Ej.: AVAXUSDT, IBM, DEXJPUS"><input value={form.source_symbol} onChange={(e) => setForm({ ...form, source_symbol: e.target.value.toUpperCase() })} /></Field>
          <Field label="Moneda"><input value={form.currency} onChange={(e) => setForm({ ...form, currency: e.target.value.toUpperCase() })} /></Field>
          <Field label="Sector (opcional)"><input value={form.sector} onChange={(e) => setForm({ ...form, sector: e.target.value })} /></Field>
          <Field label="ID CoinGecko (opcional)"><input value={form.coingecko_id} onChange={(e) => setForm({ ...form, coingecko_id: e.target.value })} /></Field>
        </div>
        <div className="mt-4 flex items-center gap-3">
          <Button kind="primary" onClick={submit} disabled={busy || !form.symbol || !form.source_symbol || !form.name}><Plus className="h-4 w-4" />{busy ? "Validando y cargando..." : "Agregar y cargar historia"}</Button>
        </div>
        {err && <div className="mt-3"><ErrorBox error={{ message: err }} /></div>}
        {result && <p className="mt-3 text-sm text-up">{result}</p>}
      </Card>
    </div>
  );
}

function Sources() {
  const s = useApi<Source[]>("/api/markets/sources");
  if (!s.data) return s.error ? <ErrorBox error={s.error} /> : <Loading />;
  return (
    <Card>
      <DataTable filename="fuentes" rows={s.data} columns={[
        { key: "name", label: "Fuente", render: (r) => <span className="font-medium">{r.name}</span> },
        { key: "data_latency", label: "Latencia", render: (r) => <SourceTag type={r.data_latency} /> },
        { key: "rate_limit_per_min", label: "Limite/min", align: "right" },
        { key: "daily_limit", label: "Limite/dia", align: "right", render: (r) => r.daily_limit ?? "—" },
        { key: "calls_today", label: "Llamadas hoy", align: "right" },
        { key: "assets", label: "Activos", align: "right" },
        { key: "enabled", label: "Estado", render: (r) => <Badge kind={r.enabled ? "up" : "muted"}>{r.enabled ? "habilitada" : "deshabilitada"}</Badge> },
        { key: "license_note", label: "Licencia y condiciones", render: (r) => <span className="text-xs text-muted">{r.license_note}</span> },
      ]} />
    </Card>
  );
}
