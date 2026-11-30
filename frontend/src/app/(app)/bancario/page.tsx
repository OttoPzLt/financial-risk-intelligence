"use client";

import { RefreshCw } from "lucide-react";
import { useState } from "react";
import DataTable from "@/components/DataTable";
import Plot, { COLORS } from "@/components/Plot";
import { useMe } from "@/components/Shell";
import { Badge, Button, Card, ErrorBox, Field, Loading, Note, PageHeader, Stat, Tabs } from "@/components/ui";
import { apiGet, apiSend, useApi } from "@/lib/api";
import { compact, dt, money, num, pct } from "@/lib/format";

type CM = { tn: number; fp: number; fn: number; tp: number };
type Layer = { precision: number; recall: number; f1: number; confusion_matrix: CM; pr_auc?: number };
type Overview = { disclaimer: string; transactions: number; synthetic_illicit_labels: number; total_amount: number; customers: number; pep_customers: number;
  kyc_levels: Record<string, number>; by_type: Record<string, number>; alerts_by_status: Record<string, number>; alerts_by_kind: Record<string, number>;
  statistical_anomalies: number; confirmed_fraud: number; requires_review: number; segments: { segment: string; customers: number; avg_risk: number; avg_income: number }[];
  monthly: { month: string; transactions: number; high_risk: number }[];
  last_monitoring: { threshold: number; layers_test: Record<string, Layer>; model: { periods: Record<string, string[]>; threshold: number; feature_importance: [string, number][] };
    false_positives_by_scenario: Record<string, number>; false_negatives_by_scenario: Record<string, number>; run_at: string } | null };
type Alert = { id: number; customer_id: number; customer_code: string; customer_name: string; amount: number; currency: string; txn_type: string; txn_ts: string; kind: string;
  risk_score: number; priority: string; reasons: string[]; status: string; assigned_to: string | null; resolution_note: string | null; created_at: string };
type Rule = { code: string; description: string; params: Record<string, number | string[]>; weight: number; enabled: boolean; typology: string };

const STATUS_KIND: Record<string, string> = { nueva: "info", en_investigacion: "warn", escalada: "down", cerrada_falso_positivo: "muted", fraude_confirmado: "down", cerrada_sin_accion: "muted" };
const LAYER_LABEL: Record<string, string> = { solo_reglas: "Solo reglas", solo_isolation_forest: "Solo Isolation Forest", modelo_supervisado: "Random Forest supervisado", risk_score_combinado: "Risk score combinado" };

export default function Bancario() {
  const [tab, setTab] = useState<"resumen" | "alertas" | "clientes" | "transacciones" | "modelos" | "reglas">("resumen");
  const ov = useApi<Overview>("/api/banking/overview");
  return (
    <div className="flex flex-col gap-4">
      <PageHeader title="Riesgo bancario LegalTech" subtitle="Monitoreo transaccional, prevencion de fraude y AML/KYC sobre un conjunto 100 % sintetico y reproducible." />
      <Note kind="warn">{ov.data?.disclaimer ?? "Simulacion educativa con datos sinteticos."}</Note>
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "resumen", label: "Resumen AML/KYC" }, { id: "alertas", label: "Centro de alertas" }, { id: "clientes", label: "Clientes y segmentos" },
        { id: "transacciones", label: "Transacciones" }, { id: "modelos", label: "Evaluacion de modelos" }, { id: "reglas", label: "Reglas y umbral" }]} />
      {ov.error && <ErrorBox error={ov.error} />}
      {tab === "resumen" && (ov.data ? <Summary d={ov.data} onRegenerated={ov.reload} /> : <Loading />)}
      {tab === "alertas" && <Alerts />}
      {tab === "clientes" && <Customers />}
      {tab === "transacciones" && <Transactions />}
      {tab === "modelos" && (ov.data?.last_monitoring ? <Models m={ov.data.last_monitoring} /> : <Loading />)}
      {tab === "reglas" && <Rules onSaved={ov.reload} />}
    </div>
  );
}

