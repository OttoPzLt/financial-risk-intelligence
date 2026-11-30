# Informe final · Financial Risk Intelligence v1.0 (27/11/2026)

## 1. Funcionalidades implementadas

| Requisito | Implementación |
|---|---|
| 1. Stack | Python 3.14 local / 3.12 en CI, FastAPI, pandas, NumPy, SciPy, scikit-learn, statsmodels, SQLAlchemy 2 + Alembic, PostgreSQL (Supabase-compatible), Next.js 16 + React 19 + TypeScript, Plotly, GitHub Actions, pytest, Docker, vistas para Power BI |
| 2. Fuentes | Binance, CoinGecko, Twelve Data, Alpha Vantage, FRED, Banco de Guatemala, ExchangeRate-API, GDELT; licencias y límites documentados; alta de activos validada contra la fuente; tiempo real / retrasado / cierre / histórico con fuente y hora visibles |
| 3. ETL | 10 procesos; incremental con solapamiento; normalización; conversión USDT≈USD y GTQ *as-of*; validación de tipos, nulos, duplicados, integridad; reintentos con backoff; cuotas; registro; recuperación; post-proceso estadístico; calendario NYSE; ejecución manual (CLI, interfaz, GitHub) y panel de monitoreo con próxima ejecución |
| 4. Análisis técnico | SMA, EMA, RSI, MACD, Bollinger, ATR, VWAP, ADX, momentum, volumen/OBV, soportes/resistencias, cruces, rendimientos d/s/m/a, volatilidad histórica; parámetros configurables; velas con indicadores superpuestos; comparación entre activos; explicación y limitaciones |
| 5. Minería y ML | Isolation Forest, LOF, Z-Score, IQR, K-Means (silueta), Pearson/Spearman, regresión lineal (Ridge y CAPM), Random Forest, ADF/Ljung-Box/ACF/ARIMA, clasificación de tendencia, regímenes de Markov; partición temporal 60/20/20 con embargo; referencias simples; métricas, parámetros, variables, fecha y limitaciones; sin probabilidades no fundamentadas |
| 6. Señales | 5 clases; factores, condiciones, contradicciones, riesgo, horizonte, fecha, invalidación; historial y evaluación automática |
| 7. Backtesting | 5 estrategias + buy & hold; capital, comisión %/fija, slippage, stops, tamaño por % o ATR; Sharpe, Sortino, MDD, win rate, profit factor, CAGR; dentro/fuera de muestra con optimización solo dentro; historial de operaciones; paper trading |
| 8. Portafolio | Registro manual; costo promedio; P&L realizado/no realizado; comisiones; distribución por activo/clase/sector; HHI; historial TWR vs índice; USD y GTQ; escenarios; rebalanceo hipotético |
| 9. Riesgo | VaR histórico/paramétrico, CVaR, MDD, beta, volatilidad, correlación, concentración, contribución al riesgo, liquidez (ADV, Amihud, días para liquidar), Monte Carlo (bootstrap/normal), estrés histórico e hipotético, guía de limitaciones |
| 10. Banca LegalTech | 28 177 transacciones sintéticas reproducibles, 700 clientes, perfiles, segmentación K-Means, reglas configurables, risk scoring, Isolation Forest, Random Forest supervisado, matriz de confusión, precisión/recall/F1, FP/FN por escenario, centro de alertas con estados, trazabilidad y auditoría, distinción anomalía/revisión/fraude confirmado, indicadores AML/KYC |
| 11. Dashboard | 19 módulos + login, tema oscuro, responsivo (verificado a 375 px), gráficos interactivos, filtros, búsqueda, tablas ordenables, exportación CSV y Excel |
| 12. Alertas | 8 tipos; en la app + push (ntfy) + correo (SMTP) opcionales; deduplicación, enfriamiento, periodos de silencio, retención |
| 13. BD y Power BI | 30 tablas con PK/FK/CHECK/índices, 2 migraciones, 18 vistas `bi` (estrella), rol de solo lectura, diccionario de datos, 15 consultas educativas, DAX/KPIs/KRIs/páginas |
| 14. Infraestructura | Supabase + Render + Vercel + GitHub Actions (todo gratuito), caché, retención, consolidación, monitoreo de almacenamiento y consumo de APIs y minutos |
| 15. Seguridad | Login con sesiones persistentes y revocables, roles, registro deshabilitado, CSRF, rate limit, bloqueo, cabeceras, consultas parametrizadas, validación, RLS, mínimo privilegio, secretos en entorno, auditoría, separación de ambientes |
| 16. Documentación | 22 guías en español con diagramas, ejemplos comentados, glosario, guía de estudio y guía de entrevista |
| 17. Pruebas | 114 pruebas automatizadas + prueba de humo de 72 verificaciones + navegación manual |

## 2. Pruebas realizadas (y resultado real)

| Prueba | Resultado |
|---|---|
| `uv run pytest` (unitarias, PostgreSQL, API, seguridad, banca, SQL, rendimiento, red real) | **114 passed** |
| `uv run ruff check app tests scripts` | Sin errores |
| `scripts/smoke_api.py` contra la API en ejecución | 72/72 OK |
| `npx tsc --noEmit`, `npx eslint src`, `npm run build` | Sin errores; 21 rutas generadas |
| Navegador: 19 páginas sin errores de consola/HTTP 500; flujos login, análisis técnico, backtesting, menú móvil | OK |
| Vista móvil 375 px (resumen, análisis técnico, bancario, ETL, riesgos): sin desbordamiento horizontal | OK |

**Producción (29/11/2026):** https://financial-risk-intelligence.vercel.app (Vercel) → API Render
(imagen Docker del backend construida y en ejecución) → Supabase. Verificado: login con cookie Secure/HttpOnly,
9 endpoints < 2 s, 401 sin sesión, 22 documentos, CI en verde (backend y frontend) y ETL ejecutado con éxito
desde GitHub Actions contra Supabase.

**No ejecutado:** `docker compose` local y la imagen Docker del frontend (Docker Desktop apagado).

## 3. Limitaciones reales

* **Acciones, ETF y oro** necesitan una clave gratuita de Twelve Data; hoy solo cargan algunos símbolos con la
  clave `demo`. El resto del sistema (cripto, índices, FX, macro, noticias, banca) funciona con datos reales.
* Índices de FRED solo traen cierre: sin velas, ATR, ADX ni VWAP para índices.
* Datos diarios (sin intradía). La cotización «tiempo real» es la de Binance al momento del ETL horario.
* El Random Forest no supera a las referencias en BTC: las señales y modelos son apoyo, no predicción fiable.
* Métricas del modelo bancario optimistas por la separabilidad de los datos sintéticos.
* Rate limit en memoria (una instancia); sin 2FA; CSP con `'unsafe-inline'`.
* Render gratuito suspende la API tras 15 min sin uso (arranque en frío ~30-60 s).
* Diagramas Mermaid se ven como código dentro de la app (se renderizan en GitHub).

## 4. Pasos pendientes (requieren su intervención)

Ver [`TASKS.md`](TASKS.md): clave de Twelve Data, cambiar la contraseña de `admin`, crear repositorio y
servicios gratuitos, cargar secretos, y (opcional) ntfy/SMTP y el informe de Power BI.
