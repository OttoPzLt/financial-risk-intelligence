# 03 · Backend, frontend y librerías

## Librerías de Python y para qué se usa cada una

| Librería | Uso en el proyecto | Ejemplo en el código |
|---|---|---|
| **FastAPI** | Framework web asíncrono con validación automática (Pydantic) y documentación OpenAPI | `app/main.py`, `app/api/routers/*` |
| **uvicorn** | Servidor ASGI que ejecuta FastAPI | `uvicorn app.main:app` |
| **Pydantic / pydantic-settings** | Validación de entradas (cuerpos JSON) y de la configuración por variables de entorno | `AssetIn`, `Settings` |
| **SQLAlchemy 2** | ORM y constructor de SQL con parámetros enlazados (previene inyección SQL) | `app/models/*`, `insert(...).on_conflict_do_update` |
| **Alembic** | Migraciones versionadas del esquema | `alembic/versions/0001_*`, `0002_*` |
| **psycopg 3** | Controlador PostgreSQL | URL `postgresql+psycopg://` |
| **httpx** | Cliente HTTP con *timeouts*; base del cliente con reintentos | `app/etl/http.py` |
| **pandas** | Series de tiempo, ventanas móviles, uniones, remuestreo | indicadores, ETL, riesgo |
| **NumPy** | Cálculo vectorial, simulación Monte Carlo, generador aleatorio con semilla | `risk.monte_carlo`, `synthetic.py` |
| **SciPy** | Distribución normal (VaR paramétrico), asimetría y curtosis | `risk.var_parametric` |
| **scikit-learn** | Isolation Forest, LOF, K-Means, Random Forest, Ridge, métricas, escalado | `app/analytics/ml.py`, `app/banking/monitoring.py` |
| **statsmodels** | ADF, Ljung-Box, ACF, ARIMA, modelo de Markov con cambio de régimen | `ml.time_series_analysis`, `ml.market_regimes` |
| **PyJWT** | Firma y verificación del token de sesión (HS256) | `core/security.py` |
| **defusedxml** | Parser XML endurecido (XXE, *billion laughs*) para el servicio SOAP de Banguat | `etl/sources/banguat.py` |
| **openpyxl** | Generación de archivos Excel con protección contra *formula injection* | `api/routers/exports.py` |
| **pytest / respx / pytest-cov** | Pruebas y cobertura | `tests/` |
| **ruff** | Linter (incluye reglas de seguridad *bandit* `S`) | `uv run ruff check app tests` |

`hashlib.scrypt` (biblioteca estándar) se usa para contraseñas: función de derivación con alto costo de memoria,
lo que encarece ataques de fuerza bruta con GPU.

## Funciones importantes (mapa rápido)

| Función | Archivo | Qué hace |
|---|---|---|
| `SourceClient.request` | `etl/http.py` | Límite por minuto, cuota diaria, reintentos con backoff exponencial + *jitter*, respeta `Retry-After` |
| `validate_ohlcv` | `etl/quality.py` | Rechaza lo imposible (precio ≤ 0, high < low, futuro), advierte lo improbable (saltos) |
| `upsert_prices` / `exec_chunks` | `etl/pipeline.py` | Carga idempotente por lotes contando filas realmente cambiadas con `RETURNING` |
| `run_job` | `etl/pipeline.py` | Orquesta un proceso con registro, recuperación, métricas y notificación de fallos |
| `compute_all` | `analytics/indicators.py` | Todos los indicadores con parámetros configurables (causales) |
| `train_direction_classifier` | `analytics/ml.py` | Random Forest con partición temporal, embargo, selección en validación y referencias |
| `simulate` / `run_backtest` | `analytics/backtest.py` | Motor de backtesting sin look-ahead con comisiones, slippage y stops |
| `generate_signal` | `analytics/signals.py` | Puntaje explicable con razones, contradicciones e invalidación |
| `monte_carlo`, `stress_test` | `analytics/risk.py` | Simulación de trayectorias y escenarios de crisis |
| `build_features`, `apply_rules` | `banking/monitoring.py` | Variables de comportamiento causales y reglas AML/fraude |

### Ejemplo comentado: RSI de Wilder

```python
def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    delta = close.diff()                                  # variacion diaria
    gain = _wilder(delta.clip(lower=0), n)                # media exponencial (alpha=1/n) de subidas
    loss = _wilder(-delta.clip(upper=0), n)               # ... de bajadas (en positivo)
    rs = gain / loss.replace(0, np.nan)                   # fuerza relativa
    out = 100 - 100 / (1 + rs)
    return out.where(loss != 0, 100.0).where(gain.notna())  # sin perdidas => RSI = 100
```

## Frontend

* **Next.js 16 App Router** con páginas cliente (`"use client"`) bajo el grupo de rutas `(app)` protegido por
  `components/Shell.tsx`, que valida la sesión con `/api/auth/me` antes de montar cualquier página.
* `lib/api.ts`: `useApi` (lectura con estado derivado y cancelación con `AbortController`), `apiSend`
  (incluye el token CSRF), `downloadXlsx`.
* `components/DataTable.tsx`: tabla ordenable, con búsqueda, paginación y exportación CSV (con neutralización
  de fórmulas) y Excel (generado por el backend).
* `components/Plot.tsx`: envoltorio de Plotly cargado bajo demanda con tema oscuro común.
* Responsivo: barra lateral fija en escritorio, menú deslizable en móvil, tablas con desplazamiento horizontal y
  columnas secundarias ocultas en pantallas pequeñas.
* `next.config.ts`: reescritura `/api/*` → backend, cabeceras de seguridad (CSP, `X-Frame-Options`, etc.).
