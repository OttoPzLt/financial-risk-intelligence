# 18 · Infraestructura y control de costos

| Recurso | Servicio | Límite gratuito | Uso estimado | Control implementado |
|---|---|---|---|---|
| Base de datos | Supabase Free | 500 MB, pausa tras 7 días sin actividad | ~120 MB tras 5 años de 28 activos + banca | Monitor de tamaño (alerta 400 MB), retención, consolidación semanal de snapshots > 3 años |
| ETL | GitHub Actions | Público: ilimitado · Privado: 2 000 min | ≈ 935 min/mes | Agrupación de procesos por job, `timeout`, `concurrency`, omisión en mercado cerrado |
| API | Render Free | 750 h/mes, suspensión por inactividad | 1 servicio | Pool de conexiones pequeño (3) |
| Interfaz | Vercel Hobby | Uso personal | Páginas estáticas + proxy | Plotly bajo demanda |
| APIs de datos | Ver `04_fuentes_de_datos.md` | — | Twelve Data ~25-60 créditos/día | Cuota diaria persistida (`api_usage`), salto si ya está al día, 3 días de solapamiento |

**Mantener Supabase activo:** el ETL horario escribe a diario, por lo que el proyecto no entra en pausa por
inactividad.

## Caché

* Respuestas GET de la API con `Cache-Control: private, max-age=30` (solo el navegador del usuario).
* `quotes_latest` guarda una fila por activo (se sobrescribe, no crece).
* `indicator_snapshots` evita recalcular indicadores para alertas y BI.
* Compresión GZip para respuestas > 1 KB.

## Almacenamiento medido (27/11/2026, base local)

Ver **Monitoreo ETL → Consumo de APIs y almacenamiento** (consulta `pg_total_relation_size` por tabla).
