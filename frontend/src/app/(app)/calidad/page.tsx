"use client";

import { useState } from "react";
import DataTable from "@/components/DataTable";
import { Badge, Card, Loading, Note, PageHeader, Stat } from "@/components/ui";
import { useApi } from "@/lib/api";
import { CLASS_LABEL, dt, pct } from "@/lib/format";

type Summary = { assets: { symbol: string; asset_class: string; source: string; rows: number; first_date: string | null; last_date: string | null; freshness: string; lag_days: number | null;
  completeness: number | null; null_volume_pct: number | null; null_ohlc_pct: number | null }[]; issues_7d: Record<string, number> };
type Issue = { id: number; run_id: number | null; symbol: string | null; check: string; severity: string; detail: string; affected_rows: number; detected_at: string };

export default function Calidad() {
  const s = useApi<Summary>("/api/quality/summary");
  const [sev, setSev] = useState("");
  const i = useApi<Issue[]>(`/api/quality/issues?days=30&limit=1000${sev ? `&severity=${sev}` : ""}`);
  const stale = s.data?.assets.filter((a) => a.freshness !== "al_dia").length ?? 0;
  return (
    <div className="flex flex-col gap-4">
      <PageHeader title="Calidad de datos" subtitle="Frescura, completitud e integridad de lo cargado, y problemas detectados por las validaciones del ETL (nulos, duplicados, OHLC inconsistente, fechas futuras, saltos extremos, huecos)." />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Activos al dia" value={s.data ? `${s.data.assets.length - stale} / ${s.data.assets.length}` : "—"} toneClass={stale ? "text-warn" : "text-up"} />
        <Stat label="Errores (7 d)" value={s.data?.issues_7d.error ?? 0} toneClass={(s.data?.issues_7d.error ?? 0) ? "text-down" : ""} />
        <Stat label="Advertencias (7 d)" value={s.data?.issues_7d.warning ?? 0} />
        <Stat label="Informativos (7 d)" value={s.data?.issues_7d.info ?? 0} />
      </div>
      <Card title="Estado por activo">
        {!s.data ? <Loading /> : <DataTable filename="calidad_activos" rows={s.data.assets} columns={[
          { key: "symbol", label: "Activo" }, { key: "asset_class", label: "Clase", value: (r) => CLASS_LABEL[r.asset_class] }, { key: "source", label: "Fuente" },
          { key: "rows", label: "Filas", align: "right" }, { key: "first_date", label: "Desde", render: (r) => dt(r.first_date, false) }, { key: "last_date", label: "Hasta", render: (r) => dt(r.last_date, false) },
          { key: "freshness", label: "Frescura", render: (r) => <Badge kind={r.freshness === "al_dia" ? "up" : r.freshness === "retrasado" ? "warn" : "down"}>{r.freshness.replace("_", " ")}{r.lag_days ? ` (${r.lag_days} d)` : ""}</Badge> },
          { key: "completeness", label: "Completitud", align: "right", render: (r) => (r.completeness === null ? "n/a" : pct(r.completeness, 1, false)) },
          { key: "null_volume_pct", label: "Sin volumen", align: "right", render: (r) => pct(r.null_volume_pct, 0, false) },
          { key: "null_ohlc_pct", label: "Sin OHLC", align: "right", render: (r) => pct(r.null_ohlc_pct, 0, false) },
        ]} />}
        <div className="mt-3"><Note>Completitud solo se calcula para cripto (cotiza todos los dias). Para acciones e indices se evalua la frescura contra el ultimo dia habil de NYSE. &quot;Sin volumen / OHLC&quot; = 100 % es esperable en series de FRED que solo publican cierre.</Note></div>
      </Card>
      <Card title="Problemas detectados (30 dias)" actions={<select value={sev} onChange={(e) => setSev(e.target.value)} aria-label="Severidad"><option value="">Toda severidad</option><option value="error">error</option><option value="warning">warning</option><option value="info">info</option></select>}>
        {!i.data ? <Loading /> : <DataTable filename="problemas_calidad" rows={i.data} columns={[
          { key: "detected_at", label: "Fecha", render: (r) => dt(r.detected_at) }, { key: "symbol", label: "Activo", render: (r) => r.symbol ?? "—" },
          { key: "check", label: "Control" }, { key: "severity", label: "Severidad", render: (r) => <Badge kind={r.severity === "error" ? "down" : r.severity === "warning" ? "warn" : "info"}>{r.severity}</Badge> },
          { key: "affected_rows", label: "Filas", align: "right" }, { key: "detail", label: "Detalle", render: (r) => <span className="text-xs text-muted">{r.detail}</span> },
          { key: "run_id", label: "Ejecucion", align: "right" },
        ]} />}
      </Card>
    </div>
  );
}
