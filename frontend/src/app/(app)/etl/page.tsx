"use client";

import { Play } from "lucide-react";
import { useEffect, useState } from "react";
import DataTable from "@/components/DataTable";
import Plot, { COLORS } from "@/components/Plot";
import { useMe } from "@/components/Shell";
import { Badge, Button, Card, ErrorBox, Loading, Note, PageHeader, Stat, Tabs } from "@/components/ui";
import { apiSend, useApi } from "@/lib/api";
import { ago, compact, dt, num } from "@/lib/format";

type Job = { code: string; description: string; schedule_cron_utc: string; enabled: boolean; respects_market_hours: boolean; last_run_at: string | null; last_status: string | null;
  next_run_at: string | null; running: boolean; runs_30d: number; avg_duration_s: number | null; rows_loaded_30d: number | null; failures_30d: number };
type Run = { id: number; job_code: string; trigger: string; started_at: string; finished_at: string | null; status: string; rows_extracted: number; rows_loaded: number;
  rows_rejected: number; duplicates: number; api_calls: number; duration_seconds: number | null; error_message: string | null; details: Record<string, unknown> | null };
type Usage = { rows: { code: string; daily_limit: number | null; day: string; calls: number; errors: number; throttled: number }[]; automation_minutes_30d_estimate: number; note: string };
type Storage = { database_bytes: number; tables: { table: string; rows: number; bytes: number }[]; warning_mb: number; over_warning: boolean };

const STATUS: Record<string, string> = { success: "up", failed: "down", partial: "warn", running: "info", skipped: "muted" };