function Summary({ d, onRegenerated }: { d: Overview; onRegenerated: () => void }) {
  const me = useMe();
  const [busy, setBusy] = useState(false);
  const regen = async () => {
    if (!window.confirm("Regenerar el conjunto sintetico reemplaza clientes, transacciones y alertas (incluidas las investigaciones). Continuar?")) return;
    setBusy(true); try { await apiSend("/api/banking/generate", "POST"); onRegenerated(); } finally { setBusy(false); }
  };
  return (
    <>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
        <Stat label="Transacciones" value={d.transactions.toLocaleString("es-GT")} sub={`Monto total ${compact(d.total_amount)}`} />
        <Stat label="Clientes" value={d.customers} sub={`${d.pep_customers} PEP`} />
        <Stat label="Anomalias estadisticas" value={d.statistical_anomalies} sub="Isolation Forest p99" toneClass="text-info" />
        <Stat label="Requieren revision" value={d.requires_review} sub="nuevas, en investigacion o escaladas" toneClass="text-warn" />
        <Stat label="Fraude confirmado" value={d.confirmed_fraud} sub="solo tras cierre del analista" toneClass="text-down" />
        <Stat label="Falsos positivos cerrados" value={d.alerts_by_status.cerrada_falso_positivo ?? 0} />
        <Stat label="Etiquetas ilicitas" value={d.synthetic_illicit_labels} sub={pct(d.synthetic_illicit_labels / d.transactions, 2, false) + " (verdad sintetica)"} />
        <Stat label="KYC reforzado" value={d.kyc_levels.reforzado ?? 0} sub={`estandar ${d.kyc_levels.estandar ?? 0} · basico ${d.kyc_levels.basico ?? 0}`} />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Volumen mensual y operaciones de alto riesgo">
          <Plot height={280} data={[
            { type: "bar", x: d.monthly.map((m) => m.month), y: d.monthly.map((m) => m.transactions), name: "Transacciones", marker: { color: COLORS.accent } },
            { type: "scatter", mode: "lines+markers", x: d.monthly.map((m) => m.month), y: d.monthly.map((m) => m.high_risk), name: "Risk score >= 55", yaxis: "y2", line: { color: COLORS.down } },
          ]} layout={{ yaxis2: { overlaying: "y", side: "right", showgrid: false } }} />
        </Card>
        <Card title="Alertas por estado y por origen">
          <Plot height={280} data={[
            { type: "pie", labels: Object.keys(d.alerts_by_status), values: Object.values(d.alerts_by_status), hole: 0.5, domain: { x: [0, 0.48] }, name: "estado", marker: { colors: COLORS.series } },
            { type: "pie", labels: Object.keys(d.alerts_by_kind), values: Object.values(d.alerts_by_kind), hole: 0.5, domain: { x: [0.52, 1] }, name: "origen", marker: { colors: COLORS.series.slice(4) } },
          ]} layout={{ showlegend: false, margin: { l: 10, r: 10, t: 10, b: 10 }, hovermode: "closest" }} />
        </Card>
      </div>
      <Card title="Diferencias conceptuales">
        <div className="grid gap-3 text-sm md:grid-cols-3">
          <div className="rounded-lg border border-info/30 bg-info/5 p-3"><b className="text-info">Anomalia estadistica</b><p className="mt-1 text-xs text-muted">Operacion inusual para el modelo no supervisado. Puede ser totalmente legitima (bono, venta de un vehiculo).</p></div>
          <div className="rounded-lg border border-warn/30 bg-warn/5 p-3"><b className="text-warn">Requiere revision</b><p className="mt-1 text-xs text-muted">Alerta con risk score sobre el umbral. Un analista debe investigarla antes de concluir.</p></div>
          <div className="rounded-lg border border-down/30 bg-down/5 p-3"><b className="text-down">Fraude confirmado</b><p className="mt-1 text-xs text-muted">Solo cuando la investigacion se cierra con ese estado, con trazabilidad del usuario y la nota.</p></div>
        </div>
      </Card>
      {me?.role === "admin" && <div><Button onClick={regen} disabled={busy}><RefreshCw className="h-4 w-4" />{busy ? "Regenerando..." : "Regenerar datos sinteticos y monitoreo"}</Button></div>}
    </>
  );
}

