"use client";

import { ExternalLink } from "lucide-react";
import { useState } from "react";
import { Badge, Card, ErrorBox, Field, Loading, Note, PageHeader } from "@/components/ui";
import { useApi } from "@/lib/api";
import { ago, dt } from "@/lib/format";

type News = { source: string; fetched_at: string | null; articles: { title: string; url: string; domain: string | null; language: string | null; published_at: string | null; topic: string }[] };
const TOPICS = [["", "Todos"], ["criptomonedas", "Criptomonedas"], ["acciones", "Acciones"], ["macro", "Macroeconomia"], ["guatemala", "Guatemala"]];

export default function Noticias() {
  const [topic, setTopic] = useState("");
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const n = useApi<News>(`/api/markets/news?limit=150${topic ? `&topic=${topic}` : ""}${query ? `&q=${encodeURIComponent(query)}` : ""}`);
  return (
    <div className="flex flex-col gap-4">
      <PageHeader title="Noticias financieras" subtitle="Titulares recopilados de GDELT cada 6 horas. Solo se guardan metadatos (titulo, medio, fecha y enlace); el contenido pertenece a cada editor." />
      <Card>
        <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); setQuery(q); }}>
          <Field label="Tema"><select value={topic} onChange={(e) => setTopic(e.target.value)}>{TOPICS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
          <Field label="Buscar en titulares"><input value={q} onChange={(e) => setQ(e.target.value)} maxLength={60} /></Field>
          <button className="hidden" type="submit" />
          {n.data && <span className="text-xs text-muted">Ultima actualizacion: {ago(n.data.fetched_at)} · {n.data.source}</span>}
        </form>
      </Card>
      {n.error && <ErrorBox error={n.error} />}
      {!n.data ? <Loading /> : n.data.articles.length === 0 ? <Card><p className="text-sm text-muted">Sin titulares para el filtro.</p></Card> : (
        <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {n.data.articles.map((a) => (
            <li key={a.url} className="flex flex-col justify-between rounded-xl border border-line bg-panel p-4">
              <a href={a.url} target="_blank" rel="noopener noreferrer nofollow" className="text-sm font-medium leading-snug hover:text-accent">{a.title} <ExternalLink className="inline h-3 w-3" /></a>
              <div className="mt-3 flex flex-wrap items-center gap-2 text-[11px] text-faint">
                <Badge kind="accent">{a.topic}</Badge><span>{a.domain}</span><span>{dt(a.published_at)}</span>{a.language && <span>· {a.language}</span>}
              </div>
            </li>
          ))}
        </ul>
      )}
      <Note>Los enlaces abren el sitio del medio original. Los titulares no se analizan como senal de inversion.</Note>
    </div>
  );
}
