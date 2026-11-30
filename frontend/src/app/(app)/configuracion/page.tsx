"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import DataTable from "@/components/DataTable";
import { useMe } from "@/components/Shell";
import { Badge, Button, Card, ErrorBox, Field, Loading, Note, PageHeader, Tabs } from "@/components/ui";
import { apiSend, useApi } from "@/lib/api";
import { dt } from "@/lib/format";

type Settings = { app: { key: string; value: unknown; description: string | null; editable: boolean; updated_at: string }[];
  environment: { env: string; public_registration: boolean; session_hours: number; rate_limit_per_minute: number; keys_configured: Record<string, boolean>;
    notifications: Record<string, boolean>; yahoo_unofficial_enabled: boolean } };
type AuditRow = { ts: string; user: string | null; action: string; entity: string | null; entity_id: string | null; ip: string | null; details: unknown };

export default function Configuracion() {
  const me = useMe();
  const [tab, setTab] = useState<"parametros" | "seguridad" | "auditoria">("parametros");
  return (
    <div className="flex flex-col gap-4">
      <PageHeader title="Configuracion" subtitle="Parametros analiticos, retencion, notificaciones, seguridad de la cuenta y bitacora de auditoria." />
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "parametros", label: "Parametros" }, { id: "seguridad", label: "Seguridad" }, ...(me?.role === "admin" ? [{ id: "auditoria" as const, label: "Auditoria" }] : [])]} />
      {tab === "parametros" && <Params admin={me?.role === "admin"} />}
      {tab === "seguridad" && <Security />}
      {tab === "auditoria" && <Audit />}
    </div>
  );
}

function Params({ admin }: { admin: boolean }) {
  const s = useApi<Settings>("/api/meta/settings");
  const [vals, setVals] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  if (!s.data) return s.error ? <ErrorBox error={s.error} /> : <Loading />;
  const save = async (key: string, raw: string) => {
    setErr(null);
    try {
      let value: unknown = raw;
      try { value = JSON.parse(raw); } catch { /* texto plano */ }
      await apiSend(`/api/meta/settings/${key}`, "PUT", { value }); setMsg(`${key} actualizado`); s.reload();
    } catch (e) { setErr((e as Error).message); }
  };
  const env = s.data.environment;
  return (
    <div className="grid gap-4 xl:grid-cols-[1fr_380px]">
      <Card title="Parametros de la aplicacion">
        {msg && <p className="mb-2 text-sm text-up">{msg}</p>}{err && <div className="mb-2"><ErrorBox error={{ message: err }} /></div>}
        <div className="flex flex-col divide-y divide-line">
          {s.data.app.filter((a) => !a.key.startsWith("bank_last")).map((a) => {
            const cur = vals[a.key] ?? JSON.stringify(a.value);
            return (
              <div key={a.key} className="flex flex-wrap items-end gap-3 py-3">
                <div className="min-w-60 flex-1"><div className="font-mono text-sm">{a.key}</div><div className="text-xs text-muted">{a.description}</div><div className="text-[11px] text-faint">actualizado {dt(a.updated_at)}</div></div>
                <input value={cur} disabled={!a.editable || !admin} onChange={(e) => setVals({ ...vals, [a.key]: e.target.value })} className="w-80 font-mono text-xs" aria-label={a.key} />
                {a.editable && admin && <Button small onClick={() => save(a.key, cur)} disabled={vals[a.key] === undefined}>Guardar</Button>}
              </div>
            );
          })}
        </div>
      </Card>
      <div className="flex flex-col gap-4">
        <Card title="Entorno y credenciales externas">
          <dl className="flex flex-col gap-1.5 text-sm">
            <div className="flex justify-between"><dt className="text-muted">Ambiente</dt><dd><Badge kind={env.env === "production" ? "up" : "warn"}>{env.env}</Badge></dd></div>
            <div className="flex justify-between"><dt className="text-muted">Registro publico</dt><dd><Badge kind={env.public_registration ? "down" : "up"}>{env.public_registration ? "habilitado" : "deshabilitado"}</Badge></dd></div>
            <div className="flex justify-between"><dt className="text-muted">Duracion de sesion</dt><dd>{env.session_hours} h</dd></div>
            <div className="flex justify-between"><dt className="text-muted">Rate limit</dt><dd>{env.rate_limit_per_minute}/min por IP</dd></div>
            {Object.entries(env.keys_configured).map(([k, v]) => <div key={k} className="flex justify-between"><dt className="text-muted">Clave {k}</dt><dd><Badge kind={v ? "up" : "muted"}>{v ? "configurada" : "no configurada"}</Badge></dd></div>)}
            {Object.entries(env.notifications).map(([k, v]) => <div key={k} className="flex justify-between"><dt className="text-muted">{k}</dt><dd><Badge kind={v ? "up" : "muted"}>{v ? "activo" : "no configurado"}</Badge></dd></div>)}
            <div className="flex justify-between"><dt className="text-muted">Yahoo (no oficial)</dt><dd><Badge kind={env.yahoo_unofficial_enabled ? "warn" : "muted"}>{env.yahoo_unofficial_enabled ? "habilitado" : "deshabilitado"}</Badge></dd></div>
          </dl>
          <div className="mt-3"><Note>Las claves se definen como variables de entorno del backend (archivo .env local o secretos del proveedor); nunca se muestran ni se guardan en la base de datos.</Note></div>
        </Card>
      </div>
    </div>
  );
}