function Alerts() {
  const [status, setStatus] = useState("nueva");
  const [priority, setPriority] = useState("");
  const a = useApi<{ total: number; transitions: Record<string, string[]>; items: Alert[] }>(`/api/banking/alerts?limit=500${status ? `&status=${status}` : ""}${priority ? `&priority=${priority}` : ""}`);
  const [sel, setSel] = useState<Alert | null>(null);
  const [events, setEvents] = useState<{ ts: string; user: string; from: string | null; to: string; note: string | null }[]>([]);
  const [note, setNote] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const open = async (al: Alert) => { setSel(al); setNote(""); setErr(null); setEvents(await apiGet(`/api/banking/alerts/${al.id}/events`)); };
  const change = async (to: string) => {
    if (!sel) return;
    setErr(null);
    try { await apiSend(`/api/banking/alerts/${sel.id}/status`, "POST", { status: to, note: note || null }); a.reload(); await open({ ...sel, status: to }); }
    catch (e) { setErr((e as Error).message); }
  };
  return (
    <div className="grid gap-4 xl:grid-cols-[1fr_420px]">
      <Card title={`Alertas (${a.data?.total ?? "…"})`} actions={<>
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Estado"><option value="">Todos los estados</option>{Object.keys(STATUS_KIND).map((s) => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}</select>
        <select value={priority} onChange={(e) => setPriority(e.target.value)} aria-label="Prioridad"><option value="">Toda prioridad</option><option value="alta">alta</option><option value="media">media</option><option value="baja">baja</option></select></>}>
        {!a.data ? <Loading /> : <DataTable filename="alertas_bancarias" rows={a.data.items} initialSort={{ key: "risk_score", dir: "desc" }} columns={[
          { key: "id", label: "#", render: (r) => <button className="text-accent" onClick={() => open(r)}>{r.id}</button> },
          { key: "customer_code", label: "Cliente", render: (r) => <button className="text-left hover:text-accent" onClick={() => open(r)}>{r.customer_code}</button> },
          { key: "txn_ts", label: "Fecha", render: (r) => dt(r.txn_ts), hideOnMobile: true }, { key: "txn_type", label: "Tipo", hideOnMobile: true },
          { key: "amount", label: "Monto", align: "right", render: (r) => money(r.amount, r.currency) },
          { key: "risk_score", label: "Score", align: "right", render: (r) => num(r.risk_score, 1) },
          { key: "priority", label: "Prioridad", render: (r) => <Badge kind={r.priority === "alta" ? "down" : r.priority === "media" ? "warn" : "muted"}>{r.priority}</Badge> },
          { key: "kind", label: "Origen", hideOnMobile: true }, { key: "status", label: "Estado", render: (r) => <Badge kind={STATUS_KIND[r.status]}>{r.status.replace(/_/g, " ")}</Badge> },
        ]} />}
      </Card>
      <Card title={sel ? `Alerta #${sel.id} · ${sel.customer_name}` : "Detalle de la alerta"}>
        {!sel ? <p className="text-sm text-muted">Seleccione una alerta para investigarla.</p> : (
          <div className="flex flex-col gap-3 text-sm">
            <div className="flex flex-wrap gap-1.5"><Badge kind={STATUS_KIND[sel.status]}>{sel.status.replace(/_/g, " ")}</Badge><Badge>{sel.kind}</Badge><Badge kind="warn">score {num(sel.risk_score, 1)}</Badge></div>
            <p>{sel.txn_type} de <b>{money(sel.amount, sel.currency)}</b> el {dt(sel.txn_ts)}</p>
            <div><h4 className="text-xs font-semibold uppercase text-muted">Motivos</h4><ul className="list-disc pl-4 text-xs text-muted">{sel.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul></div>
            <CustomerMini id={sel.customer_id} />
            <Field label="Nota de investigacion"><textarea rows={3} value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} /></Field>
            <div className="flex flex-wrap gap-2">{(a.data?.transitions[sel.status] ?? []).map((t) => <Button small key={t} kind={t === "fraude_confirmado" ? "danger" : "default"} onClick={() => change(t)}>{t.replace(/_/g, " ")}</Button>)}</div>
            {err && <ErrorBox error={{ message: err }} />}
            <div><h4 className="text-xs font-semibold uppercase text-muted">Trazabilidad</h4>
              <ol className="mt-1 border-l border-line pl-3 text-xs">{events.length === 0 && <li className="text-faint">Sin cambios de estado.</li>}{events.map((e, i) => <li key={i} className="mb-1.5"><span className="text-faint">{dt(e.ts)}</span> · <b>{e.user}</b>: {e.from ?? "—"} → {e.to}{e.note && <div className="text-muted">{e.note}</div>}</li>)}</ol></div>
          </div>
        )}
      </Card>
    </div>
  );
}

