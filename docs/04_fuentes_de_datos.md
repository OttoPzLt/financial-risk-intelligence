# 04 · Fuentes de datos, licencias y límites

Verificación realizada el 27/11/2026 con solicitudes reales (ver `tests/test_network.py`).

| Fuente | Datos | Clave | Límites gratuitos | Latencia | Condiciones |
|---|---|---|---|---|---|
| **Binance public market data** (`data-api.binance.vision`) | Velas OHLCV diarias y ticker 24 h de cripto | No | Peso 6 000/min (se usa 600/min) | Tiempo real (ticker) | Términos de uso de la API de Binance; datos públicos de mercado |
| **CoinGecko** (Public/Demo) | Capitalización, búsqueda de monedas | Opcional (Demo) | ~10-30 llamadas/min | Retrasado (1-5 min) | Atribución obligatoria «Data provided by CoinGecko» |
| **Twelve Data** (Basic) | Acciones, ETF, oro (XAU/USD) | **Sí** (gratuita) | 800 créditos/día, 8/min | Retrasado / cierre | Uso personal; la clave `demo` solo sirve para unos pocos símbolos |
| **Alpha Vantage** | Respaldo de acciones | **Sí** (gratuita) | 25 solicitudes/día | Cierre | Uso personal |
| **FRED** (St. Louis Fed) | S&P 500, Nasdaq, Dow Jones, WTI, Brent, EUR/USD, USD/MXN, CPI, tasas, desempleo, VIX | Opcional | Generoso | Cierre diario/mensual | Datos públicos; algunas series con derechos de terceros: citar fuente |
| **Banco de Guatemala** (SOAP `TipoCambio`) | Tipo de cambio de referencia USD/GTQ | No | — | Diario | Fuente oficial |
| **ExchangeRate-API** (open access) | Respaldo USD/GTQ | No | Diario | Diario | Atribución requerida |
| **GDELT DOC 2.0** | Titulares de noticias (metadatos) | No | 1 solicitud / 5 s | ~15 min | Solo metadatos; el contenido pertenece a cada medio |
| **Yahoo Finance** | Respaldo de acciones | No | — | Retrasado | **No oficial**, sin licencia: deshabilitado por defecto (`ENABLE_YAHOO_UNOFFICIAL`) |

Descartadas: **Stooq** (desde 2025 exige verificación con JavaScript para descargas CSV, incompatible con un
proceso automatizado).

## Cobertura actual

* **Cripto (8):** BTC, ETH, SOL, XRP, BNB, ADA, DOGE, LINK.
* **Acciones (7):** AAPL, MSFT, NVDA, AMZN, GOOGL, META, TSLA — requieren `TWELVEDATA_API_KEY`.
* **ETF (4):** SPY, QQQ, GLD, TLT — requieren `TWELVEDATA_API_KEY`.
* **Índices (3):** S&P 500, Nasdaq Composite, Dow Jones (FRED, solo cierre).
* **Materias primas:** oro XAU/USD (Twelve Data), WTI y Brent (FRED).
* **Divisas:** USD/GTQ (Banguat), EUR/USD y USD/MXN (FRED).
* **Macro (10 series):** CPI, CPI subyacente, Fed Funds, Tesoro 10 y 2 años, diferencial 10-2, desempleo, VIX,
  índice amplio del dólar, hipoteca 30 años.

Nuevos activos: pestaña **Explorador de mercados → Agregar activo** (búsqueda en CoinGecko o Twelve Data). El
sistema **valida el símbolo contra la fuente antes de registrarlo** y ejecuta la carga histórica inicial.

## Sin datos simulados en mercados reales

Los módulos de mercado solo muestran datos descargados. Si una fuente falla o falta una clave, la interfaz lo
indica («sin historia cargada», error en Monitoreo ETL) en lugar de rellenar valores. Las series sintéticas
existen únicamente en `tests/` y en el módulo bancario, claramente rotuladas.
