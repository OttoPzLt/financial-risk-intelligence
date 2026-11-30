# 19 · Pruebas

```powershell
cd backend
uv run pytest                      # todo (requiere TEST_DATABASE_URL y red)
$env:FRI_SKIP_NETWORK="1"; uv run pytest   # sin pruebas contra APIs reales
uv run pytest --cov=app            # cobertura
uv run ruff check app tests        # lint + reglas de seguridad
cd ../frontend; npx tsc --noEmit; npm run lint; npm run build
uv run --directory ../backend python scripts/smoke_api.py   # prueba de humo contra la API en ejecución
```

## Catálogo (114 pruebas, todas en verde el 27/11/2026)

| Archivo | Cubre |
|---|---|
| `test_indicators.py` | Valores conocidos de SMA/EMA/RSI/MACD/Bollinger/ATR, rangos de ADX y VWAP, volatilidad ≈ simulada, **causalidad** de todos los indicadores, rendimientos, cruces, soportes |
| `test_risk.py` | VaR/CVaR sobre distribución conocida, VaR paramétrico vs normal, drawdown con fechas, beta = 2 en serie apalancada, Sharpe/Sortino, HHI, liquidez, Monte Carlo reproducible y ordenado, estrés |
| `test_ml.py` | Variables sin look-ahead, objetivo futuro correcto, partición temporal con embargo, detección de un choque inyectado, clasificador con referencias, regresión, clustering separable, correlaciones, tendencia, regímenes y ADF/ARIMA |
| `test_backtest_signals.py` | Buy & hold exacto, costos reducen capital, ejecución en la barra siguiente, decisiones no cambian con datos futuros, stop-loss, optimización solo dentro de muestra, señales alcista/bajista explicadas, consistencia puntaje-clase, riesgo ante explosión de volatilidad |
| `test_etl_units.py` | Reintentos con backoff, errores no reintentables, timeouts, cuota diaria, limitador; parseo de Binance (excluye vela abierta), FRED con faltantes, Banguat XML y rechazo de DTD, errores de Twelve Data, filtrado de URL en GDELT; validaciones de calidad; calendario NYSE 2026-2027 |
| `test_db_etl.py` | Upsert idempotente y detección de correcciones, lotes > 65 535 parámetros, inicio incremental, métricas de corrida, fallo registrado + notificación, fallo parcial, recuperación de corridas colgadas, omisión con mercado cerrado, post-proceso y señales, retención |
| `test_api.py` | Autenticación, bloqueo, enumeración, registro deshabilitado, CSRF, token manipulado, revocación, roles, cabeceras, inyección SQL, validación, XSS, fórmulas Excel, *path traversal*, rate limit, token ETL, endpoints de mercados/análisis/modelos/backtest/portafolio/riesgo/paper/alertas/ETL/configuración |
| `test_banking_sql.py` | Generador reproducible ≥ 20 000 transacciones, costo promedio y P&L realizado, pipeline bancario completo, transiciones auditadas, API bancaria, vistas BI consultables, **15 consultas SQL educativas**, diccionario de datos, rendimiento de indicadores y latencia de la API |
| `test_network.py` | Contratos reales de Binance, FRED, Banguat y CoinGecko |

## Pruebas manuales/visuales realizadas

* Navegación completa de las 19 páginas en el navegador integrado: sin errores de consola ni respuestas 500.
* Flujo de usuario: login → resumen → análisis técnico → portafolio → riesgos → alertas.
* Diseño responsivo: ver `PROJECT_STATUS.md` (vista móvil 375 px verificada).

## Verificaciones de infraestructura (29/11/2026)

* Docker Compose: imágenes construidas y stack completo probado en un proyecto aislado (detalle en
  `PROJECT_STATUS.md`).
* GitHub Actions: `ci.yml` en verde (backend y frontend) y `etl.yml` ejecutado con éxito contra Supabase.
* Producción (Supabase + Render + Vercel): prueba de humo con sesión real a través de Vercel.
