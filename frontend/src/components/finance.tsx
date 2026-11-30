"use client";

import type { Data } from "plotly.js";
import { useApi } from "@/lib/api";
import { CLASS_LABEL } from "@/lib/format";

export type AssetRow = {
  symbol: string; name: string; asset_class: string; currency: string; exchange: string | null; sector: string | null;
  source: string; source_code: string; source_symbol: string; is_active: boolean; is_benchmark: boolean; added_by: string;
  price: number | null; price_as_of: string | null; price_type: string | null; price_source: string | null;
  change_24h_pct: number | null; change_1d: number | null; market_cap: number | null; last_daily_date: string | null;
};

export function useAssets(assetClass?: string) {
  return useApi<AssetRow[]>(`/api/markets/assets${assetClass ? `?asset_class=${assetClass}` : ""}`);
}

export function AssetPicker({ value, onChange, classes, label = "Activo" }: {
  value: string; onChange: (s: string) => void; classes?: string[]; label?: string;
}) {
  const { data } = useAssets();
  const list = (data ?? []).filter((a) => !classes || classes.includes(a.asset_class));
  const groups = Array.from(new Set(list.map((a) => a.asset_class)));
  return (
    <label className="flex flex-col gap-1 text-xs text-muted">
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)} className="min-w-44">
        {groups.map((g) => (
          <optgroup key={g} label={CLASS_LABEL[g] ?? g}>
            {list.filter((a) => a.asset_class === g).map((a) => (
              <option key={a.symbol} value={a.symbol}>{a.symbol} · {a.name}</option>
            ))}
          </optgroup>
        ))}
      </select>
    </label>
  );
}

/** Cambio diario preferente: variacion 24 h de la cotizacion en vivo o, si no hay, la del ultimo cierre. */
export function dailyChange(a: AssetRow): number | null {
  if (a.change_24h_pct !== null && a.change_24h_pct !== undefined) return a.change_24h_pct / 100;
  return a.change_1d;
}

export type OhlcRow = { date: string; open: number | null; high: number | null; low: number | null; close: number; volume: number | null };

export function candleTrace(rows: OhlcRow[], name = "Precio"): Data {
  const hasOhlc = rows.some((r) => r.high !== null);
  if (!hasOhlc) {
    return { type: "scatter", mode: "lines", x: rows.map((r) => r.date), y: rows.map((r) => r.close), name, line: { color: "#6d8cff", width: 1.6 } };
  }
  return {
    type: "candlestick", x: rows.map((r) => r.date), open: rows.map((r) => r.open ?? r.close), high: rows.map((r) => r.high ?? r.close),
    low: rows.map((r) => r.low ?? r.close), close: rows.map((r) => r.close), name,
    increasing: { line: { color: "#2fd4a7", width: 1 }, fillcolor: "#2fd4a7" },
    decreasing: { line: { color: "#ff6b81", width: 1 }, fillcolor: "#ff6b81" },
  } as Data;
}

export function lineTrace(x: string[], y: (number | null)[], name: string, color: string, extra: Partial<Data> = {}): Data {
  return { type: "scatter", mode: "lines", x, y, name, line: { color, width: 1.3 }, connectgaps: false, ...extra } as Data;
}
