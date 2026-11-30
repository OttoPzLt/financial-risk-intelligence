"use client";

import { Gauge, Lock } from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import { apiGet, apiSend } from "@/lib/api";

export default function LoginPage() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiGet("/api/auth/csrf").catch(() => {});
  }, []);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiSend("/api/auth/login", "POST", { username, password });
      const next = new URLSearchParams(window.location.search).get("next");
      // Solo rutas internas: evita redirecciones abiertas a otros dominios
      window.location.href = next && next.startsWith("/") && !next.startsWith("//") ? next : "/";
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo iniciar sesion");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center px-4">
      <form onSubmit={submit} className="w-full max-w-sm rounded-2xl border border-line bg-panel p-6 shadow-2xl">
        <div className="mb-6 flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-accent/20 text-accent"><Gauge className="h-5 w-5" /></span>
          <div>
            <h1 className="text-base font-semibold">Financial Risk Intelligence</h1>
            <p className="text-xs text-muted">Acceso privado · registro publico deshabilitado</p>
          </div>
        </div>
        <label className="mb-3 flex flex-col gap-1 text-xs text-muted">
          Usuario
          <input autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} required maxLength={64} />
        </label>
        <label className="mb-4 flex flex-col gap-1 text-xs text-muted">
          Contrasenia
          <input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required maxLength={256} />
        </label>
        {error && <p className="mb-3 rounded-md border border-down/40 bg-down/10 p-2 text-xs text-down" role="alert">{error}</p>}
        <button disabled={busy} className="flex w-full items-center justify-center gap-2 rounded-md bg-accent py-2 text-sm font-medium text-white hover:bg-accent/90 disabled:opacity-60">
          <Lock className="h-4 w-4" /> {busy ? "Verificando..." : "Iniciar sesion"}
        </button>
        <p className="mt-4 text-[11px] leading-relaxed text-faint">
          Sesion en cookie HttpOnly con proteccion CSRF. Tras 5 intentos fallidos la cuenta se bloquea 15 minutos.
        </p>
      </form>
    </main>
  );
}