function CustomerMini({ id }: { id: number }) {
  const c = useApi<{ customer: Record<string, unknown>; profile: { type: string; count: number; avg: number; max: number }[]; alerts: { id: number }[] }>(`/api/banking/customers/${id}`);
  if (!c.data) return <Loading label="Cargando perfil..." />;
  const k = c.data.customer;
  return (
    <div className="rounded-lg border border-line bg-panel-2 p-2 text-xs">
      <div className="font-medium">{String(k.code)} · {String(k.occupation)} · KYC {String(k.kyc_level)}{k.is_pep ? " · PEP" : ""}</div>
      <div className="text-muted">Ingreso mensual Q{num(k.monthly_income as number, 0)} · segmento {String(k.segment ?? "—")} · cuenta desde {dt(k.opened_at as string, false)} · {c.data.alerts.length} alertas</div>
      <div className="num mt-1 text-faint">{c.data.profile.map((p) => `${p.type}: ${p.count} (media ${num(p.avg, 0)})`).join(" · ")}</div>
    </div>
  );
}

function Customers() {
  const [segment, setSegment] = useState("");
  const c = useApi<{ total: number; items: Record<string, unknown>[] }>(`/api/banking/customers?limit=500${segment ? `&segment=${segment}` : ""}`);
  const [profile, setProfile] = useState<{ customer: Record<string, unknown>; profile: { type: string; count: number; avg: number; max: number }[]; transactions: Record<string, unknown>[]; alerts: { id: number; status: string; risk_score: number }[] } | null>(null);
  const openProfile = async (id: number) => setProfile(await apiGet(`/api/banking/customers/${id}`));
  return (
    <div className="flex flex-col gap-4">
      <Card title={`Clientes (${c.data?.total ?? "…"})`} actions={<select value={segment} onChange={(e) => setSegment(e.target.value)} aria-label="Segmento"><option value="">Todos los segmentos</option>{["alto_valor", "internacional", "intensivo_efectivo", "transaccional_frecuente"].map((s) => <option key={s} value={s}>{s}</option>)}</select>}>
        {!c.data ? <Loading /> : <DataTable filename="clientes_sinteticos" rows={c.data.items} initialSort={{ key: "risk_score", dir: "desc" }} columns={[
          { key: "code", label: "Codigo", render: (r) => <button className="text-accent" onClick={() => openProfile(r.id as number)}>{r.code as string}</button> },
          { key: "full_name", label: "Nombre (ficticio)" }, { key: "customer_type", label: "Tipo", hideOnMobile: true }, { key: "occupation", label: "Ocupacion", hideOnMobile: true },
          { key: "monthly_income", label: "Ingreso GTQ", align: "right", render: (r) => num(r.monthly_income as number, 0) },
          { key: "kyc_level", label: "KYC" }, { key: "is_pep", label: "PEP", render: (r) => (r.is_pep ? <Badge kind="warn">PEP</Badge> : "") },
          { key: "segment", label: "Segmento (K-Means)" }, { key: "risk_score", label: "Riesgo p95", align: "right", render: (r) => num(r.risk_score as number, 1) },
        ]} />}
      </Card>
      {profile && (
        <Card title={`Perfil historico · ${profile.customer.code} · ${profile.customer.full_name}`}>
          <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
            <dl className="grid grid-cols-2 gap-2 text-xs">
              {["occupation", "monthly_income", "kyc_level", "declared_risk", "is_pep", "region", "opened_at", "segment"].map((k) => <div key={k}><dt className="text-faint">{k}</dt><dd>{String(profile.customer[k] ?? "—")}</dd></div>)}
              <div className="col-span-2 mt-2"><dt className="text-faint">Perfil transaccional</dt>{profile.profile.map((p) => <dd key={p.type} className="num">{p.type}: {p.count} op. · media {num(p.avg, 0)} · max {num(p.max, 0)}</dd>)}</div>
            </dl>
            <Plot height={260} data={[{ type: "scatter", mode: "markers", x: profile.transactions.map((t) => t.ts as string), y: profile.transactions.map((t) => t.amount as number),
              marker: { size: 7, color: profile.transactions.map((t) => (t.risk_score as number) ?? 0), colorscale: [[0, "#2fd4a7"], [0.55, "#f5b84b"], [1, "#ff6b81"]], cmin: 0, cmax: 100, showscale: true, colorbar: { title: { text: "score" }, thickness: 10 } },
              text: profile.transactions.map((t) => `${t.txn_type} · ${t.channel} · ${t.counterparty_country}`) }]} layout={{ yaxis: { type: "log", title: { text: "Monto" } }, hovermode: "closest" }} />
          </div>
        </Card>
      )}
    </div>
  );
}

