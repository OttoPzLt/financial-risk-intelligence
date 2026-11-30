# Financial Risk Intelligence

Plataforma personal de **análisis financiero, gestión de riesgos y monitoreo de datos**: criptomonedas, acciones,
índices, materias primas, divisas (incluido **USD/GTQ oficial del Banco de Guatemala**) e indicadores
macroeconómicos, con ETL automatizado, análisis técnico, minería de datos, modelos predictivos experimentales,
motor de señales explicables, backtesting, paper trading, portafolio personal, riesgo (VaR, CVaR, Monte Carlo,
estrés) y un módulo **LegalTech de prevención de fraude/AML** con datos 100 % sintéticos.

> Herramienta educativa y de apoyo a decisiones. **No** es asesoría de inversión, **no** ejecuta operaciones con
> dinero real y **no** se conecta a bancos ni exchanges.

## Stack

| Capa | Tecnología |
|---|---|
| Backend / analítica | Python 3.12+, FastAPI, SQLAlchemy 2, Alembic, pandas, NumPy, SciPy, scikit-learn, statsmodels |
| Base de datos | PostgreSQL (local o Supabase), esquema `bi` de solo lectura para Power BI |
| Frontend | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4, Plotly |
| Automatización | GitHub Actions (CI + ETL programado), Docker / docker-compose |
| Pruebas | pytest (114 pruebas: unitarias, integración con PostgreSQL, API, seguridad, red) |

## Arquitectura

```mermaid
flowchart LR
  subgraph Fuentes["Fuentes públicas / gratuitas"]
    BN[Binance] --- CG[CoinGecko] --- TD[Twelve Data] --- AV[Alpha Vantage]
    FR[FRED] --- BG[Banguat] --- GD[GDELT]
  end
  GA[GitHub Actions<br/>cron ETL] -->|extrae, valida, carga| DB[(PostgreSQL / Supabase)]
  Fuentes --> GA
  DB --> API[FastAPI<br/>analítica + seguridad]
  API -->|/api vía proxy| WEB[Next.js<br/>dashboard]
  DB -->|esquema bi, rol fri_bi| PBI[Power BI]
```

## Inicio rápido (local, sin Docker)

Requisitos: Python 3.12+ con [uv](https://docs.astral.sh/uv/), Node 20+, PostgreSQL 15+.

```powershell
# 1. Base de datos (roles con mínimo privilegio y bases fri / fri_test)
psql -h localhost -p 5434 -U <superusuario> -d postgres -v owner_pw="'...'" -v app_pw="'...'" -v bi_pw="'...'" -f sql/00_roles_y_base.sql
# 2. Backend
cd backend; copy .env.example .env   # complete cadenas y JWT_SECRET
uv sync
uv run alembic upgrade head
uv run python -m app.cli seed
uv run python -m app.cli create-user --username admin
uv run python -m app.cli etl --group todo --trigger manual
uv run python -m app.cli bank --load --monitor
uv run uvicorn app.main:app --port 8000
# 3. Frontend (otra terminal)
cd frontend; npm install; npm run dev     # http://localhost:3000
```

Con Docker: `copy .env.example .env`, edite valores y ejecute `docker compose up --build`
(interfaz en http://localhost:13000, API en http://localhost:18000; puertos configurables en `.env`).

## Módulos

Resumen ejecutivo · Explorador de mercados (alta de activos validada contra la fuente) · Criptomonedas ·
Acciones, índices, macro y USD/GTQ · Análisis técnico (velas, SMA/EMA, RSI, MACD, Bollinger, ATR, VWAP, ADX,
momentum, volumen/OBV, soportes/resistencias, cruces, rendimientos) · Minería de datos (Z-Score, IQR,
Isolation Forest, LOF, Pearson/Spearman, K-Means, ADF/Ljung-Box/ARIMA, regímenes de Markov) · Modelos
predictivos (Random Forest, Ridge, con referencias simples) · Señales explicables con historial y evaluación ·
Backtesting dentro/fuera de muestra · Paper trading · Portafolio (USD y GTQ, TWR vs índice, escenarios,
rebalanceo) · Riesgos (VaR, CVaR, drawdown, beta, liquidez, concentración, Monte Carlo, estrés) · Noticias ·
Riesgo bancario LegalTech · Centro de alertas · Monitoreo ETL · Calidad de datos · Configuración · Documentación.

## Documentación

Toda la documentación está en [`docs/`](docs) (también navegable dentro de la aplicación). Empiece por
[`docs/01_arquitectura.md`](docs/01_arquitectura.md) y [`docs/16_despliegue.md`](docs/16_despliegue.md).
Estado del proyecto: [`PROJECT_STATUS.md`](PROJECT_STATUS.md) · Pendientes: [`TASKS.md`](TASKS.md).

## Atribuciones

Data provided by CoinGecko · Binance public market data · Twelve Data · Alpha Vantage · FRED®, Federal Reserve
Bank of St. Louis · Banco de Guatemala · GDELT Project · ExchangeRate-API.
