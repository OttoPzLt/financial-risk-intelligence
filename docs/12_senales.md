# 12 · Motor de señales (apoyo a decisiones)

## Factores y pesos (versión 1.0)

| Factor | Peso | Condición |
|---|---|---|
| Tendencia | ±1,5 (±2 si ADX > 25) | Precio vs SMA50 vs SMA200 y pendiente de la SMA50 |
| MACD | ±1 | Histograma del mismo signo y creciendo en magnitud |
| RSI | +0,75 / −0,75 | < 30 sobreventa / > 70 sobrecompra (contrario) |
| Momentum 20 sesiones | ±0,75 | Signo del rendimiento de 20 sesiones |
| Bollinger | ±0,5 | Cierre fuera de la banda (contrario) |
| Volumen | ±0,5 | Volumen > 1,5× su media en una sesión alcista/bajista |
| Correlación con el índice | ±0,5 | ρ > 0,6 con un índice que subió/cayó > 5 % en 50 sesiones |
| VIX | +0,25 | VIX < 15 |

**Riesgo** (puntos): volatilidad 30 d > 1,5× su mediana anual (+2) o > 1,2× (+1); anomalía |z| > 3 en 5 sesiones
(+2); drawdown 12 m < −30 % (+1); VIX > 30 (+1). 0 = bajo, 1 = medio, 2-3 = alto, ≥ 4 = muy alto.
Curva de rendimientos invertida se añade como contradicción para acciones/índices.

## Clasificación

1. Historia < 210 sesiones → **Información insuficiente**.
2. Riesgo muy alto → **Riesgo elevado**.
3. Puntaje ≥ +3 → **Posible oportunidad alcista**; ≤ −3 → **Posible oportunidad bajista**.
4. En otro caso → **Esperar confirmación**.

Cada señal guarda: indicadores que la generaron, condiciones cumplidas, factores en contra, nivel de riesgo,
horizonte (20 sesiones configurable), fecha de generación y fecha de los datos, y **condiciones de
invalidación** (cierre bajo SMA50, pérdida del soporte más cercano, precio − 2 ATR, vencimiento).

## Evaluación posterior

Cuando transcurre el horizonte, el proceso `signals` calcula el rendimiento real y etiqueta: **acierto** (> +1 %
en la dirección), **fallo** (> 1 % en contra), **neutral**; las clases no direccionales se marcan
`no_direccional`. **Señales → Historial y desempeño** muestra la tasa de acierto por clase. Una tasa cercana al
50 % indica que la señal no aporta ventaja: es información, no garantía.
