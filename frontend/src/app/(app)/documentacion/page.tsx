"use client";

import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Card, ErrorBox, Loading, PageHeader } from "@/components/ui";
import { useApi } from "@/lib/api";

export default function Documentacion() {
  const idx = useApi<{ slug: string; title: string }[]>("/api/meta/docs");
  const [picked, setSlug] = useState<string | null>(null);
  const slug = picked ?? idx.data?.[0]?.slug ?? null;
  const doc = useApi<{ markdown: string }>(slug ? `/api/meta/docs/${slug}` : null);
  return (
    <div className="flex flex-col gap-4">
      <PageHeader title="Documentacion tecnica" subtitle="Arquitectura, flujo de datos, ETL, SQL, mineria de datos, ML, estadistica, indicadores, backtesting, riesgo, seguridad, despliegue, Power BI, glosario y guias de estudio y entrevista." />
      <div className="grid gap-4 lg:grid-cols-[280px_1fr]">
        <Card title="Indice" pad={false}>
          {!idx.data ? <Loading /> : (
            <ul className="max-h-[75vh] overflow-y-auto py-1">
              {idx.data.map((d) => (
                <li key={d.slug}><button onClick={() => setSlug(d.slug)} className={`w-full px-4 py-1.5 text-left text-sm ${slug === d.slug ? "bg-accent/15 text-text" : "text-muted hover:bg-panel-2 hover:text-text"}`}>{d.title}</button></li>
              ))}
            </ul>
          )}
        </Card>
        <Card>
          {doc.error && <ErrorBox error={doc.error} />}
          {doc.loading && <Loading />}
          {doc.data && (
            <article className="prose-doc max-w-none">
              {/* react-markdown no interpreta HTML crudo por defecto: el contenido no puede inyectar scripts */}
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{doc.data.markdown}</ReactMarkdown>
            </article>
          )}
        </Card>
      </div>
    </div>
  );
}
