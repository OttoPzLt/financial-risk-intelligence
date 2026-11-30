"use client";

import Link from "next/link";
import Plot, { COLORS } from "@/components/Plot";
import { type AssetRow, dailyChange } from "@/components/finance";
import { Badge, Card, ErrorBox, Loading, Note, PageHeader, RISK_KIND, SIGNAL_KIND, SourceTag, Stat } from "@/components/ui";
import { useApi } from "@/lib/api";
import { CLASS_LABEL, compact, dt, money, num, pct, price, tone } from "@/lib/format";

type Overview = {
  assets: AssetRow[]; movers: (AssetRow & { chg: number })[]; macro: Record<string, number>;
  signals_last_7d: Record<string, number>; fx_usd_gtq: { rate: number; date: string } | null;
  etl_recent: { job: string; status: string; started_at: string; rows_loaded: number }[];
};
type Signals = { signals: { symbol: string; label: string; classification: string; risk_level: string; score: number; as_of_date: string }[] };
type Portfolio = { total_value_usd: number; total_value_gtq: number | null; unrealized_usd: number; unrealized_pct: number | null; holdings: unknown[] };
type Compare = { series: Record<string, { date: string; value: number }[]> };

const MACRO_LABEL: Record<string, string> = { VIX: "VIX", UST10Y: "Tesoro 10a", UST2Y: "Tesoro 2a", SPREAD_10_2: "Curva 10a-2a", FEDFUNDS: "Fed Funds", UNRATE: "Desempleo EE. UU." };

