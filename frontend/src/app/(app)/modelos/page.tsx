"use client";

import { useState } from "react";
import DataTable from "@/components/DataTable";
import Plot, { COLORS } from "@/components/Plot";
import { AssetPicker } from "@/components/finance";
import { Badge, Button, Card, ErrorBox, Field, Loading, Note, PageHeader } from "@/components/ui";
import { apiSend, useApi } from "@/lib/api";
import { dt, num, pct } from "@/lib/format";

type Metrics = Record<string, number>;
type TrainResult = {
  id: number; model: string; task: string; horizon_days: number; params: Record<string, number>; features: string[];
  feature_importance?: [string, number][]; coefficients_standardized?: Record<string, number>;
  periods: { train: string[]; validation: string[]; test: string[]; n_train: number; n_validation: number; n_test: number };
  metrics_validation: Metrics; metrics_test: Metrics; baselines_test: Record<string, Metrics>; beats_baseline: boolean;
  latest_prediction?: { date: string; predicted_class: string }; limitations: string; trained_at: string;
};
type Run = { id: number; symbol: string; model: string; task: string; trained_at: string; train: string[]; test: string[];
  params: Record<string, number>; features: string[]; metrics: { test: Metrics; beats_baseline: boolean }; baselines: Record<string, Metrics>; limitations: string };

const METRIC_LABEL: Record<string, string> = { accuracy: "Exactitud", balanced_accuracy: "Exactitud balanceada", precision: "Precision", recall: "Recall", f1: "F1",
  brier: "Brier (calibracion)", rmse: "RMSE", mae: "MAE", directional_accuracy: "Acierto direccional", n: "Observaciones" };

