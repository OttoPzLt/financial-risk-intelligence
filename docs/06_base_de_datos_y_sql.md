# 06 · Base de datos, modelo dimensional y SQL

## Modelo relacional (esquema `public`)

```mermaid
erDiagram
  data_sources ||--o{ assets : provee
  assets ||--o{ prices_daily : "velas (PK asset_id+date)"
  assets ||--o| quotes_latest : "ultima cotizacion"
  assets ||--o{ indicator_snapshots : postproceso
  assets ||--o{ signals : senales
  assets ||--o{ portfolio_transactions : operaciones
  assets ||--o{ paper_orders : simuladas
  paper_accounts ||--o{ paper_orders : contiene
  assets ||--o{ backtest_runs : backtests
  backtest_runs ||--o{ backtest_trades : operaciones
  macro_series ||--o{ macro_observations : observaciones
  etl_jobs ||--o{ etl_runs : ejecuciones
  etl_runs ||--o{ data_quality_issues : problemas
  data_sources ||--o{ api_usage : consumo
  alert_rules ||--o{ notifications : genera
  bank_customers ||--o{ bank_transactions : realiza
  bank_transactions ||--o| bank_alerts : alerta
  bank_alerts ||--o{ bank_alert_events : trazabilidad
  users ||--o{ audit_log : acciones
```

**Restricciones destacadas:** `CHECK` de clase de activo, tipo de dato, precios positivos, `high >= low`,
cantidades y comisiones no negativas, estados válidos de alertas; claves únicas (`assets.symbol`,
`news_articles.url_hash`, `notifications.dedup_key`, `signals(asset_id, as_of_date)`); claves foráneas con
`CASCADE`/`RESTRICT` según el caso (no se puede borrar un activo con operaciones de portafolio).

**Índices:** las PK compuestas `(asset_id, date)` sirven las consultas por activo y rango; índices adicionales en
`prices_daily(date)`, `etl_runs(job_code, started_at)`, `bank_transactions(customer_id, ts)`, `notifications(created_at)`.

## Modelo dimensional (esquema `bi`, solo lectura)

| Dimensiones | Hechos |
|---|---|
| `dim_asset`, `dim_date`, `dim_macro_series`, `dim_bank_customer` | `fact_price_daily` (con rendimiento por `LAG`), `fact_indicators`, `fact_monthly_returns`, `fact_quote_latest`, `fact_macro`, `fact_fx_usd_gtq`, `fact_signal`, `fact_backtest`, `fact_portfolio_transaction` (con tipo de cambio *as-of*), `fact_portfolio_holding`, `fact_etl_run`, `fact_data_quality`, `fact_bank_transaction`, `fact_bank_alert` |

Las vistas se crean en la migración `0002`; el rol `fri_bi` solo tiene `USAGE` sobre `bi` y `SELECT` sobre sus
vistas, con `default_transaction_read_only = on` y `statement_timeout = 60s`. **No puede ver las tablas base.**

## Diccionario de datos

Se genera del catálogo (siempre coincide con el esquema real): `sql/03_diccionario_datos.sql`.

## Consultas educativas

`sql/02_consultas_educativas.sql` contiene 15 consultas comentadas (todas se ejecutan en las pruebas):

| # | Técnica |
|---|---|
| 1 | `JOIN` + `DISTINCT ON` |
| 2 | Anti-join con `LEFT JOIN ... IS NULL` |
| 3 | `GROUP BY` + `HAVING` |
| 4 | Ventana `LAG` (rendimiento simple y logarítmico) |
| 5 | Ventanas móviles `ROWS BETWEEN` (SMA, volatilidad) |
| 6 | CTE encadenadas + `MAX() OVER` (drawdown) |
| 7 | Subconsulta correlacionada + `LATERAL` |
| 8 | `CASE` para clasificar movimientos |
| 9 | `PERCENTILE_CONT ... WITHIN GROUP` (VaR en SQL) |
| 10 | `ROW_NUMBER`, `RANK`, `NTILE` |
| 11 | Unión *as-of* con `LATERAL` (tipo de cambio vigente) |
| 12 | `COUNT(*) FILTER (WHERE ...)` y percentil de duración |
| 13 | Ventana por rango de tiempo `RANGE BETWEEN INTERVAL '24 hours'` (estructuración AML) |
| 14 | Matriz de confusión con `SUM(CASE ...)` |
| 15 | `EXPLAIN (ANALYZE, BUFFERS)` |

### Cómo leer `EXPLAIN ANALYZE`

```
Index Scan using pk_prices_daily on prices_daily  (cost=0.29..8.31 rows=90) (actual time=0.02..0.09 rows=90 loops=1)
  Index Cond: ((asset_id = $0) AND (date >= (CURRENT_DATE - 90)))
```

* `Index Scan using pk_prices_daily`: usa la PK compuesta; no recorre toda la tabla (`Seq Scan`).
* `cost` es la estimación del planificador; `actual time` es el tiempo real en ms.
* Si `rows` estimadas y reales difieren mucho, ejecute `ANALYZE prices_daily;` para actualizar estadísticas.

## Políticas de retención

Configurables en **Configuración → retention** (`app_settings`): ejecuciones ETL exitosas 120 días (fallidas el
doble), noticias 60, notificaciones leídas 90, auditoría 365. `indicator_snapshots` > 3 años se consolida a un
registro semanal. **Los precios diarios nunca se borran** (son la fuente de verdad). El tamaño de la base se
monitorea en **Monitoreo ETL → Consumo** con alerta a 400 MB (Supabase gratuito: 500 MB).