function Security() {
  const router = useRouter();
  const [f, setF] = useState({ current_password: "", new_password: "", confirm: "" });
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const change = async () => {
    setErr(null);
    if (f.new_password !== f.confirm) { setErr("La confirmacion no coincide"); return; }
    try { await apiSend("/api/auth/password", "POST", { current_password: f.current_password, new_password: f.new_password }); setMsg("Contrasenia actualizada. Todas las sesiones fueron cerradas."); setTimeout(() => router.replace("/login"), 1500); }
    catch (e) { setErr((e as Error).message); }
  };
  const logoutAll = async () => { await apiSend("/api/auth/logout?all_sessions=true", "POST"); router.replace("/login"); };
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="Cambiar contrasenia">
        <div className="flex max-w-sm flex-col gap-3">
          <Field label="Contrasenia actual"><input type="password" autoComplete="current-password" value={f.current_password} onChange={(e) => setF({ ...f, current_password: e.target.value })} /></Field>
          <Field label="Nueva contrasenia (min. 10 caracteres)"><input type="password" autoComplete="new-password" minLength={10} value={f.new_password} onChange={(e) => setF({ ...f, new_password: e.target.value })} /></Field>
          <Field label="Confirmar"><input type="password" autoComplete="new-password" value={f.confirm} onChange={(e) => setF({ ...f, confirm: e.target.value })} /></Field>
          <Button kind="primary" onClick={change} disabled={f.new_password.length < 10}>Actualizar</Button>
          {msg && <p className="text-sm text-up">{msg}</p>}{err && <ErrorBox error={{ message: err }} />}
        </div>
      </Card>
      <Card title="Sesiones">
        <p className="text-sm text-muted">Cerrar todas las sesiones invalida cualquier cookie emitida (incremento de version del token).</p>
        <div className="mt-3"><Button kind="danger" onClick={logoutAll}>Cerrar todas las sesiones</Button></div>
        <div className="mt-4"><Note>Controles activos: contrasenias con scrypt, cookie HttpOnly + SameSite, token CSRF, bloqueo tras 5 intentos, rate limiting, cabeceras de seguridad y consultas parametrizadas.</Note></div>
      </Card>
    </div>
  );
}

function Audit() {
  const a = useApi<AuditRow[]>("/api/meta/audit?limit=1000");
  if (!a.data) return a.error ? <ErrorBox error={a.error} /> : <Loading />;
  return (
    <Card title="Bitacora de auditoria">
      <DataTable filename="auditoria" rows={a.data} initialSort={{ key: "ts", dir: "desc" }} columns={[
        { key: "ts", label: "Fecha", render: (r) => dt(r.ts) }, { key: "user", label: "Usuario", render: (r) => r.user ?? "—" }, { key: "action", label: "Accion" },
        { key: "entity", label: "Entidad", render: (r) => (r.entity ? `${r.entity} ${r.entity_id ?? ""}` : "—") }, { key: "ip", label: "IP", hideOnMobile: true },
        { key: "details", label: "Detalle", value: (r) => JSON.stringify(r.details), render: (r) => <code className="line-clamp-2 text-[11px] text-muted">{r.details ? JSON.stringify(r.details) : ""}</code> },
      ]} />
    </Card>
  );
}