export default function Modelos() {
  const [symbol, setSymbol] = useState("BTC");
  const [model, setModel] = useState("rf_direction");
  const [horizon, setHorizon] = useState(5);
  const [res, setRes] = useState<TrainResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const runs = useApi<Run[]>("/api/analysis/models/runs");

  const train = async () => {
    setBusy(true); setErr(null);
    try { setRes(await apiSend<TrainResult>("/api/analysis/models/train", "POST", { symbol, model, horizon })); runs.reload(); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };

  return (
    <div className="flex flex-col gap-4">
      <PageHeader title="Modelos predictivos (experimentales)" subtitle="Entrenamiento con particion temporal 60/20/20 y embargo, seleccion de hiperparametros solo en validacion y una unica evaluacion en prueba frente a referencias simples." />
      <Card>
        <div className="flex flex-wrap items-end gap-3">
          <AssetPicker value={symbol} onChange={setSymbol} />
          <Field label="Modelo"><select value={model} onChange={(e) => setModel(e.target.value)}>
            <option value="rf_direction">Random Forest · direccion (sube/baja)</option>
            <option value="ridge_return">Regresion lineal Ridge · rendimiento</option>
          </select></Field>
          <Field label="Horizonte (sesiones)"><input type="number" min={1} max={60} value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} className="w-24" /></Field>
          <Button kind="primary" onClick={train} disabled={busy}>{busy ? "Entrenando..." : "Entrenar y evaluar"}</Button>
        </div>
      </Card>
      {err && <ErrorBox error={{ message: err }} />}
      {res && (
        <>
          <div className={`rounded-xl border p-4 ${res.beats_baseline ? "border-up/40 bg-up/5" : "border-warn/40 bg-warn/5"}`}>
            <div className="text-sm font-medium">{res.beats_baseline ? "El modelo supera a las referencias simples en el periodo de prueba." : "El modelo NO supera a las referencias simples en el periodo de prueba: no debe usarse para decidir."}</div>
            <div className="mt-1 text-xs text-muted">Entrenamiento {res.periods.train.join(" a ")} ({res.periods.n_train}) · validacion {res.periods.validation.join(" a ")} ({res.periods.n_validation}) · prueba {res.periods.test.join(" a ")} ({res.periods.n_test})</div>
            {res.latest_prediction && <div className="mt-2 text-sm">Clase predicha para {dt(res.latest_prediction.date, false)} + {res.horizon_days} sesiones: <Badge kind={res.latest_prediction.predicted_class === "sube" ? "up" : "down"}>{res.latest_prediction.predicted_class}</Badge> <span className="text-xs text-faint">(sin porcentaje de confianza: la probabilidad del bosque no esta calibrada como certeza)</span></div>}
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Card title="Metricas: modelo vs referencias (bloque de prueba)">
              <MetricsTable res={res} />
            </Card>
            <Card title={res.feature_importance ? "Importancia de variables" : "Coeficientes estandarizados"}>
              {res.feature_importance ? (
                <Plot height={300} data={[{ type: "bar", orientation: "h", y: res.feature_importance.map((f) => f[0]).reverse(), x: res.feature_importance.map((f) => f[1]).reverse(), marker: { color: COLORS.accent } }]} layout={{ margin: { l: 110, r: 10, t: 10, b: 30 }, hovermode: "closest" }} />
              ) : (
                <Plot height={300} data={[{ type: "bar", orientation: "h", y: Object.keys(res.coefficients_standardized ?? {}), x: Object.values(res.coefficients_standardized ?? {}), marker: { color: Object.values(res.coefficients_standardized ?? {}).map((v) => (v >= 0 ? COLORS.up : COLORS.down)) } }]} layout={{ margin: { l: 110, r: 10, t: 10, b: 30 }, hovermode: "closest" }} />
              )}
              <p className="mt-2 text-xs text-muted">Parametros: {Object.entries(res.params).map(([k, v]) => `${k}=${v}`).join(", ")} · Variables: {res.features.join(", ")}</p>
            </Card>
          </div>
          <Note kind="warn">{res.limitations}</Note>
        </>
      )}
      <Card title="Historial de entrenamientos">
        {runs.data ? (
          <DataTable filename="modelos" rows={runs.data as unknown as Record<string, unknown>[]} initialSort={{ key: "trained_at", dir: "desc" }} columns={[
            { key: "trained_at", label: "Fecha", render: (r) => dt(r.trained_at as string) },
            { key: "symbol", label: "Activo" }, { key: "model", label: "Modelo" },
            { key: "horizon", label: "Horizonte", value: (r) => (r.params as Record<string, number>).horizon_days },
            { key: "test", label: "Prueba", value: (r) => (r.test as string[]).join(" a ") },
            { key: "score", label: "Metrica prueba", align: "right", value: (r) => {
              const m = (r.metrics as Run["metrics"]).test; return m.balanced_accuracy ?? m.rmse; },
              render: (r) => { const m = (r.metrics as Run["metrics"]).test; return m.balanced_accuracy !== undefined ? `BA ${pct(m.balanced_accuracy, 1, false)}` : `RMSE ${num(m.rmse, 4)}`; } },
            { key: "beats", label: "Supera referencia", value: (r) => (r.metrics as Run["metrics"]).beats_baseline, render: (r) => <Badge kind={(r.metrics as Run["metrics"]).beats_baseline ? "up" : "warn"}>{(r.metrics as Run["metrics"]).beats_baseline ? "si" : "no"}</Badge> },
          ]} />
        ) : <Loading />}
      </Card>
    </div>
  );
}

function MetricsTable({ res }: { res: TrainResult }) {
  const cols = ["modelo (prueba)", ...Object.keys(res.baselines_test)];
  const sets = [res.metrics_test, ...Object.values(res.baselines_test)];
  const keys = Object.keys(res.metrics_test).filter((k) => k !== "n");
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr className="text-xs text-muted"><th className="py-1 text-left">Metrica</th>{cols.map((c) => <th key={c} className="py-1 text-right">{c.replace("_", " ")}</th>)}</tr></thead>
        <tbody>
          {keys.map((k) => (
            <tr key={k} className="border-t border-line"><td className="py-1.5">{METRIC_LABEL[k] ?? k}</td>{sets.map((s, i) => <td key={i} className="num py-1.5 text-right">{s[k] !== undefined ? num(s[k], k.includes("rmse") || k === "mae" ? 5 : 3) : "—"}</td>)}</tr>
          ))}
          <tr className="border-t border-line text-muted"><td className="py-1.5">Validacion (modelo)</td><td className="num py-1.5 text-right" colSpan={cols.length}>{Object.entries(res.metrics_validation).filter(([k]) => k !== "n").map(([k, v]) => `${METRIC_LABEL[k] ?? k}: ${num(v, 3)}`).join(" · ")}</td></tr>
        </tbody>
      </table>
    </div>
  );
}
