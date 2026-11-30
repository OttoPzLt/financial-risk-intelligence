# 01 · Arquitectura general

## Visión

La plataforma separa cuatro responsabilidades que escalan y fallan de forma independiente:

1. **Ingesta (ETL)**: procesos por lotes que se ejecutan en GitHub Actions según horarios (cron) y escriben en
   PostgreSQL. No dependen de que la API esté encendida.
2. **Almacenamiento**: PostgreSQL con tablas normalizadas (esquema `public`) y un modelo dimensional de solo
   lectura (esquema `bi`) para reportería.
3. **API analítica (FastAPI)**: autenticación, autorización y cálculo bajo demanda (indicadores, ML, riesgo,
   backtesting) sobre los datos almacenados.
4. **Interfaz (Next.js)**: tablero responsivo en tema oscuro que consume la API mediante un *proxy* del mismo
   origen (`/api/*`), de modo que las cookies de sesión son de primera parte.

```mermaid
flowchart TB
  subgraph GH[GitHub Actions]
    C1[etl.yml · cron horario/diario/semanal]
    C2[ci.yml · lint + pruebas + build]
  end
  subgraph Ext[APIs externas]
    B[Binance] & CG[CoinGecko] & TD[Twelve Data] & AV[Alpha Vantage] & F[FRED] & BG[Banguat] & G[GDELT]
  end
  C1 -- extract --> Ext
  C1 -- load --> PG[(PostgreSQL<br/>public + bi)]
  subgraph App
    API[FastAPI · uvicorn]
    WEB[Next.js]
  end
  WEB -- "/api/* (rewrite)" --> API
  API -- SQLAlchemy (rol fri_app) --> PG
  PBI[Power BI Desktop] -- "solo SELECT (rol fri_bi)" --> PG
```

## Componentes del backend

| Paquete | Responsabilidad |
|---|---|
| `app/core` | Configuración (`pydantic-settings`), seguridad (scrypt, JWT, CSRF), rate limiting |
| `app/db` | Motor y sesiones SQLAlchemy, catálogos iniciales (`seed.py`) |
| `app/models` | Modelos ORM: mercados, ETL, analítica, portafolio, alertas, banca, autenticación |
| `app/etl` | Cliente HTTP con reintentos/límites, conectores por fuente, validaciones de calidad, calendario NYSE, orquestación |
| `app/analytics` | Indicadores, riesgo, ML/minería, backtesting, motor de señales (funciones puras, sin BD) |
| `app/services` | Puente entre analítica y BD: post-proceso, señales, alertas, portafolio, retención |
| `app/banking` | Generador sintético, monitoreo (reglas + Isolation Forest + Random Forest), servicio de alertas |
| `app/api` | Routers REST, dependencias de autenticación/autorización, serialización segura |
| `app/cli.py` | Operación: `seed`, `create-user`, `etl`, `bank` |

**Principio de diseño:** la analítica (`app/analytics`) son funciones puras sobre `DataFrame` → se prueban sin
base de datos y se reutilizan desde la API, el ETL y los notebooks de estudio.

## Decisiones de arquitectura (ADR resumidos)

| # | Decisión | Alternativas | Motivo |
|---|---|---|---|
| 1 | ETL en GitHub Actions, no en el servidor web | Celery/APScheduler en el backend | El plan gratuito de Render suspende el servicio; Actions garantiza ejecución programada gratuita y registro de cada corrida |
| 2 | PostgreSQL (Supabase en producción) | SQLite, MongoDB | Funciones de ventana, `PERCENTILE_CONT`, JSONB, RLS y compatibilidad directa con Power BI |
| 3 | Cálculo de indicadores en Python + instantánea persistida | Todo en SQL / todo en vivo | pandas es más expresivo para Wilder/MACD; la tabla `indicator_snapshots` evita recalcular para alertas y BI |
| 4 | Cookie HttpOnly + CSRF *double submit* | JWT en `localStorage` | Un XSS no puede robar la sesión; CSRF mitigado con token y `SameSite=Lax` |
| 5 | Proxy `/api` en Next.js | CORS entre dominios | Cookies de primera parte en Vercel + Render sin configuración CORS compleja |
| 6 | Plotly cargado de forma diferida | Recharts / Chart.js | Velas japonesas, subgráficos y mapas de calor nativos; la carga diferida evita penalizar páginas sin gráficos |
| 7 | Binance para OHLCV cripto, CoinGecko para capitalización | Solo CoinGecko | CoinGecko gratuito no entrega volumen por vela diaria; Binance sí, sin clave |
| 8 | FRED para índices | Stooq / Yahoo | Stooq bloquea descargas automatizadas y Yahoo no es oficial; FRED es público y estable (solo cierre) |

## Separación de ambientes

`FRI_ENV` = `development` | `test` | `production`. En producción se desactiva la documentación interactiva de la
API (`/api/docs`), se exige `COOKIE_SECURE=true` (HTTPS) y se envía `Strict-Transport-Security`. Las pruebas usan
una base distinta (`TEST_DATABASE_URL`) que se borra y recrea con las migraciones en cada ejecución.
