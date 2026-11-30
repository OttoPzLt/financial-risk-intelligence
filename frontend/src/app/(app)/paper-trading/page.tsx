"use client";

import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import DataTable from "@/components/DataTable";
import { AssetPicker } from "@/components/finance";
import { Badge, Button, Card, ErrorBox, Field, Loading, Note, PageHeader, Stat } from "@/components/ui";
import { apiSend, useApi } from "@/lib/api";
import { dt, money, num, pct, price, tone } from "@/lib/format";

type Account = { account: { id: number; name: string; initial_cash: number; cash: number; fee_pct: number; slippage_pct: number };
  holdings: { symbol: string; quantity: number; avg_cost: number; price: number | null; price_as_of: string | null; value: number; unrealized: number }[];
  positions_value: number; equity: number; return_pct: number; realized: number;
  orders: { id: number; symbol: string; side: string; quantity: number; reference_price: number; fill_price: number; fee: number; price_as_of: string; price_source: string; executed_at: string; note: string | null }[] };

export default function Paper() {
  const acc = useApi<Account[]>("/api/paper/accounts");
  const [picked, setSel] = useState<number | null>(null);
  const [newAcc, setNewAcc] = useState({ name: "", initial_cash: 10000, fee_pct: 0.1, slippage_pct: 0.05 });
  const [order, setOrder] = useState({ symbol: "BTC", side: "buy", quantity: 0.01, note: "" });
  const [err, setErr] = useState<string | null>(null);
  const cur = acc.data?.find((a) => a.account.id === picked) ?? acc.data?.[0];
  const sel = cur?.account.id ?? null;

  const create = async () => {
    setErr(null);
    try { await apiSend("/api/paper/accounts", "POST", { ...newAcc, fee_pct: newAcc.fee_pct / 100, slippage_pct: newAcc.slippage_pct / 100 }); setNewAcc({ ...newAcc, name: "" }); acc.reload(); }
    catch (e) { setErr((e as Error).message); }
  };
  const send = async () => {
    if (!cur) return;
    setErr(null);
    try { await apiSend(`/api/paper/accounts/${cur.account.id}/orders`, "POST", { ...order, note: order.note || null }); acc.reload(); }
    catch (e) { setErr((e as Error).message); }
  };
  const remove = async () => {
    if (!cur || !window.confirm(`Eliminar la cuenta simulada "${cur.account.name}" y todas sus ordenes?`)) return;
    await apiSend(`/api/paper/accounts/${cur.account.id}`, "DELETE"); setSel(null); acc.reload();
  };

  return (
    <div className="flex flex-col gap-4">
      <PageHeader title="Paper trading" subtitle="Simulacion de inversiones con dinero ficticio. Las ordenes se ejecutan al ultimo precio disponible (indicado con su fuente y hora) mas slippage y comision." />
      <Note kind="warn">Ninguna orden sale de esta aplicacion: no hay conexion con exchanges ni brokers.</Note>
      {err && <ErrorBox error={{ message: err }} />}
      <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
        <div className="flex flex-col gap-4">
          <Card title="Cuentas simuladas">
            {!acc.data ? <Loading /> : acc.data.length === 0 ? <p className="text-sm text-muted">Cree su primera cuenta.</p> : (
              <ul className="flex flex-col gap-1">{acc.data.map((a) => (
                <li key={a.account.id}><button onClick={() => setSel(a.account.id)} className={`flex w-full justify-between rounded-md px-2 py-1.5 text-sm ${sel === a.account.id ? "bg-accent/15" : "hover:bg-panel-2"}`}>
                  <span>{a.account.name}</span><span className={`num ${tone(a.return_pct)}`}>{pct(a.return_pct)}</span></button></li>))}
              </ul>
            )}
          </Card>
          <Card title="Nueva cuenta">
            <div className="flex flex-col gap-2">
              <Field label="Nombre"><input value={newAcc.name} onChange={(e) => setNewAcc({ ...newAcc, name: e.target.value })} /></Field>
              <Field label="Capital inicial (USD)"><input type="number" value={newAcc.initial_cash} onChange={(e) => setNewAcc({ ...newAcc, initial_cash: Number(e.target.value) })} /></Field>
              <div className="grid grid-cols-2 gap-2">
                <Field label="Comision %"><input type="number" step={0.01} value={newAcc.fee_pct} onChange={(e) => setNewAcc({ ...newAcc, fee_pct: Number(e.target.value) })} /></Field>
                <Field label="Slippage %"><input type="number" step={0.01} value={newAcc.slippage_pct} onChange={(e) => setNewAcc({ ...newAcc, slippage_pct: Number(e.target.value) })} /></Field>
              </div>
              <Button kind="primary" onClick={create} disabled={!newAcc.name}><Plus className="h-4 w-4" />Crear cuenta</Button>
            </div>
          </Card>
        </div>
        {cur ? (
          <div className="flex min-w-0 flex-col gap-4">
            <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
              <Stat label="Patrimonio" value={money(cur.equity)} />
              <Stat label="Efectivo" value={money(cur.account.cash)} />
              <Stat label="Posiciones" value={money(cur.positions_value)} />
              <Stat label="Rentabilidad" value={pct(cur.return_pct)} toneClass={tone(cur.return_pct)} />
              <Stat label="P&L realizado" value={money(cur.realized)} toneClass={tone(cur.realized)} />
            </div>
            <Card title="Nueva orden simulada" actions={<Button small kind="danger" onClick={remove}><Trash2 className="h-3.5 w-3.5" />Eliminar cuenta</Button>}>
              <div className="flex flex-wrap items-end gap-3">
                <AssetPicker value={order.symbol} onChange={(s) => setOrder({ ...order, symbol: s })} />
                <Field label="Lado"><select value={order.side} onChange={(e) => setOrder({ ...order, side: e.target.value })}><option value="buy">Compra</option><option value="sell">Venta</option></select></Field>
                <Field label="Cantidad"><input type="number" step="any" value={order.quantity} onChange={(e) => setOrder({ ...order, quantity: Number(e.target.value) })} className="w-28" /></Field>
                <Field label="Nota (tesis)"><input value={order.note} onChange={(e) => setOrder({ ...order, note: e.target.value })} className="w-64" maxLength={300} /></Field>
                <Button kind="primary" onClick={send}>Simular orden</Button>
              </div>
            </Card>
            <Card title="Posiciones">
              <DataTable filename="paper_posiciones" searchable={false} rows={cur.holdings} empty="Sin posiciones" columns={[
                { key: "symbol", label: "Activo" }, { key: "quantity", label: "Cantidad", align: "right", render: (h) => num(h.quantity, 6) },
                { key: "avg_cost", label: "Costo medio", align: "right", render: (h) => price(h.avg_cost) }, { key: "price", label: "Precio", align: "right", render: (h) => price(h.price) },
                { key: "value", label: "Valor", align: "right", render: (h) => money(h.value) },
                { key: "unrealized", label: "No realizado", align: "right", render: (h) => <span className={tone(h.unrealized)}>{money(h.unrealized)}</span> },
                { key: "price_as_of", label: "Precio al", render: (h) => dt(h.price_as_of) },
              ]} />
            </Card>
            <Card title="Ordenes ejecutadas (simuladas)">
              <DataTable filename="paper_ordenes" rows={cur.orders} columns={[
                { key: "executed_at", label: "Fecha", render: (o) => dt(o.executed_at) }, { key: "symbol", label: "Activo" },
                { key: "side", label: "Lado", render: (o) => <Badge kind={o.side === "buy" ? "up" : "down"}>{o.side === "buy" ? "compra" : "venta"}</Badge> },
                { key: "quantity", label: "Cantidad", align: "right", render: (o) => num(o.quantity, 6) },
                { key: "reference_price", label: "Precio ref.", align: "right", render: (o) => price(o.reference_price) },
                { key: "fill_price", label: "Ejecucion", align: "right", render: (o) => price(o.fill_price) },
                { key: "fee", label: "Comision", align: "right", render: (o) => money(o.fee) },
                { key: "price_source", label: "Fuente precio", hideOnMobile: true }, { key: "note", label: "Nota", hideOnMobile: true },
              ]} />
            </Card>
          </div>
        ) : <Card><p className="text-sm text-muted">Seleccione o cree una cuenta.</p></Card>}
      </div>
    </div>
  );
}
