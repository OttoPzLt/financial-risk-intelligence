"use client";

import { ArrowDown, ArrowUp, Download, FileSpreadsheet, Search } from "lucide-react";
import { type ReactNode, useMemo, useState } from "react";
import { downloadXlsx } from "@/lib/api";
import { Button } from "./ui";

export type Column<T> = {
  key: string;
  label: string;
  value?: (row: T) => string | number | boolean | null | undefined; // valor para ordenar/exportar
  render?: (row: T) => ReactNode;
  align?: "left" | "right";
  hideOnMobile?: boolean;
};

function toCsvCell(v: unknown): string {
  let s = v === null || v === undefined ? "" : String(v);
  if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`; // evita inyeccion de formulas al abrir en Excel
  return /[",\n;]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export default function DataTable<T extends Record<string, unknown>>({ rows, columns, filename = "datos", pageSize = 25,
  searchable = true, initialSort, dense = false, empty = "Sin registros" }: {
  rows: T[]; columns: Column<T>[]; filename?: string; pageSize?: number; searchable?: boolean;
  initialSort?: { key: string; dir: "asc" | "desc" }; dense?: boolean; empty?: string;
}) {
  const [q, setQ] = useState("");
  const [sort, setSort] = useState(initialSort ?? null);
  const [page, setPage] = useState(0);
  const [busy, setBusy] = useState(false);

  const getVal = (c: Column<T>, r: T) => (c.value ? c.value(r) : (r[c.key] as string | number | null | undefined));

  const filtered = useMemo(() => {
    const term = q.trim().toLowerCase();
    let out = term ? rows.filter((r) => columns.some((c) => String(getVal(c, r) ?? "").toLowerCase().includes(term))) : rows;
    if (sort) {
      const col = columns.find((c) => c.key === sort.key);
      if (col) {
        out = [...out].sort((a, b) => {
          const va = getVal(col, a), vb = getVal(col, b);
          if (va === vb) return 0;
          if (va === null || va === undefined) return 1;
          if (vb === null || vb === undefined) return -1;
          const r = typeof va === "number" && typeof vb === "number" ? va - vb : String(va).localeCompare(String(vb), "es");
          return sort.dir === "asc" ? r : -r;
        });
      }
    }
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, q, sort, columns]);

  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const view = filtered.slice(page * pageSize, page * pageSize + pageSize);

  const exportCsv = () => {
    const lines = [columns.map((c) => toCsvCell(c.label)).join(",")];
    filtered.forEach((r) => lines.push(columns.map((c) => toCsvCell(getVal(c, r))).join(",")));
    const blob = new Blob(["﻿" + lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${filename}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };
  const exportXlsx = async () => {
    setBusy(true);
    try {
      await downloadXlsx(filename, columns.map((c) => c.label), filtered.map((r) => columns.map((c) => {
        const v = getVal(c, r);
        return typeof v === "boolean" ? (v ? "si" : "no") : v ?? null;
      })));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {searchable ? (
          <div className="relative">
            <Search className="pointer-events-none absolute left-2 top-2 h-4 w-4 text-faint" />
            <input aria-label="Buscar en la tabla" placeholder="Buscar..." value={q} onChange={(e) => { setQ(e.target.value); setPage(0); }}
              className="w-56 !pl-8" />
          </div>
        ) : <span />}
        <div className="flex items-center gap-1.5 text-xs text-faint">
          <span className="num">{filtered.length.toLocaleString("es-GT")} filas</span>
          <Button small kind="ghost" onClick={exportCsv} title="Exportar CSV"><Download className="h-3.5 w-3.5" />CSV</Button>
          <Button small kind="ghost" onClick={exportXlsx} disabled={busy} title="Exportar Excel"><FileSpreadsheet className="h-3.5 w-3.5" />Excel</Button>
        </div>
      </div>
      <div className="overflow-x-auto rounded-lg border border-line">
        <table className="w-full border-collapse text-sm">
          <thead className="bg-panel-2 text-xs text-muted">
            <tr>
              {columns.map((c) => (
                <th key={c.key} scope="col"
                  className={`cursor-pointer select-none whitespace-nowrap px-3 py-2 font-medium hover:text-text ${c.align === "right" ? "text-right" : "text-left"} ${c.hideOnMobile ? "hidden md:table-cell" : ""}`}
                  onClick={() => setSort((s) => (s?.key === c.key ? { key: c.key, dir: s.dir === "asc" ? "desc" : "asc" } : { key: c.key, dir: "desc" }))}
                  aria-sort={sort?.key === c.key ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}>
                  <span className="inline-flex items-center gap-1">
                    {c.label}
                    {sort?.key === c.key && (sort.dir === "asc" ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" />)}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {view.length === 0 && (
              <tr><td colSpan={columns.length} className="px-3 py-6 text-center text-muted">{empty}</td></tr>
            )}
            {view.map((r, i) => (
              <tr key={i} className="border-t border-line hover:bg-panel-2/60">
                {columns.map((c) => (
                  <td key={c.key}
                    className={`${dense ? "px-3 py-1.5" : "px-3 py-2"} align-top ${c.align === "right" ? "num text-right" : ""} ${c.hideOnMobile ? "hidden md:table-cell" : ""}`}>
                    {c.render ? c.render(r) : String(getVal(c, r) ?? "—")}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {pages > 1 && (
        <div className="flex items-center justify-end gap-2 text-xs text-muted">
          <Button small onClick={() => setPage((p) => Math.max(0, p - 1))} disabled={page === 0}>Anterior</Button>
          <span className="num">{page + 1} / {pages}</span>
          <Button small onClick={() => setPage((p) => Math.min(pages - 1, p + 1))} disabled={page >= pages - 1}>Siguiente</Button>
        </div>
      )}
    </div>
  );
}
