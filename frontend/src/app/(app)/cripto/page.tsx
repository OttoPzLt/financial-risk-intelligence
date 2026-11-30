"use client";

import MarketClass from "@/components/MarketClass";
import { Note, PageHeader } from "@/components/ui";

const CLASSES = ["crypto"];

export default function Cripto() {
  return (
    <div className="flex flex-col gap-4">
      <PageHeader title="Criptomonedas" subtitle="Velas diarias y cotizacion en tiempo real de Binance (pares contra USDT, tratado como ~1 USD); capitalizacion de mercado de CoinGecko." />
      <MarketClass classes={CLASSES} />
      <Note>Data provided by CoinGecko. La vela del dia en curso no se guarda hasta su cierre (00:00 UTC) para no mezclar datos parciales con historicos.</Note>
    </div>
  );
}
