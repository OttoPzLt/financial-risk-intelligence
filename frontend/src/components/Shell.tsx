"use client";

import {
  Activity, AlertOctagon, Banknote, BarChart3, Bell, BookOpen, Bot, Briefcase, CandlestickChart, Coins, Database,
  FlaskConical, Gauge, Landmark, LayoutDashboard, LineChart, LogOut, Menu, Newspaper, Radar, Settings, ShieldAlert,
  ShieldCheck, Signal, Wallet, X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, type ReactNode, useContext, useEffect, useState } from "react";
import { apiGet, apiSend } from "@/lib/api";

type Me = { username: string; role: string };
const MeCtx = createContext<Me | null>(null);
export const useMe = () => useContext(MeCtx);

const NAV: { group: string; items: { href: string; label: string; icon: typeof Activity }[] }[] = [
  { group: "General", items: [
    { href: "/", label: "Resumen ejecutivo", icon: LayoutDashboard },
    { href: "/mercados", label: "Explorador de mercados", icon: Radar },
    { href: "/cripto", label: "Criptomonedas", icon: Coins },
    { href: "/acciones", label: "Acciones e indices", icon: Landmark },
    { href: "/noticias", label: "Noticias", icon: Newspaper },
  ] },
  { group: "Analisis", items: [
    { href: "/analisis-tecnico", label: "Analisis tecnico", icon: CandlestickChart },
    { href: "/mineria", label: "Mineria de datos", icon: FlaskConical },
    { href: "/modelos", label: "Modelos predictivos", icon: Bot },
    { href: "/senales", label: "Senales", icon: Signal },
    { href: "/backtesting", label: "Backtesting", icon: LineChart },
  ] },
  { group: "Inversion", items: [
    { href: "/paper-trading", label: "Paper trading", icon: Wallet },
    { href: "/portafolio", label: "Portafolio", icon: Briefcase },
    { href: "/riesgos", label: "Gestion de riesgos", icon: ShieldAlert },
  ] },
  { group: "LegalTech", items: [
    { href: "/bancario", label: "Riesgo bancario", icon: Banknote },
  ] },
  { group: "Operacion", items: [
    { href: "/alertas", label: "Centro de alertas", icon: AlertOctagon },
    { href: "/etl", label: "Monitoreo ETL", icon: Activity },
    { href: "/calidad", label: "Calidad de datos", icon: Database },
    { href: "/configuracion", label: "Configuracion", icon: Settings },
    { href: "/documentacion", label: "Documentacion", icon: BookOpen },
  ] },
];

function NavLinks({ onNavigate }: { onNavigate?: () => void }) {
  const path = usePathname();
  return (
    <nav className="flex flex-col gap-4 px-3 py-4" aria-label="Navegacion principal">
      {NAV.map((g) => (
        <div key={g.group}>
          <div className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-faint">{g.group}</div>
          {g.items.map((it) => {
            const active = it.href === "/" ? path === "/" : path.startsWith(it.href);
            const Icon = it.icon;
            return (
              <Link key={it.href} href={it.href} onClick={onNavigate} aria-current={active ? "page" : undefined}
                className={`flex items-center gap-2.5 rounded-md px-2 py-1.5 text-sm transition ${active ? "bg-accent/15 text-text" : "text-muted hover:bg-panel-2 hover:text-text"}`}>
                <Icon className={`h-4 w-4 ${active ? "text-accent" : ""}`} />
                {it.label}
              </Link>
            );
          })}
        </div>
      ))}
    </nav>
  );
}

