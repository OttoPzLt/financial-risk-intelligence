"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import Plot from "@/components/Plot";
import { type AssetRow, candleTrace, dailyChange, type OhlcRow } from "@/components/finance";
import { Badge, Card, ErrorBox, Loading, SourceTag, Stat } from "@/components/ui";
import { useApi } from "@/lib/api";
import { compact, dt, pct, price, tone } from "@/lib/format";

type Detail = {
  symbol: string; name: string; source: string; history_points: number; first_date: string; last_date: string;
  period_returns: Record<string, number | null>; volatility_30d: number | null; volatility_1y: number | null;
  max_drawdown: { max_drawdown: number; peak_date: string; trough_date: string; current_drawdown: number };
  high_52w: number; low_52w: number; source_license: string; data_latency: string; price: number | null;
  price_as_of: string | null; price_type: string | null; price_source: string | null; market_cap: number | null;
};

export default function MarketClass({ classes }: { classes: string[] }) {
  const { data, error, loading, reload } = useApi<AssetRow[]>("/api/markets/assets");
  const list = useMemo(() => (data ?? []).filter((a) => classes.includes(a.asset_class)), [data, classes]);
  const [picked, setSel] = useState<string | null>(null);
  // estado derivado: por defecto el primer activo que ya tiene precio
  const sel = picked ?? (list.find((a) => a.price !== null) ?? list[0])?.symbol ?? null;
  const detail = useApi<Detail>(sel ? `/api/markets/assets/${sel}` : null);
  const [start] = useState(() => new Date(Date.now() - 400 * 864e5).toISOString().slice(0, 10));
  const prices = useApi<{ rows: OhlcRow[] }>(sel ? `/api/markets/assets/${sel}/prices?start=${start}` : null);

  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  return (
    <div className="grid gap-5 xl:grid-cols-[360px_1fr]">
      <Card title="Activos" pad={false}>
        <ul className="divide-y divide-line">
          {list.map((a) => (
            <li key={a.symbol}>
              <button onClick={() => setSel(a.symbol)} className={`flex w-full items-center justify-between px-4 py-2.5 text-left text-sm hover:bg-panel-2 ${sel === a.symbol ? "bg-accent/10" : ""}`}>
                <span className="flex flex-col">
                  <span className="font-medium">{a.symbol}</span>
                  <span className="text-[11px] text-faint">{a.name}</span>
                </span>
                <span className="flex flex-col items-end">
                  <span className="num">{price(a.price)}</span>
                  <span className={`num text-xs ${tone(dailyChange(a))}`}>{pct(dailyChange(a))}</span>
                </span>
              </button>
            </li>
          ))}
          {list.length === 0 && <li className="p-4 text-sm text-muted">No hay activos de esta categoria.</li>}
        </ul>
      </Card>
      <div className="flex min-w-0 flex-col gap-4">
        {detail.data && detail.data.history_points === 0 ? (
          <Card title={detail.data.name}>
            <p className="text-sm text-muted">Este activo aun no tiene historia cargada. Para acciones y ETF se requiere una clave gratuita de Twelve Data
              (TWELVEDATA_API_KEY); la clave &quot;demo&quot; solo permite algunos simbolos. Revise Monitoreo ETL para ver el motivo exacto.</p>
          </Card>
        ) : detail.data ? (
          <>
            <div className="flex flex-wrap items-end justify-between gap-2">
              <div>
                <h2 className="text-lg font-semibold">{detail.data.name} <span className="text-muted">({detail.data.symbol})</span></h2>
                <SourceTag source={detail.data.price_source} type={detail.data.price_type} asOf={detail.data.price_as_of} />
              </div>
              <Link href={`/analisis-tecnico?symbol=${detail.data.symbol}`} className="text-sm text-accent">Analisis tecnico completo →</Link>
            </div>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Stat label="Precio" value={price(detail.data.price)} />
              <Stat label="1 mes" value={pct(detail.data.period_returns["1m"])} toneClass={tone(detail.data.period_returns["1m"])} />
              <Stat label="1 anio" value={pct(detail.data.period_returns["1y"])} toneClass={tone(detail.data.period_returns["1y"])} />
              <Stat label="En el anio (YTD)" value={pct(detail.data.period_returns.ytd)} toneClass={tone(detail.data.period_returns.ytd)} />
              <Stat label="Volatilidad 30d" value={pct(detail.data.volatility_30d, 1, false)} sub="anualizada" />
              <Stat label="Max. drawdown" value={pct(detail.data.max_drawdown?.max_drawdown)} toneClass="text-down" sub={`${dt(detail.data.max_drawdown?.peak_date, false)} → ${dt(detail.data.max_drawdown?.trough_date, false)}`} />
              <Stat label="Rango 52 semanas" value={<span className="text-sm">{price(detail.data.low_52w)} – {price(detail.data.high_52w)}</span>} />
              <Stat label="Capitalizacion" value={compact(detail.data.market_cap)} sub={detail.data.market_cap ? "CoinGecko" : "No aplica"} />
            </div>
            <Card title="Ultimos 13 meses">
              {prices.data ? <Plot height={380} data={[candleTrace(prices.data.rows, detail.data.symbol)]} layout={{ xaxis: { rangeslider: { visible: false } }, hovermode: "x" }} /> : <Loading />}
            </Card>
            <p className="text-[11px] leading-relaxed text-faint">
              <Badge>{detail.data.history_points.toLocaleString("es-GT")} velas</Badge> desde {dt(detail.data.first_date, false)} hasta {dt(detail.data.last_date, false)} · {detail.data.source_license}
            </p>
          </>
        ) : detail.error ? <ErrorBox error={detail.error} /> : <Loading />}
      </div>
    </div>
  );
}
