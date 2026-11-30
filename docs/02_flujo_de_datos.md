# 02 · Flujo completo de información

```mermaid
sequenceDiagram
  autonumber
  participant Cron as GitHub Actions (cron)
  participant ETL as app.cli etl
  participant Src as API externa
  participant Q as quality.py
  participant DB as PostgreSQL
  participant PP as postprocess / signals / alerts
  participant API as FastAPI
  participant UI as Next.js
  Cron->>ETL: grupo "frecuente" / "diario" ...
  ETL->>DB: etl_runs (status=running); recuperar corridas colgadas
  ETL->>DB: última fecha cargada por activo
  ETL->>Src: solicitud incremental (desde última fecha - 3 días) con límite de tasa y reintentos
  Src-->>ETL: JSON / CSV / XML
  ETL->>Q: normalizar tipos, validar (nulos, OHLC, duplicados, futuro, saltos)
  Q-->>ETL: filas limpias + problemas de calidad
  ETL->>DB: INSERT ... ON CONFLICT DO UPDATE WHERE distinto (idempotente)
  ETL->>DB: métricas de la corrida, api_usage, data_quality_issues
  ETL->>PP: post-proceso estadístico → indicator_snapshots
  PP->>DB: señales, evaluación de señales vencidas, notificaciones
  UI->>API: GET /api/... (cookie de sesión)
  API->>DB: consultas parametrizadas
  API-->>UI: JSON con fuente, tipo de dato y fecha
```

## Naturaleza de cada dato

Cada precio que se muestra lleva tres atributos visibles en la interfaz:

| Atributo | Valores | Origen |
|---|---|---|
| Fuente | Binance, CoinGecko, Twelve Data, FRED, Banguat... | `data_sources.name` |
| Tipo | **Tiempo real** (Binance ticker), **Retrasado** (CoinGecko, Twelve Data), **Cierre diario** (FRED, Banguat), **Histórico** (velas cerradas) | `quotes_latest.data_type` / `prices_daily.data_type` |
| Fecha/hora | marca de tiempo reportada por la fuente (no la de descarga) | `as_of` |

La vela del día en curso de cripto **no se guarda** hasta su cierre (00:00 UTC) y la sesión bursátil abierta
tampoco: así el histórico nunca contiene datos parciales.

## Conversión de monedas

* Precios almacenados en su moneda nativa (`assets.currency`).
* Pares cripto contra **USDT** se tratan como USD (aproximación documentada; el desvío de USDT suele ser < 0,5 %).
* Conversión a GTQ con el tipo de cambio de referencia de Banguat **vigente en la fecha** (unión *as-of*: el
  último dato publicado ≤ fecha). Ver `services/data.py::fx_rate_on` y la vista `bi.fact_portfolio_transaction`.

## Procesamiento posterior a la carga

`job_postprocess` recalcula para cada activo los últimos 10 días (o toda la historia la primera vez):
rendimientos 1/7/30, SMA 20/50/200, RSI, MACD, ATR, ADX, volatilidad 30 d, z-score del rendimiento y un régimen
de volatilidad con umbral **causal** (percentil 80 expandido). Esa tabla alimenta alertas, señales y Power BI.
