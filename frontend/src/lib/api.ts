"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export class ApiError extends Error {
  constructor(public status: number, message: string, public detail?: unknown) {
    super(message);
  }
}

function csrfToken(): string {
  const m = document.cookie.match(/(?:^|;\s*)fri_csrf=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "";
}

async function parse(res: Response) {
  const ct = res.headers.get("content-type") ?? "";
  const body = ct.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) {
    if (res.status === 401 && typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      // Fuera de un componente no hay router: recarga completa hacia el login (limpia el estado en memoria)
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
    }
    const msg = typeof body === "object" && body && "detail" in body ? String((body as { detail: unknown }).detail) : `Error ${res.status}`;
    throw new ApiError(res.status, msg, body);
  }
  return body;
}

export async function apiGet<T = unknown>(path: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(path, { credentials: "same-origin", signal, headers: { Accept: "application/json" } });
  return parse(res) as Promise<T>;
}

export async function apiSend<T = unknown>(path: string, method: "POST" | "PUT" | "PATCH" | "DELETE", body?: unknown): Promise<T> {
  if (!csrfToken()) await fetch("/api/auth/csrf", { credentials: "same-origin" });
  const res = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken() },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return parse(res) as Promise<T>;
}

export async function downloadXlsx(filename: string, columns: string[], rows: unknown[][]) {
  if (!csrfToken()) await fetch("/api/auth/csrf", { credentials: "same-origin" });
  const res = await fetch("/api/export/xlsx", {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken() },
    body: JSON.stringify({ filename, columns, rows }),
  });
  if (!res.ok) throw new ApiError(res.status, "No se pudo generar el archivo Excel");
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${filename}.xlsx`;
  a.click();
  URL.revokeObjectURL(url);
}

/** Hook minimo de lectura: estado de carga, error y recarga manual. */
export function useApi<T = unknown>(path: string | null) {
  // "key" identifica la solicitud vigente; loading se DERIVA comparando con la ultima respuesta recibida,
  // asi no se llama a setState de forma sincrona dentro del efecto. Se conservan los datos previos
  // mientras se recarga (evita parpadeos).
  const [tick, setTick] = useState(0);
  const key = path ? `${path}#${tick}` : null;
  const [state, setState] = useState<{ key: string | null; data: T | null; error: ApiError | null }>({ key: null, data: null, error: null });
  const ctrl = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!key || !path) return;
    ctrl.current?.abort();
    const c = new AbortController();
    ctrl.current = c;
    apiGet<T>(path, c.signal)
      .then((d) => setState({ key, data: d, error: null }))
      .catch((e) => {
        if (e?.name === "AbortError") return;
        setState((s) => ({ key, data: s.data, error: e instanceof ApiError ? e : new ApiError(0, String(e)) }));
      });
    return () => c.abort();
  }, [key, path]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data: state.data, error: state.key === key ? state.error : null, loading: key !== null && state.key !== key, reload };
}
