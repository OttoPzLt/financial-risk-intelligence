"use client";

import { CheckCheck, Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import DataTable from "@/components/DataTable";
import { AssetPicker } from "@/components/finance";
import { Badge, Button, Card, ErrorBox, Field, Loading, Note, PageHeader, Tabs } from "@/components/ui";
import { apiSend, useApi } from "@/lib/api";
import { dt } from "@/lib/format";

type Rule = { id: number; name: string; rule_type: string; symbol: string | null; params: Record<string, number>; cooldown_minutes: number; quiet_start: string | null;
  quiet_end: string | null; channels: string[]; enabled: boolean; last_triggered_at: string | null; last_state: string | null };
type Notif = { id: number; title: string; body: string; severity: string; category: string; created_at: string; read_at: string | null; delivered: Record<string, unknown> | null };
type Types = Record<string, { params: Record<string, number | null>; desc: string }>;

const EMPTY = { id: 0, name: "", rule_type: "price_change", symbol: "BTC", params: { pct: 5 } as Record<string, number | null>, cooldown_minutes: 360, quiet_start: "", quiet_end: "", channels: ["app"], enabled: true };

export default function Alertas() {
  const [tab, setTab] = useState<"notif" | "reglas">("notif");
  const [unread, setUnread] = useState(false);
  const n = useApi<{ unread: number; items: Notif[] }>(`/api/alerts/notifications?limit=300${unread ? "&unread_only=true" : ""}`);
  const rules = useApi<Rule[]>("/api/alerts/rules");
  const types = useApi<Types>("/api/alerts/rules/types");
  const [form, setForm] = useState(EMPTY);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const markAll = async () => { await apiSend("/api/alerts/notifications/read", "POST"); n.reload(); };
  const markOne = async (id: number) => { await apiSend("/api/alerts/notifications/read", "POST", [id]); n.reload(); };
  const save = async () => {
    setErr(null);
    const body = { name: form.name, rule_type: form.rule_type, symbol: form.rule_type === "etl_failure" ? null : form.symbol, params: form.params,
      cooldown_minutes: form.cooldown_minutes, quiet_start: form.quiet_start || null, quiet_end: form.quiet_end || null, channels: form.channels, enabled: form.enabled };
    try {
      if (form.id) await apiSend(`/api/alerts/rules/${form.id}`, "PUT", body); else await apiSend("/api/alerts/rules", "POST", body);
      setForm(EMPTY); rules.reload(); setMsg("Regla guardada");
    } catch (e) { setErr((e as Error).message); }
  };
  const del = async (id: number) => { if (window.confirm("Eliminar la regla?")) { await apiSend(`/api/alerts/rules/${id}`, "DELETE"); rules.reload(); } };
  const evaluate = async () => { const r = await apiSend<{ rules_evaluated: number; notifications: number }>("/api/alerts/evaluate", "POST"); setMsg(`${r.rules_evaluated} reglas evaluadas, ${r.notifications} notificaciones nuevas`); n.reload(); rules.reload(); };

  return (
    <div className="flex flex-col gap-4">
      <PageHeader title="Centro de alertas" subtitle="Reglas sobre precios, tendencia, indicadores, volatilidad, anomalias, riesgo y fallos ETL. Sin duplicados (clave unica por condicion y fecha), con enfriamiento y periodos de silencio."
        actions={<Button onClick={evaluate}>Evaluar reglas ahora</Button>} />
      {msg && <p className="text-sm text-up">{msg}</p>}
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "notif", label: `Notificaciones${n.data ? ` (${n.data.unread} sin leer)` : ""}` }, { id: "reglas", label: "Reglas" }]} />
      {tab === "notif" && (
        <Card actions={<><label className="flex items-center gap-1.5 text-xs text-muted"><input type="checkbox" checked={unread} onChange={(e) => setUnread(e.target.checked)} />Solo sin leer</label>
          <Button small onClick={markAll}><CheckCheck className="h-3.5 w-3.5" />Marcar todas como leidas</Button></>} title="Notificaciones">
          {!n.data ? <Loading /> : n.data.items.length === 0 ? <p className="text-sm text-muted">Sin notificaciones.</p> : (
            <ul className="flex flex-col divide-y divide-line">{n.data.items.map((x) => (
              <li key={x.id} className={`flex items-start justify-between gap-3 py-2.5 ${x.read_at ? "opacity-60" : ""}`}>
                <div><div className="flex items-center gap-2 text-sm font-medium"><Badge kind={x.severity === "critical" ? "down" : x.severity === "warning" ? "warn" : "info"}>{x.severity}</Badge>{x.title}</div>
                  <p className="mt-0.5 text-xs text-muted">{x.body}</p>
                  <p className="mt-0.5 text-[11px] text-faint">{dt(x.created_at)} · {x.category}{x.delivered?.suppressed ? ` · push/correo omitido (${String(x.delivered.suppressed)})` : ""}{x.delivered?.push ? " · enviada por push" : ""}{x.delivered?.email ? " · enviada por correo" : ""}</p></div>
                {!x.read_at && <Button small kind="ghost" onClick={() => markOne(x.id)}>Leida</Button>}
              </li>))}</ul>
          )}
        </Card>
      )}
      {tab === "reglas" && (
        <>
          <Card title={form.id ? `Editar regla #${form.id}` : "Nueva regla"}>
            <div className="flex flex-wrap items-end gap-3">
              <Field label="Nombre"><input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} maxLength={96} /></Field>
              <Field label="Tipo"><select value={form.rule_type} onChange={(e) => setForm({ ...form, rule_type: e.target.value, params: { ...(types.data?.[e.target.value]?.params ?? {}) } })}>
                {Object.entries(types.data ?? {}).map(([k, v]) => <option key={k} value={k}>{k} — {v.desc}</option>)}</select></Field>
              {form.rule_type !== "etl_failure" && <AssetPicker value={form.symbol ?? "BTC"} onChange={(s) => setForm({ ...form, symbol: s })} />}
              {Object.entries(form.params).map(([k, v]) => <Field key={k} label={k}><input type="number" step="any" value={v ?? ""} onChange={(e) => setForm({ ...form, params: { ...form.params, [k]: e.target.value === "" ? null : Number(e.target.value) } })} className="w-24" /></Field>)}
              <Field label="Enfriamiento (min)"><input type="number" value={form.cooldown_minutes} onChange={(e) => setForm({ ...form, cooldown_minutes: Number(e.target.value) })} className="w-24" /></Field>
              <Field label="Silencio desde"><input type="time" value={form.quiet_start} onChange={(e) => setForm({ ...form, quiet_start: e.target.value })} /></Field>
              <Field label="Silencio hasta"><input type="time" value={form.quiet_end} onChange={(e) => setForm({ ...form, quiet_end: e.target.value })} /></Field>
              <fieldset className="flex items-center gap-3 text-xs text-muted"><legend className="sr-only">Canales</legend>
                {["app", "push", "email"].map((c) => <label key={c} className="flex items-center gap-1"><input type="checkbox" disabled={c === "app"} checked={form.channels.includes(c)} onChange={(e) => setForm({ ...form, channels: e.target.checked ? [...form.channels, c] : form.channels.filter((x) => x !== c) })} />{c}</label>)}</fieldset>
              <label className="flex items-center gap-1 text-xs text-muted"><input type="checkbox" checked={form.enabled} onChange={(e) => setForm({ ...form, enabled: e.target.checked })} />activa</label>
              <Button kind="primary" onClick={save} disabled={!form.name}><Plus className="h-4 w-4" />{form.id ? "Guardar cambios" : "Crear regla"}</Button>
              {form.id > 0 && <Button onClick={() => setForm(EMPTY)}>Cancelar</Button>}
            </div>
            {err && <div className="mt-3"><ErrorBox error={{ message: err }} /></div>}
            <div className="mt-3"><Note>Push usa un tema privado de ntfy.sh (gratuito) y correo usa su propio SMTP: ambos se configuran con variables de entorno (ver Configuracion). Durante el silencio la notificacion queda en la app pero no se envia fuera.</Note></div>
          </Card>
          <Card title="Reglas configuradas">
            {!rules.data ? <Loading /> : <DataTable filename="reglas_alerta" rows={rules.data} columns={[
              { key: "name", label: "Nombre" }, { key: "rule_type", label: "Tipo" }, { key: "symbol", label: "Activo", render: (r) => r.symbol ?? "—" },
              { key: "params", label: "Parametros", value: (r) => JSON.stringify(r.params) }, { key: "cooldown_minutes", label: "Enfriamiento", align: "right" },
              { key: "channels", label: "Canales", value: (r) => r.channels.join(", ") },
              { key: "enabled", label: "Estado", render: (r) => <Badge kind={r.enabled ? "up" : "muted"}>{r.enabled ? "activa" : "pausada"}</Badge> },
              { key: "last_triggered_at", label: "Ultimo disparo", render: (r) => dt(r.last_triggered_at) },
              { key: "actions", label: "", render: (r) => <span className="flex gap-2">
                <button aria-label="Editar" onClick={() => setForm({ id: r.id, name: r.name, rule_type: r.rule_type, symbol: r.symbol ?? "BTC", params: { ...(types.data?.[r.rule_type]?.params ?? {}), ...r.params }, cooldown_minutes: r.cooldown_minutes, quiet_start: r.quiet_start?.slice(0, 5) ?? "", quiet_end: r.quiet_end?.slice(0, 5) ?? "", channels: r.channels, enabled: r.enabled })}><Pencil className="h-4 w-4 text-muted hover:text-text" /></button>
                <button aria-label="Eliminar" onClick={() => del(r.id)}><Trash2 className="h-4 w-4 text-muted hover:text-down" /></button></span> },
            ]} />}
          </Card>
        </>
      )}
    </div>
  );
}
