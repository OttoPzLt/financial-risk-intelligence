const LOCALE = "es-GT";

export function num(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return v.toLocaleString(LOCALE, { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

/** Precio con decimales adaptados a su magnitud (BTC 2 dec., DOGE 5 dec.). */
export function price(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  const a = Math.abs(v);
  const d = a >= 1000 ? 2 : a >= 1 ? 3 : a >= 0.01 ? 5 : 8;
  return v.toLocaleString(LOCALE, { minimumFractionDigits: Math.min(d, 2), maximumFractionDigits: d });
}

export function pct(v: number | null | undefined, digits = 2, signed = true): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  const s = (v * 100).toLocaleString(LOCALE, { minimumFractionDigits: digits, maximumFractionDigits: digits });
  return `${signed && v > 0 ? "+" : ""}${s} %`;
}

export function money(v: number | null | undefined, currency = "USD", digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return v.toLocaleString(LOCALE, { style: "currency", currency, minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function compact(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return v.toLocaleString(LOCALE, { notation: "compact", maximumFractionDigits: 2 });
}

export function dt(v: string | null | undefined, withTime = true): string {
  if (!v) return "—";
  const d = new Date(v.length === 10 ? `${v}T00:00:00` : v);
  if (Number.isNaN(d.getTime())) return v;
  return withTime && v.length > 10
    ? d.toLocaleString(LOCALE, { dateStyle: "medium", timeStyle: "short" })
    : d.toLocaleDateString(LOCALE, { dateStyle: "medium" });
}

export function ago(v: string | null | undefined): string {
  if (!v) return "—";
  const diff = (Date.now() - new Date(v).getTime()) / 1000;
  if (diff < 60) return "hace segundos";
  if (diff < 3600) return `hace ${Math.round(diff / 60)} min`;
  if (diff < 86400) return `hace ${Math.round(diff / 3600)} h`;
  return `hace ${Math.round(diff / 86400)} d`;
}

export function tone(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v) || v === 0) return "text-muted";
  return v > 0 ? "text-up" : "text-down";
}

export const CLASS_LABEL: Record<string, string> = {
  crypto: "Cripto", stock: "Accion", etf: "ETF", index: "Indice", commodity: "Materia prima", fx: "Divisa",
};

export const DATA_TYPE_LABEL: Record<string, string> = {
  realtime: "Tiempo real", delayed: "Retrasado", eod: "Cierre diario", historical: "Historico",
};