function Transactions() {
  const [min, setMin] = useState(50);
  const [label, setLabel] = useState("");
  const t = useApi<{ total: number; items: Record<string, unknown>[] }>(`/api/banking/transactions?limit=1000&min_score=${min}${label ? `&label=${label}` : ""}`);
  return (
    <Card title={`Monitoreo transaccional (${t.data?.total ?? "…"} con score >= ${min})`} actions={<>
      <Field label=""><input type="number" min={0} max={100} value={min} onChange={(e) => setMin(Number(e.target.value))} className="w-20" aria-label="Score minimo" /></Field>
      <select value={label} onChange={(e) => setLabel(e.target.value)} aria-label="Etiqueta"><option value="">Toda etiqueta</option><option value="true">Ilicita (sintetica)</option><option value="false">Legitima (sintetica)</option></select></>}>
      {!t.data ? <Loading /> : <DataTable filename="transacciones_monitoreo" rows={t.data.items} initialSort={{ key: "risk_score", dir: "desc" }} columns={[
        { key: "ts", label: "Fecha", render: (r) => dt(r.ts as string) }, { key: "customer_code", label: "Cliente" }, { key: "txn_type", label: "Tipo" },
        { key: "amount", label: "Monto", align: "right", render: (r) => money(r.amount as number, r.currency as string) }, { key: "channel", label: "Canal", hideOnMobile: true },
        { key: "counterparty_country", label: "Pais", hideOnMobile: true }, { key: "rule_score", label: "Reglas", align: "right", render: (r) => num(r.rule_score as number) },
        { key: "anomaly_score", label: "Anomalia", align: "right", render: (r) => pct(r.anomaly_score as number, 1, false) },
        { key: "model_probability", label: "Modelo", align: "right", render: (r) => num(r.model_probability as number, 3) },
        { key: "risk_score", label: "Score", align: "right", render: (r) => num(r.risk_score as number, 1) },
        { key: "scenario", label: "Escenario sintetico", render: (r) => (r.scenario ? <Badge kind={r.is_fraud_label ? "down" : "muted"}>{r.scenario as string}</Badge> : "") },
      ]} />}
    </Card>
  );
}

function CMBox({ cm }: { cm: CM }) {
  return (
    <div className="grid w-56 grid-cols-[auto_1fr_1fr] gap-1 text-center text-xs">
      <span /><span className="text-faint">Pred. legitima</span><span className="text-faint">Pred. ilicita</span>
      <span className="pr-1 text-right text-faint">Real legitima</span><span className="num rounded bg-up/10 p-2">{cm.tn}</span><span className="num rounded bg-warn/15 p-2">{cm.fp}<br /><span className="text-[9px]">FP</span></span>
      <span className="pr-1 text-right text-faint">Real ilicita</span><span className="num rounded bg-down/15 p-2">{cm.fn}<br /><span className="text-[9px]">FN</span></span><span className="num rounded bg-up/20 p-2">{cm.tp}</span>
    </div>
  );
}