export default function Etl() {
  const [tab, setTab] = useState<"procesos" | "ejecuciones" | "consumo">("procesos");
  const jobs = useApi<Job[]>("/api/etl/jobs");
  const runs = useApi<Run[]>("/api/etl/runs?limit=300");
  const me = useMe();
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const anyRunning = jobs.data?.some((j) => j.running);
  const { reload: reloadJobs } = jobs;
  const { reload: reloadRuns } = runs;
  const [now] = useState(() => Date.now());
  useEffect(() => {
    if (!anyRunning) return;
    const id = setInterval(() => { reloadJobs(); reloadRuns(); }, 4000);  // sondeo solo mientras hay procesos en curso
    return () => clearInterval(id);
  }, [anyRunning, reloadJobs, reloadRuns]);

  const run = async (code: string, force = false) => {
    setErr(null);
    try { const r = await apiSend<{ started: string[] }>(`/api/etl/run/${code}?force=${force}`, "POST"); setMsg(`Iniciado: ${r.started.join(", ")}`); jobs.reload(); }
    catch (e) { setErr((e as Error).message); }
  };
  const toggle = async (j: Job) => { await apiSend(`/api/etl/jobs/${j.code}?enabled=${!j.enabled}`, "PATCH"); jobs.reload(); };
  const failed7 = runs.data?.filter((r) => r.status === "failed" && now - new Date(r.started_at).getTime() < 7 * 864e5).length ?? 0;
  const last = runs.data?.[0];
  return (
    <div className="flex flex-col gap-4">
      <PageHeader title="Monitoreo ETL" subtitle="Procesos de extraccion, transformacion y carga: registros procesados, duracion, errores, ultima y proxima ejecucion programada (GitHub Actions, horario UTC)."
        actions={<><Button onClick={() => run("diario")}><Play className="h-4 w-4" />Ejecutar grupo diario</Button><Button onClick={() => run("frecuente")}><Play className="h-4 w-4" />Grupo frecuente</Button></>} />
      {msg && <p className="text-sm text-up">{msg}</p>}{err && <ErrorBox error={{ message: err }} />}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Ultima ejecucion" value={last ? ago(last.started_at) : "—"} sub={last ? `${last.job_code} · ${last.status}` : ""} />
        <Stat label="Fallos (7 dias)" value={failed7} toneClass={failed7 ? "text-down" : "text-up"} />
        <Stat label="Filas cargadas (30 d)" value={compact(jobs.data?.reduce((a, j) => a + (j.rows_loaded_30d ?? 0), 0))} />
        <Stat label="Procesos activos" value={`${jobs.data?.filter((j) => j.enabled).length ?? "—"} / ${jobs.data?.length ?? "—"}`} sub={anyRunning ? "hay ejecuciones en curso" : "ninguno en curso"} />
      </div>
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "procesos", label: "Procesos" }, { id: "ejecuciones", label: "Ejecuciones" }, { id: "consumo", label: "Consumo de APIs y almacenamiento" }]} />
      {tab === "procesos" && (jobs.data ? (
        <Card>
          <DataTable filename="procesos_etl" rows={jobs.data} searchable={false} pageSize={20} columns={[
            { key: "code", label: "Proceso", render: (j) => <div><div className="font-medium">{j.code}</div><div className="text-[11px] text-faint">{j.description}</div></div> },
            { key: "last_status", label: "Estado", render: (j) => j.running ? <Badge kind="info">en curso</Badge> : j.last_status ? <Badge kind={STATUS[j.last_status]}>{j.last_status}</Badge> : <Badge>sin ejecutar</Badge> },
            { key: "last_run_at", label: "Ultima", render: (j) => <span title={dt(j.last_run_at)}>{ago(j.last_run_at)}</span> },
            { key: "next_run_at", label: "Proxima (programada)", render: (j) => (j.enabled ? dt(j.next_run_at) : "deshabilitado") },
            { key: "schedule_cron_utc", label: "Cron UTC", hideOnMobile: true, render: (j) => <code className="text-xs">{j.schedule_cron_utc}</code> },
            { key: "runs_30d", label: "Ejec. 30d", align: "right" }, { key: "avg_duration_s", label: "Duracion media", align: "right", render: (j) => (j.avg_duration_s ? `${num(j.avg_duration_s, 1)} s` : "—") },
            { key: "failures_30d", label: "Fallos 30d", align: "right", render: (j) => <span className={j.failures_30d ? "text-down" : ""}>{j.failures_30d}</span> },
            { key: "actions", label: "", render: (j) => <span className="flex gap-1.5">
              <Button small onClick={() => run(j.code)} disabled={j.running}>Ejecutar</Button>
              {j.respects_market_hours && <Button small kind="ghost" title="Ignora el calendario bursatil" onClick={() => run(j.code, true)}>Forzar</Button>}
              {me?.role === "admin" && <Button small kind="ghost" onClick={() => toggle(j)}>{j.enabled ? "Pausar" : "Activar"}</Button>}</span> },
          ]} />
          <div className="mt-3"><Note>La proxima ejecucion se calcula a partir del cron documentado en GitHub Actions. Los procesos de acciones omiten fines de semana y feriados NYSE salvo que se fuercen. Las cargas son incrementales con 3 dias de solapamiento e idempotentes (INSERT ... ON CONFLICT).</Note></div>
        </Card>) : <Loading />)}
      {tab === "ejecuciones" && (runs.data ? <Runs runs={runs.data} /> : <Loading />)}
      {tab === "consumo" && <Consumption />}
    </div>
  );
}

