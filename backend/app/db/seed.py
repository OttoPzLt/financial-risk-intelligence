"""Catalogos iniciales (idempotente: se puede ejecutar varias veces sin duplicar).

Incluye fuentes de datos con su licencia/limites, activos de seguimiento, series
macroeconomicas, definicion de procesos ETL, reglas bancarias y configuracion por defecto.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import AppSetting, Asset, BankRule, DataSource, EtlJob, MacroSeries

SOURCES: list[dict[str, Any]] = [
    dict(code="binance", name="Binance Public Market Data", base_url="https://data-api.binance.vision",
         license_note="Datos de mercado publicos sin clave (Binance API Terms of Use). Pares contra USDT; "
                      "USDT se trata como ~1 USD.", requires_key=False, rate_limit_per_min=600,
         daily_limit=None, data_latency="realtime"),
    dict(code="coingecko", name="CoinGecko API (Public/Demo)", base_url="https://api.coingecko.com/api/v3",
         license_note="Plan gratuito con atribucion obligatoria 'Data provided by CoinGecko'. Uso personal. "
                      "Datos con cache de 1-5 min.", requires_key=False, rate_limit_per_min=10,
         daily_limit=None, data_latency="delayed"),
    dict(code="twelvedata", name="Twelve Data (Basic gratuito)", base_url="https://api.twelvedata.com",
         license_note="Plan Basic: 800 creditos/dia y 8/min, requiere clave gratuita. Uso personal no "
                      "comercial. La clave 'demo' solo sirve para unos pocos simbolos.", requires_key=True,
         rate_limit_per_min=8, daily_limit=800, data_latency="delayed"),
    dict(code="alphavantage", name="Alpha Vantage (gratuito)", base_url="https://www.alphavantage.co",
         license_note="Plan gratuito: 25 solicitudes/dia, requiere clave. Respaldo de acciones y noticias.",
         requires_key=True, rate_limit_per_min=5, daily_limit=25, data_latency="eod"),
    dict(code="fred", name="FRED - Federal Reserve Bank of St. Louis", base_url="https://fred.stlouisfed.org",
         license_note="Datos publicos; algunas series tienen derechos de terceros (citar fuente). "
                      "Descarga CSV publica (fredgraph) o API con clave gratuita.", requires_key=False,
         rate_limit_per_min=60, daily_limit=None, data_latency="eod"),
    dict(code="banguat", name="Banco de Guatemala - Servicio TipoCambio", base_url="https://www.banguat.gob.gt",
         license_note="Tipo de cambio de referencia oficial USD/GTQ publicado por el Banco de Guatemala "
                      "(servicio web SOAP publico).", requires_key=False, rate_limit_per_min=20,
         daily_limit=None, data_latency="eod"),
    dict(code="erapi", name="ExchangeRate-API (open access)", base_url="https://open.er-api.com",
         license_note="Acceso abierto con atribucion requerida; actualizacion diaria. Respaldo de tipos de "
                      "cambio.", requires_key=False, rate_limit_per_min=10, daily_limit=None,
         data_latency="eod"),
    dict(code="gdelt", name="GDELT DOC 2.0 API", base_url="https://api.gdeltproject.org",
         license_note="Proyecto abierto; maximo 1 solicitud cada 5 segundos. Solo metadatos (titulo, enlace, "
                      "medio); el contenido pertenece a cada editor.", requires_key=False, rate_limit_per_min=10,
         daily_limit=None, data_latency="delayed"),
    dict(code="yahoo", name="Yahoo Finance (NO oficial)", base_url="https://query1.finance.yahoo.com",
         license_note="Endpoint no oficial y sin acuerdo de licencia. DESHABILITADO por defecto; habilitar "
                      "solo bajo su responsabilidad para uso personal.", requires_key=False,
         rate_limit_per_min=30, daily_limit=None, data_latency="delayed", enabled=False),
    dict(code="manual", name="Ingreso manual del usuario", base_url="local",
         license_note="Datos ingresados por el usuario.", requires_key=False, rate_limit_per_min=None,
         daily_limit=None, data_latency="historical"),
]

# (symbol, name, class, currency, exchange, sector, source, source_symbol, benchmark, meta)
ASSETS: list[tuple] = [
    ("BTC", "Bitcoin", "crypto", "USDT", "Binance", "Criptomoneda", "binance", "BTCUSDT", True, {"coingecko_id": "bitcoin"}),
    ("ETH", "Ethereum", "crypto", "USDT", "Binance", "Criptomoneda", "binance", "ETHUSDT", False, {"coingecko_id": "ethereum"}),
    ("SOL", "Solana", "crypto", "USDT", "Binance", "Criptomoneda", "binance", "SOLUSDT", False, {"coingecko_id": "solana"}),
    ("XRP", "XRP", "crypto", "USDT", "Binance", "Criptomoneda", "binance", "XRPUSDT", False, {"coingecko_id": "ripple"}),
    ("BNB", "BNB", "crypto", "USDT", "Binance", "Criptomoneda", "binance", "BNBUSDT", False, {"coingecko_id": "binancecoin"}),
    ("ADA", "Cardano", "crypto", "USDT", "Binance", "Criptomoneda", "binance", "ADAUSDT", False, {"coingecko_id": "cardano"}),
    ("DOGE", "Dogecoin", "crypto", "USDT", "Binance", "Criptomoneda", "binance", "DOGEUSDT", False, {"coingecko_id": "dogecoin"}),
    ("LINK", "Chainlink", "crypto", "USDT", "Binance", "Criptomoneda", "binance", "LINKUSDT", False, {"coingecko_id": "chainlink"}),
    ("AAPL", "Apple Inc.", "stock", "USD", "NASDAQ", "Tecnologia", "twelvedata", "AAPL", False, None),
    ("MSFT", "Microsoft Corp.", "stock", "USD", "NASDAQ", "Tecnologia", "twelvedata", "MSFT", False, None),
    ("NVDA", "NVIDIA Corp.", "stock", "USD", "NASDAQ", "Semiconductores", "twelvedata", "NVDA", False, None),
    ("AMZN", "Amazon.com Inc.", "stock", "USD", "NASDAQ", "Consumo discrecional", "twelvedata", "AMZN", False, None),
    ("GOOGL", "Alphabet Inc. (A)", "stock", "USD", "NASDAQ", "Comunicaciones", "twelvedata", "GOOGL", False, None),
    ("META", "Meta Platforms Inc.", "stock", "USD", "NASDAQ", "Comunicaciones", "twelvedata", "META", False, None),
    ("TSLA", "Tesla Inc.", "stock", "USD", "NASDAQ", "Consumo discrecional", "twelvedata", "TSLA", False, None),
    ("SPY", "SPDR S&P 500 ETF", "etf", "USD", "NYSE Arca", "ETF renta variable", "twelvedata", "SPY", True, None),
    ("QQQ", "Invesco QQQ (Nasdaq-100)", "etf", "USD", "NASDAQ", "ETF renta variable", "twelvedata", "QQQ", False, None),
    ("GLD", "SPDR Gold Shares", "etf", "USD", "NYSE Arca", "ETF materias primas", "twelvedata", "GLD", False, None),
    ("TLT", "iShares 20+ Year Treasury", "etf", "USD", "NASDAQ", "ETF renta fija", "twelvedata", "TLT", False, None),
    ("SPX", "S&P 500 (indice)", "index", "USD", "FRED", "Indice", "fred", "SP500", True, None),
    ("IXIC", "Nasdaq Composite (indice)", "index", "USD", "FRED", "Indice", "fred", "NASDAQCOM", False, None),
    ("DJI", "Dow Jones Industrial Average", "index", "USD", "FRED", "Indice", "fred", "DJIA", False, None),
    ("XAUUSD", "Oro (USD por onza)", "commodity", "USD", "Forex", "Metales preciosos", "twelvedata", "XAU/USD", False, None),
    ("WTI", "Petroleo WTI (USD/barril)", "commodity", "USD", "FRED", "Energia", "fred", "DCOILWTICO", False, None),
    ("BRENT", "Petroleo Brent (USD/barril)", "commodity", "USD", "FRED", "Energia", "fred", "DCOILBRENTEU", False, None),
    ("USDGTQ", "Dolar / Quetzal (referencia Banguat)", "fx", "GTQ", "Banguat", "Divisas", "banguat", "USD/GTQ", False, None),
    ("EURUSD", "Euro / Dolar", "fx", "USD", "FRED", "Divisas", "fred", "DEXUSEU", False, None),
    ("USDMXN", "Dolar / Peso mexicano", "fx", "MXN", "FRED", "Divisas", "fred", "DEXMXUS", False, None),
]

MACRO: list[tuple[str, str, str, str, str, str]] = [
    # code, name, category, unit, frequency, fred_code
    ("CPI", "Indice de precios al consumidor EE. UU. (CPI-U)", "inflacion", "indice 1982-84=100", "mensual", "CPIAUCSL"),
    ("CORE_CPI", "CPI subyacente (sin alimentos ni energia)", "inflacion", "indice", "mensual", "CPILFESL"),
    ("FEDFUNDS", "Tasa efectiva de fondos federales", "tasas", "%", "mensual", "FEDFUNDS"),
    ("UST10Y", "Rendimiento Tesoro EE. UU. 10 anios", "tasas", "%", "diaria", "DGS10"),
    ("UST2Y", "Rendimiento Tesoro EE. UU. 2 anios", "tasas", "%", "diaria", "DGS2"),
    ("SPREAD_10_2", "Diferencial 10 anios - 2 anios", "tasas", "puntos %", "diaria", "T10Y2Y"),
    ("UNRATE", "Tasa de desempleo EE. UU.", "empleo", "%", "mensual", "UNRATE"),
    ("VIX", "Indice de volatilidad CBOE VIX", "riesgo", "puntos", "diaria", "VIXCLS"),
    ("USD_BROAD", "Indice amplio del dolar (nominal)", "divisas", "indice", "diaria", "DTWEXBGS"),
    ("MORTGAGE30", "Tasa hipotecaria fija 30 anios", "tasas", "%", "semanal", "MORTGAGE30US"),
]

JOBS: list[tuple[str, str, str, bool]] = [
    ("crypto", "Velas diarias (Binance) y cotizaciones con capitalizacion (CoinGecko)", "15 * * * *", False),
    ("equities", "Acciones, ETF y oro (Twelve Data; respaldo Alpha Vantage)", "30 22 * * 1-5", True),
    ("fred_markets", "Indices, petroleo y divisas publicadas por FRED", "0 23 * * 1-5", True),
    ("fx_gtq", "Tipo de cambio de referencia USD/GTQ (Banguat; respaldo ExchangeRate-API)", "30 14 * * *", False),
    ("macro", "Series macroeconomicas FRED (inflacion, tasas, empleo, VIX)", "0 13 * * *", False),
    ("news", "Titulares financieros (GDELT)", "0 */6 * * *", False),
    ("postprocess", "Indicadores, regimenes y calidad posterior a la carga", "45 23 * * *", False),
    ("signals", "Generacion de senales y evaluacion de senales vencidas", "50 23 * * *", False),
    ("alerts", "Evaluacion de reglas de alerta", "20 * * * *", False),
    ("retention", "Limpieza y consolidacion segun politicas de retencion", "0 4 * * 0", False),
]

BANK_RULES: list[dict[str, Any]] = [
    dict(code="R01_MONTO_PERFIL", typology="fraude", weight=2.0,
         description="Monto muy superior al promedio historico del cliente (veces el promedio de 90 dias)",
         params={"multiple": 5.0, "min_amount": 1000}),
    dict(code="R02_ESTRUCTURACION", typology="AML", weight=3.0,
         description="Varios depositos en efectivo en 24 h justo por debajo del umbral de reporte",
         params={"threshold_usd": 10000, "band_pct": 0.15, "min_count": 3}),
    dict(code="R03_PAIS_RIESGO", typology="AML", weight=2.5,
         description="Contraparte en jurisdiccion de alto riesgo (lista de ejemplo basada en GAFI; actualizar)",
         params={"countries": ["KP", "IR", "MM"]}),
    dict(code="R04_HORARIO", typology="fraude", weight=1.0,
         description="Operacion de monto relevante en horario inusual (00:00-05:00)",
         params={"start_hour": 0, "end_hour": 5, "min_amount": 2000}),
    dict(code="R05_VELOCIDAD", typology="fraude", weight=1.5,
         description="Rafaga de operaciones en una hora (velocidad anormal)",
         params={"max_per_hour": 5}),
    dict(code="R06_DISPOSITIVO", typology="fraude", weight=1.5,
         description="Dispositivo nunca visto para el cliente combinado con monto alto",
         params={"min_amount": 3000}),
    dict(code="R07_PEP", typology="KYC", weight=1.5,
         description="Persona expuesta politicamente (PEP) con operacion relevante: debida diligencia reforzada",
         params={"min_amount": 5000}),
    dict(code="R08_CUENTA_NUEVA", typology="AML", weight=1.5,
         description="Cuenta con menos de 90 dias y transferencias de alto valor",
         params={"max_age_days": 90, "min_amount": 8000}),
    dict(code="R09_PASO", typology="AML", weight=2.5,
         description="Fondos de paso: dinero recibido y enviado (90-110%) en menos de 48 h",
         params={"window_hours": 48, "min_amount": 5000}),
]

SETTINGS: list[tuple[str, Any, str]] = [
    ("base_currency", "USD", "Moneda base de reporteria"),
    ("display_currencies", ["USD", "GTQ"], "Monedas de visualizacion del portafolio"),
    ("signal_horizon_days", 20, "Horizonte por defecto de las senales (dias de negociacion)"),
    ("risk_free_rate", 0.04, "Tasa libre de riesgo anual para Sharpe/Sortino (se actualiza con UST 2Y si existe)"),
    ("var_confidence", 0.95, "Nivel de confianza por defecto del VaR"),
    ("retention", {"etl_runs_days": 120, "news_days": 60, "notifications_days": 90, "audit_days": 365},
     "Politicas de retencion de registros operativos"),
    ("quiet_hours", {"start": "22:00", "end": "07:00", "tz": "America/Guatemala"},
     "Periodo de silencio global de notificaciones push/correo"),
]


def run_seed(db: Session) -> dict[str, int]:
    counts: dict[str, int] = {}
    for src in SOURCES:
        stmt = insert(DataSource).values(**src)
        stmt = stmt.on_conflict_do_update(
            index_elements=[DataSource.code],
            set_={k: stmt.excluded[k] for k in src if k not in ("code", "enabled")},
        )
        db.execute(stmt)
    counts["sources"] = len(SOURCES)
    src_ids = dict(db.execute(select(DataSource.code, DataSource.id)).all())

    for sym, name, cls, cur, exch, sector, src, ssym, bench, meta in ASSETS:
        stmt = insert(Asset).values(
            symbol=sym, name=name, asset_class=cls, currency=cur, exchange=exch, sector=sector,
            source_id=src_ids[src], source_symbol=ssym, is_benchmark=bench, meta=meta, added_by="seed",
        ).on_conflict_do_nothing(index_elements=[Asset.symbol])
        db.execute(stmt)
    counts["assets"] = len(ASSETS)

    for code, name, cat, unit, freq, fred_code in MACRO:
        db.execute(insert(MacroSeries).values(
            code=code, name=name, category=cat, unit=unit, frequency=freq,
            source_id=src_ids["fred"], source_code=fred_code,
        ).on_conflict_do_nothing(index_elements=[MacroSeries.code]))
    counts["macro"] = len(MACRO)

    for code, desc, cron, market_hours in JOBS:
        stmt = insert(EtlJob).values(code=code, description=desc, schedule_cron=cron,
                                     respects_market_hours=market_hours)
        db.execute(stmt.on_conflict_do_update(
            index_elements=[EtlJob.code],
            set_={"description": stmt.excluded.description, "schedule_cron": stmt.excluded.schedule_cron,
                  "respects_market_hours": stmt.excluded.respects_market_hours},
        ))
    counts["jobs"] = len(JOBS)

    for rule in BANK_RULES:
        db.execute(insert(BankRule).values(**rule).on_conflict_do_nothing(index_elements=[BankRule.code]))
    counts["bank_rules"] = len(BANK_RULES)

    for key, value, desc in SETTINGS:
        db.execute(insert(AppSetting).values(key=key, value=value, description=desc)
                   .on_conflict_do_nothing(index_elements=[AppSetting.key]))
    counts["settings"] = len(SETTINGS)
    db.commit()
    return counts