export default function Home() {
  const ov = useApi<Overview>("/api/markets/overview");
  const sig = useApi<Signals>("/api/signals/latest");
  const pf = useApi<Portfolio>("/api/portfolio/summary");
  const cmp = useApi<Compare>("/api/markets/compare?symbols=BTC,ETH,SPX,IXIC,XAUUSD");

  if (ov.loading && !ov.data) return <Loading />;
  if (ov.error) return <ErrorBox error={ov.error} onRetry={ov.reload} />;
  const d = ov.data!;
  const byClass = d.assets.reduce<Record<string, AssetRow[]>>((acc, a) => ((acc[a.asset_class] ??= []).push(a), acc), {});
  const btc = d.assets.find((a) => a.symbol === "BTC");
  const spx = d.assets.find((a) => a.symbol === "SPX");

  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Resumen ejecutivo" subtitle="Estado de mercados, portafolio, senales y procesos de datos. Cada precio muestra su fuente y antiguedad." />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Bitcoin" value={price(btc?.price)} toneClass="" sub={<span className={tone(btc ? dailyChange(btc) : null)}>{pct(btc ? dailyChange(btc) : null)} · <SourceTag type={btc?.price_type} asOf={btc?.price_as_of} /></span>} />
        <Stat label="S&P 500" value={price(spx?.price)} sub={<span className={tone(spx ? dailyChange(spx) : null)}>{pct(spx ? dailyChange(spx) : null)} · <SourceTag type={spx?.price_type} asOf={spx?.price_as_of} /></span>} />
        <Stat label="USD / GTQ" value={d.fx_usd_gtq ? num(d.fx_usd_gtq.rate, 5) : "—"} sub={d.fx_usd_gtq ? `Banguat · ${dt(d.fx_usd_gtq.date, false)}` : "Sin datos"} />
        <Stat label="VIX" value={num(d.macro.VIX)} toneClass={(d.macro.VIX ?? 0) > 25 ? "text-warn" : ""} sub="Volatilidad implicita S&P 500 (FRED)" />
        <Stat label="Portafolio" value={pf.data ? money(pf.data.total_value_usd) : "—"} sub={pf.data?.total_value_gtq ? money(pf.data.total_value_gtq, "GTQ") : "Registre operaciones"} />
        <Stat label="P&L no realizado" value={pf.data ? money(pf.data.unrealized_usd) : "—"} toneClass={tone(pf.data?.unrealized_usd)} sub={pct(pf.data?.unrealized_pct)} />
      </div>

      <div className="grid gap-5 xl:grid-cols-3">
        <Card title="Rendimiento relativo 12 meses (base 100)" className="xl:col-span-2">
          {cmp.data ? (
            <Plot height={320} data={Object.entries(cmp.data.series).map(([s, pts], i) => ({
              type: "scatter", mode: "lines", name: s, x: pts.map((p) => p.date), y: pts.map((p) => p.value),
              line: { width: 1.5, color: COLORS.series[i] },
            }))} layout={{ yaxis: { title: { text: "Indice" } } }} />
          ) : <Loading />}
        </Card>
        <Card title="Mayores variaciones del dia">
          <ul className="flex flex-col divide-y divide-line">
            {d.movers.map((m) => (
              <li key={m.symbol} className="flex items-center justify-between py-2 text-sm">
                <Link href={`/analisis-tecnico?symbol=${m.symbol}`} className="flex flex-col hover:text-accent">
                  <span className="font-medium">{m.symbol}</span>
                  <span className="text-[11px] text-faint">{CLASS_LABEL[m.asset_class]} · {m.price_source}</span>
                </Link>
                <span className="text-right">
                  <span className="num block">{price(m.price)}</span>
                  <span className={`num text-xs ${tone(m.chg)}`}>{pct(m.chg)}</span>
                </span>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <div className="grid gap-5 lg:grid-cols-2 xl:grid-cols-3">
        <Card title="Senales recientes" actions={<Link className="text-xs text-accent" href="/senales">Ver todas</Link>}>
          {sig.data?.signals.length ? (
            <ul className="flex flex-col gap-2">
              {sig.data.signals.filter((s) => s.classification !== "info_insuficiente").slice(0, 8).map((s) => (
                <li key={s.symbol} className="flex items-center justify-between gap-2 text-sm">
                  <span className="font-medium">{s.symbol}</span>
                  <span className="flex items-center gap-1.5">
                    <Badge kind={SIGNAL_KIND[s.classification]}>{s.label}</Badge>
                    <Badge kind={RISK_KIND[s.risk_level]}>riesgo {s.risk_level.replace("_", " ")}</Badge>
                  </span>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-muted">Sin senales generadas aun.</p>}
          <div className="mt-3"><Note>Las senales son apoyo al analisis, no recomendaciones de inversion.</Note></div>
        </Card>
        <Card title="Contexto macroeconomico (FRED)">
          <dl className="grid grid-cols-2 gap-3">
            {Object.entries(MACRO_LABEL).map(([k, label]) => (
              <div key={k} className="rounded-lg border border-line bg-panel-2 px-3 py-2">
                <dt className="text-[11px] text-faint">{label}</dt>
                <dd className={`num text-base ${k === "SPREAD_10_2" && (d.macro[k] ?? 0) < 0 ? "text-down" : ""}`}>{num(d.macro[k])}{k !== "VIX" ? " %" : ""}</dd>
              </div>
            ))}
          </dl>
        </Card>
        <Card title="Procesos ETL recientes" actions={<Link className="text-xs text-accent" href="/etl">Monitoreo</Link>}>
          <ul className="flex flex-col gap-2 text-sm">
            {d.etl_recent.map((r, i) => (
              <li key={i} className="flex items-center justify-between">
                <span>{r.job}</span>
                <span className="flex items-center gap-2 text-xs text-muted">
                  <span className="num">{compact(r.rows_loaded)} filas</span>
                  <Badge kind={r.status === "success" ? "up" : r.status === "failed" ? "down" : r.status === "partial" ? "warn" : "muted"}>{r.status}</Badge>
                </span>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <Card title="Activos en seguimiento">
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {Object.entries(byClass).map(([cls, list]) => (
            <div key={cls}>
              <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-faint">{CLASS_LABEL[cls] ?? cls}</h3>
              <ul className="flex flex-col divide-y divide-line rounded-lg border border-line">
                {list.map((a) => (
                  <li key={a.symbol} className="flex items-center justify-between px-3 py-1.5 text-sm">
                    <Link href={`/analisis-tecnico?symbol=${a.symbol}`} className="hover:text-accent">{a.symbol}</Link>
                    <span className="flex items-center gap-3">
                      <span className="num">{price(a.price)}</span>
                      <span className={`num w-16 text-right text-xs ${tone(dailyChange(a))}`}>{pct(dailyChange(a))}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
