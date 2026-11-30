# 10 · Backtesting y paper trading

## Reglas del motor

1. La posición objetivo se decide con el **cierre del día t** (indicadores causales).
2. La orden se ejecuta en la **apertura de t+1** (o el cierre de t+1 si no hay apertura), con **slippage
   desfavorable** y **comisión** porcentual + fija.
3. Stop-loss / take-profit con el mínimo/máximo del día. Si el precio abre más allá del stop (gap), se ejecuta en
   la apertura (peor que el stop). Si en un mismo día se tocan ambos, se asume el stop (supuesto conservador).
4. Solo largo, sin apalancamiento, sin dividendos. Una posición abierta al final se valúa a mercado.

## Estrategias

`sma_cross`, `rsi_reversion`, `macd_cross`, `bollinger_reversion`, `breakout` (Donchian) y `buy_and_hold` como
referencia obligatoria. Tamaño de posición: % del capital o **riesgo fijo por ATR** (arriesga x % del capital con
un stop a k·ATR).

## Dentro vs fuera de muestra

```
|------------- dentro de muestra (70 %) -------------|---- fuera de muestra (30 %) ----|
         optimización opcional de parámetros                 solo evaluación
```

La simulación es continua (los indicadores del tramo final se «calientan» con la historia previa, como en la
realidad) y las métricas se reportan por tramo. **Juzgue la estrategia por el tramo fuera de muestra** y siempre
contra buy & hold.

## Métricas

| Métrica | Definición |
|---|---|
| Rentabilidad acumulada | Capital final / inicial − 1 |
| CAGR | (1 + total)^(1/años) − 1 |
| Máximo drawdown | Mayor caída desde un pico de la curva de capital |
| Sharpe | (media de rendimientos − rf/N) / σ · √N |
| Sortino | Igual pero solo con la desviación de los rendimientos negativos |
| % ganadoras | Operaciones cerradas con P&L > 0 / cerradas |
| Profit factor | Ganancias brutas / pérdidas brutas |

## Paper trading

Cuentas con capital ficticio. Cada orden usa el **último precio disponible** (se registra su fuente y fecha),
aplica slippage y comisión configurables, impide comprar sin efectivo o vender más de lo que se tiene, y conserva
el historial y la nota de tesis. Nada sale de la aplicación.