function Models({ m }: { m: NonNullable<Overview["last_monitoring"]> }) {
  return (
    <div className="flex flex-col gap-4">
      <Note>Evaluacion en el bloque temporal de prueba ({m.model.periods.test.join(" a ")}), nunca visto en entrenamiento ({m.model.periods.train.join(" a ")}). Umbral del modelo elegido en validacion: {num(m.model.threshold, 3)}. Umbral de alerta: {m.threshold}. Ultima ejecucion {dt(m.run_at)}.</Note>
      <div className="grid gap-4 md:grid-cols-2">
        {Object.entries(m.layers_test).map(([k, l]) => (
          <Card key={k} title={LAYER_LABEL[k] ?? k}>
            <div className="flex flex-wrap items-center gap-6">
              <CMBox cm={l.confusion_matrix} />
              <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
                <dt className="text-muted">Precision</dt><dd className="num">{pct(l.precision, 1, false)}</dd>
                <dt className="text-muted">Recall</dt><dd className="num">{pct(l.recall, 1, false)}</dd>
                <dt className="text-muted">F1</dt><dd className="num">{num(l.f1, 3)}</dd>
                {l.pr_auc !== undefined && <><dt className="text-muted">PR-AUC</dt><dd className="num">{num(l.pr_auc, 3)}</dd></>}
              </dl>
            </div>
          </Card>
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Falsos positivos por escenario"><Plot height={240} data={[{ type: "bar", x: Object.keys(m.false_positives_by_scenario), y: Object.values(m.false_positives_by_scenario), marker: { color: COLORS.warn } }]} layout={{ hovermode: "closest" }} /></Card>
        <Card title="Falsos negativos por escenario"><Plot height={240} data={[{ type: "bar", x: Object.keys(m.false_negatives_by_scenario), y: Object.values(m.false_negatives_by_scenario), marker: { color: COLORS.down } }]} layout={{ hovermode: "closest" }} /></Card>
        <Card title="Importancia de variables (RF)"><Plot height={240} data={[{ type: "bar", orientation: "h", y: m.model.feature_importance.map((f) => f[0]).reverse(), x: m.model.feature_importance.map((f) => f[1]).reverse(), marker: { color: COLORS.accent } }]} layout={{ margin: { l: 120, r: 10, t: 10, b: 30 }, hovermode: "closest" }} /></Card>
      </div>
      <Note kind="warn">Con datos sinteticos los escenarios ilicitos son mas separables que en la realidad, por lo que las metricas del modelo supervisado son optimistas. En un banco real las etiquetas llegan tarde, son incompletas y la tasa base es mucho menor.</Note>
    </div>
  );
}

function Rules({ onSaved }: { onSaved: () => void }) {
  const r = useApi<Rule[]>("/api/banking/rules");
  const [edit, setEdit] = useState<Record<string, { weight: number; enabled: boolean; params: string }>>({});
  const [thr, setThr] = useState(55);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const save = async (rule: Rule) => {
    const e = edit[rule.code]; if (!e) return;
    setErr(null);
    try { await apiSend(`/api/banking/rules/${rule.code}`, "PUT", { weight: e.weight, enabled: e.enabled, params: JSON.parse(e.params) }); setMsg(`Regla ${rule.code} guardada`); r.reload(); }
    catch (x) { setErr((x as Error).message); }
  };
  const rerun = async () => {
    setBusy(true); setErr(null);
    try { await apiSend("/api/banking/threshold", "PUT", { threshold: thr }); const res = await apiSend<{ alerts_created: number }>("/api/banking/monitor", "POST"); setMsg(`Monitoreo re-ejecutado: ${res.alerts_created} alertas nuevas (las alertas ya trabajadas se conservan).`); onSaved(); }
    catch (x) { setErr((x as Error).message); } finally { setBusy(false); }
  };
  if (!r.data) return <Loading />;
  return (
    <div className="flex flex-col gap-4">
      <Card title="Umbral de alerta y re-ejecucion">
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Risk score minimo para alertar (10-95)"><input type="number" min={10} max={95} value={thr} onChange={(e) => setThr(Number(e.target.value))} className="w-24" /></Field>
          <Button kind="primary" onClick={rerun} disabled={busy}>{busy ? "Ejecutando..." : "Guardar umbral y re-ejecutar monitoreo"}</Button>
        </div>
        <p className="mt-2 text-xs text-muted">Un umbral bajo aumenta el recall y los falsos positivos (mas carga para analistas); uno alto los reduce pero deja escapar casos.</p>
      </Card>
      {msg && <p className="text-sm text-up">{msg}</p>}{err && <ErrorBox error={{ message: err }} />}
      <div className="grid gap-3 lg:grid-cols-2">
        {r.data.map((rule) => {
          const e = edit[rule.code] ?? { weight: rule.weight, enabled: rule.enabled, params: JSON.stringify(rule.params) };
          return (
            <Card key={rule.code} title={<span>{rule.code} <Badge kind="accent">{rule.typology}</Badge></span>}>
              <p className="text-xs text-muted">{rule.description}</p>
              <div className="mt-2 flex flex-wrap items-end gap-2">
                <Field label="Peso"><input type="number" step={0.5} value={e.weight} onChange={(x) => setEdit({ ...edit, [rule.code]: { ...e, weight: Number(x.target.value) } })} className="w-20" /></Field>
                <Field label="Parametros (JSON)"><input value={e.params} onChange={(x) => setEdit({ ...edit, [rule.code]: { ...e, params: x.target.value } })} className="w-72 font-mono text-xs" /></Field>
                <label className="flex items-center gap-1.5 text-xs text-muted"><input type="checkbox" checked={e.enabled} onChange={(x) => setEdit({ ...edit, [rule.code]: { ...e, enabled: x.target.checked } })} />activa</label>
                <Button small onClick={() => save(rule)} disabled={!edit[rule.code]}>Guardar</Button>
              </div>
            </Card>
          );
        })}
      </div>
    </div>
  );
}