export default function Shell({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [open, setOpen] = useState(false);
  const [unread, setUnread] = useState(0);
  const [market, setMarket] = useState<{ equities: { is_open: boolean } } | null>(null);

  useEffect(() => {
    apiGet<Me>("/api/auth/me").then(setMe).catch(() => {});
    const poll = () => {
      apiGet<{ unread: number }>("/api/alerts/notifications?unread_only=true&limit=1").then((d) => setUnread(d.unread)).catch(() => {});
      apiGet<{ equities: { is_open: boolean } }>("/api/markets/status").then(setMarket).catch(() => {});
    };
    poll();
    const id = setInterval(poll, 60_000);
    return () => clearInterval(id);
  }, []);

  const router = useRouter();
  const logout = async () => {
    await apiSend("/api/auth/logout", "POST").catch(() => {});
    router.replace("/login");
  };

  if (!me) {
    return <div className="flex min-h-screen items-center justify-center text-sm text-muted">Verificando sesion...</div>;
  }

  return (
    <MeCtx.Provider value={me}>
      <div className="flex min-h-screen">
        <aside className="sticky top-0 hidden h-screen w-60 shrink-0 overflow-y-auto border-r border-line bg-panel lg:block">
          <Brand />
          <NavLinks />
        </aside>
        {open && (
          <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true">
            <div className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} />
            <aside className="absolute left-0 top-0 h-full w-72 overflow-y-auto border-r border-line bg-panel">
              <div className="flex items-center justify-between pr-3"><Brand /><button aria-label="Cerrar menu" onClick={() => setOpen(false)}><X className="h-5 w-5 text-muted" /></button></div>
              <NavLinks onNavigate={() => setOpen(false)} />
            </aside>
          </div>
        )}
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-30 flex h-12 items-center gap-3 border-b border-line bg-bg/85 px-3 backdrop-blur sm:px-5">
            <button className="lg:hidden" aria-label="Abrir menu" onClick={() => setOpen(true)}><Menu className="h-5 w-5 text-muted" /></button>
            <div className="flex items-center gap-3 text-xs text-muted">
              <span className="inline-flex items-center gap-1.5">
                <span className={`h-2 w-2 rounded-full ${market?.equities.is_open ? "bg-up" : "bg-faint"}`} />
                NYSE {market ? (market.equities.is_open ? "abierto" : "cerrado") : "…"}
              </span>
              <span className="hidden items-center gap-1.5 sm:inline-flex"><span className="h-2 w-2 rounded-full bg-up" />Cripto 24/7</span>
            </div>
            <div className="ml-auto flex items-center gap-1">
              <Link href="/alertas" className="relative rounded-md p-1.5 text-muted hover:bg-panel-2 hover:text-text" aria-label={`Notificaciones (${unread} sin leer)`}>
                <Bell className="h-4 w-4" />
                {unread > 0 && <span className="num absolute -right-0.5 -top-0.5 rounded-full bg-down px-1 text-[10px] text-white">{unread > 99 ? "99+" : unread}</span>}
              </Link>
              <span className="hidden items-center gap-1 px-2 text-xs text-muted sm:inline-flex"><ShieldCheck className="h-3.5 w-3.5 text-up" />{me.username}</span>
              <button onClick={logout} className="rounded-md p-1.5 text-muted hover:bg-panel-2 hover:text-text" aria-label="Cerrar sesion" title="Cerrar sesion">
                <LogOut className="h-4 w-4" />
              </button>
            </div>
          </header>
          <main className="mx-auto w-full max-w-[1500px] flex-1 px-3 py-5 sm:px-5">{children}</main>
          <footer className="border-t border-line px-5 py-3 text-[11px] leading-relaxed text-faint">
            Herramienta de analisis con fines educativos y de apoyo a decisiones. No constituye asesoria de inversion ni
            ejecuta operaciones con dinero real. Precios: Binance, CoinGecko (Data provided by CoinGecko), Twelve Data, FRED,
            Banco de Guatemala. El modulo bancario usa exclusivamente datos sinteticos.
          </footer>
        </div>
      </div>
    </MeCtx.Provider>
  );
}

function Brand() {
  return (
    <Link href="/" className="flex items-center gap-2 px-5 py-4">
      <span className="flex h-7 w-7 items-center justify-center rounded-md bg-accent/20 text-accent"><Gauge className="h-4 w-4" /></span>
      <span className="leading-tight">
        <span className="block text-sm font-semibold">Financial Risk</span>
        <span className="block text-[11px] text-muted">Intelligence</span>
      </span>
      <BarChart3 className="sr-only" />
    </Link>
  );
}
