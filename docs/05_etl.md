# 05 · Procesos ETL

## Catálogo de procesos

| Código | Qué hace | Cron (UTC) | Calendario bursátil |
|---|---|---|---|
| `crypto` | Velas diarias Binance (carga inicial de 5 años en páginas de 1 000) + cotizaciones en tiempo real + capitalización CoinGecko | `15 * * * *` | No (24/7) |
| `equities` | Acciones/ETF/oro de Twelve Data; respaldo Alpha Vantage y (opcional) Yahoo | `30 22 * * *` | **Sí**: omite fines de semana y feriados NYSE; no gasta créditos si ya está al día |
| `fred_markets` | Índices, petróleo, EUR/USD, USD/MXN | dentro de `diario` | Sí (FRED publica en días hábiles) |
| `fx_gtq` | USD/GTQ de Banguat en bloques de 180 días; respaldo ExchangeRate-API | dentro de `diario` | No |
| `macro` | 10 series FRED; re-descarga 120 días para captar revisiones | dentro de `diario` | No |
| `news` | Titulares GDELT por tema (cripto, acciones, macro, Guatemala) | `5 */6 * * *` | No |
| `postprocess` | Indicadores y regímenes → `indicator_snapshots` | dentro de `diario` | — |
| `signals` | Señales para todos los activos y evaluación de señales vencidas | dentro de `diario` | — |
| `alerts` | Evaluación de reglas de alerta | en `frecuente` y `diario` | — |
| `retention` | Limpieza y consolidación | `0 4 * * 0` | — |

## Garantías del pipeline

| Requisito | Implementación |
|---|---|
| Extracción automática | `.github/workflows/etl.yml` con 4 horarios y ejecución manual (`workflow_dispatch`) |
| Carga inicial e incremental | Sin historia → carga completa; con historia → desde la última fecha **menos 3 días** (captura correcciones) |
| Normalización | `coerce_ohlcv`: fechas → `date`, números → `float`, columnas uniformes |
| Conversión de monedas | Ver `02_flujo_de_datos.md` |
| Validación de tipos y nulos | `quality.validate_ohlcv` / `validate_series` |
| Duplicados | En la respuesta (se conserva el último) y en la base: PK `(asset_id, date)` + `ON CONFLICT` |
| Integridad | `CHECK` en BD (`close > 0`, `high >= low`, `volume >= 0`) + validación previa |
| Errores y reintentos | Backoff exponencial `1,5 · 2^n + jitter`, máx. 30 s, respeta `Retry-After`; errores 4xx no reintentables fallan de inmediato |
| Límites de API | Ventana deslizante por minuto + cuota diaria persistida en `api_usage` (se detiene antes de exceder) |
| Registro | `etl_runs`: extraídas, cargadas, duplicadas, rechazadas, llamadas, duración, error, detalles JSON |
| Recuperación | Corridas en `running` > 90 min se marcan `failed`; el solapamiento incremental re-descarga lo perdido |
| Aislamiento | Un activo con error no detiene a los demás → estado `partial` |
| Notificación | Fallo o parcial → notificación `etl_failure` (app y, si se configura, push/correo) |

## Ejecución manual

```powershell
uv run python -m app.cli etl --group diario --trigger manual
uv run python -m app.cli etl --job equities --force     # ignora el calendario bursátil
```

Desde la interfaz: **Monitoreo ETL → Ejecutar** (requiere rol admin o analyst; queda en la auditoría).
Desde GitHub: *Actions → ETL programado → Run workflow*.

## Estados

`running` → `success` | `partial` (algunos elementos fallaron) | `failed` | `skipped` (mercado cerrado o proceso
deshabilitado).
