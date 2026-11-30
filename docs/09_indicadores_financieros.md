# 09 · Indicadores técnicos

Todos los indicadores son **causales**: su valor en t solo usa datos ≤ t (prueba
`test_all_indicators_are_causal`). Los parámetros se configuran en **Análisis técnico**.

| Indicador | Fórmula | Interpretación | Limitación |
|---|---|---|---|
| **SMA(n)** | promedio de los últimos n cierres | Tendencia suavizada | Retraso; cruces falsos en rangos |
| **EMA(n)** | `EMA_t = α·P_t + (1−α)·EMA_{t−1}`, α = 2/(n+1) | Más reactiva | Sensible a picos |
| **RSI(14)** | `100 − 100/(1 + RS)`, RS = media Wilder de subidas / bajadas | > 70 sobrecompra, < 30 sobreventa | Puede quedarse en extremos en tendencias |
| **MACD(12,26,9)** | EMA12 − EMA26; señal = EMA9 del MACD; histograma = diferencia | Cruces y cambio de impulso | Rezagado |
| **Bollinger(20,2)** | SMA20 ± 2σ (σ poblacional); %B = (P − inf)/(sup − inf) | Volatilidad relativa | Tocar la banda no es señal de giro |
| **ATR(14)** | Media Wilder del rango verdadero `max(H−L, |H−C₋₁|, |L−C₋₁|)` | Volatilidad absoluta, stops | Requiere H/L |
| **VWAP(20)** | Σ(precio típico·vol)/Σvol en 20 días | «Precio justo» negociado | Estándar intradía: aquí es aproximación diaria |
| **ADX(14)** | Media Wilder de DX = 100·|+DI − −DI|/(+DI + −DI) | > 25 tendencia definida | No da dirección |
| **Momentum(n)** | (P_t / P_{t−n} − 1)·100 | Impulso | Ruidoso |
| **OBV** | Σ signo(ΔP)·volumen | Confirmación por volumen | Volumen depende de la plaza |
| **Volatilidad histórica** | σ(ln P_t/P_{t−1}) en n días × √N | Riesgo | Mira hacia atrás |
| **Soportes/resistencias** | Pivotes locales (ventana 21) agrupados con tolerancia 1,5 % | Zonas de giro | Zonas aproximadas |
| **Cruce dorado / de la muerte** | SMA50 cruza sobre/bajo SMA200 | Cambio de tendencia de largo plazo | Muy rezagado |

## Rendimientos

Diario, semanal (`W`), mensual (`ME`), anual (`YE`) por remuestreo calendario, y 1d/1s/1m/3m/1a/YTD sobre el
último cierre disponible.

## Ejemplo manual (para estudio)

Cierres: 44,34 · 44,09 · 44,15 · 43,61 · 44,33 → SMA(5) = 220,52 / 5 = **44,104**.
Para RSI con n = 2 (Wilder clásico): variaciones −0,25, +0,06, −0,54, +0,72. Media inicial de subidas =
(0 + 0,06)/2 = 0,03; de bajadas = (0,25 + 0)/2 = 0,125.

* Tras −0,54: subidas = (0,03·1 + 0)/2 = 0,015; bajadas = (0,125·1 + 0,54)/2 = 0,3325 → RS = 0,045 → **RSI = 4,3**.
* Tras +0,72: subidas = (0,015 + 0,72)/2 = 0,3675; bajadas = (0,3325 + 0)/2 = 0,1663 → RS = 2,21 → **RSI = 68,9**.

> La implementación usa `ewm(alpha=1/n, adjust=False)`, que inicia el suavizado con la primera observación en
> lugar de un promedio simple: los primeros valores difieren levemente del Wilder clásico y la diferencia
> desaparece tras unas decenas de sesiones.