function Runs({ runs }: { runs: Run[] }) {
  const [sel, setSel] = useState<Run | null>(null);
  return (
    <>
      <Card title="Duracion y filas por ejecucion">
        <Plot height={240} data={[
          { type: "bar", x: runs.map((r) => r.started_at).reverse(), y: runs.map((r) => r.rows_loaded).reverse(), name: "Filas cargadas", marker: { color: runs.map((r) => (r.status === "failed" ? COLORS.down : r.status === "partial" ? COLORS.warn : COLORS.accent)).reverse() } },
          { type: "scatter", mode: "markers", x: runs.map((r) => r.started_at).reverse(), y: runs.map((r) => r.duration_seconds).reverse(), name: "Duracion (s)", yaxis: "y2", marker: { color: COLORS.warn, size: 5 } },
        ]} layout={{ yaxis2: { overlaying: "y", side: "right", showgrid: false }, hovermode: "closest" }} />
      </Card>
      <Card title="Registro de ejecuciones">
        <DataTable filename="ejecuciones_etl" rows={runs} columns={[
          { key: "id", label: "#", render: (r) => <button className="text-accent" onClick={() => setSel(r)}>{r.id}</button> },
          { key: "job_code", label: "Proceso" }, { key: "trigger", label: "Origen" }, { key: "started_at", label: "Inicio", render: (r) => dt(r.started_at) },
          { key: "status", label: "Estado", render: (r) => <Badge kind={STATUS[r.status]}>{r.status}</Badge> },
          { key: "rows_extracted", label: "Extraidas", align: "right" }, { key: "rows_loaded", label: "Cargadas", align: "right" },
          { key: "duplicates", label: "Duplicadas", align: "right" }, { key: "rows_rejected", label: "Rechazadas", align: "right" },
          { key: "api_calls", label: "Llamadas", align: "right" }, { key: "duration_seconds", label: "Seg.", align: "right", render: (r) => num(r.duration_seconds, 1) },
          { key: "error_message", label: "Error", hideOnMobile: true, render: (r) => <span className="line-clamp-2 text-xs text-down">{r.error_message ?? ""}</span> },
        ]} />
      </Card>
      {sel && (
        <Card title={`Ejecucion #${sel.id} · ${sel.job_code}`} actions={<Button small onClick={() => setSel(null)}>Cerrar</Button>}>
          {sel.error_message && <pre className="mb-3 whitespace-pre-wrap rounded-md bg-down/10 p-3 text-xs text-down">{sel.error_message}</pre>}
          <pre className="overflow-x-auto rounded-md bg-panel-2 p-3 text-xs text-muted">{JSON.stringify(sel.details, null, 2)}</pre>
        </Card>
      )}
    </>
  );
}

function Consumption() {
  const u = useApi<Usage>("/api/etl/usage?days=30");
  const s = useApi<Storage>("/api/etl/storage");
  if (!u.data || !s.data) return <Loading />;
  const codes = Array.from(new Set(u.data.rows.map((r) => r.code)));
  const mb = s.data.database_bytes / 1048576;
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
        <Stat label="Tamano de la base" value={`${num(mb, 1)} MB`} toneClass={s.data.over_warning ? "text-down" : ""} sub={`alerta a ${s.data.warning_mb} MB (Supabase gratuito: 500 MB)`} />
        <Stat label="Minutos de automatizacion (30 d)" value={num(u.data.automation_minutes_30d_estimate, 1)} sub="tiempo de proceso programado" />
        <Stat label="Llamadas a APIs (30 d)" value={compact(u.data.rows.reduce((a, r) => a + r.calls, 0))} />
      </div>
      <Card title="Llamadas diarias por fuente">
        <Plot height={280} data={codes.map((c, i) => ({ type: "bar", name: c, x: u.data!.rows.filter((r) => r.code === c).map((r) => r.day), y: u.data!.rows.filter((r) => r.code === c).map((r) => r.calls), marker: { color: COLORS.series[i % 10] } }))} layout={{ barmode: "stack" }} />
        <p className="mt-2 text-xs text-muted">{u.data.note}</p>
      </Card>
      <Card title="Almacenamiento por tabla">
        <DataTable filename="almacenamiento" rows={s.data.tables} initialSort={{ key: "bytes", dir: "desc" }} columns={[
          { key: "table", label: "Tabla" }, { key: "rows", label: "Filas (aprox.)", align: "right", render: (t) => t.rows.toLocaleString("es-GT") },
          { key: "bytes", label: "Tamano", align: "right", render: (t) => `${num(t.bytes / 1048576, 2)} MB` },
        ]} />
      </Card>
    </div>
  );
}
