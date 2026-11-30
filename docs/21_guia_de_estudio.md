# 21 · Guía de estudio: reproducir los cálculos a mano

El objetivo es que pueda explicar y reproducir cada resultado sin la plataforma. Exporte datos desde cualquier
tabla (botón **Excel**) o con SQL.

## 1. Obtener la serie

```sql
SELECT p.date, p.close FROM prices_daily p JOIN assets a ON a.id = p.asset_id
WHERE a.symbol = 'BTC' ORDER BY p.date DESC LIMIT 300;
```

## 2. En Excel / Google Sheets

| Cálculo | Fórmula (columna B = cierre, filas ordenadas ascendentes) |
|---|---|
| Rendimiento simple | `=B3/B2-1` |
| Rendimiento log | `=LN(B3/B2)` |
| SMA 20 | `=PROMEDIO(B2:B21)` y arrastrar |
| Volatilidad 30 d anual | `=DESVEST.M(D2:D31)*RAIZ(365)` (D = log rend.) |
| VaR 95 % histórico | `=-PERCENTIL.INC(C2:C301;0,05)` |
| CVaR 95 % | `=-PROMEDIO.SI(C2:C301;"<="&PERCENTIL.INC(C2:C301;0,05))` |
| Drawdown | `=B2/MAX($B$2:B2)-1` y luego `=MIN(...)` |
| Beta | `=PENDIENTE(rend_activo; rend_indice)` |
| Correlación Pearson | `=COEF.DE.CORREL(r1; r2)` |

Compare con **Riesgos → Por activo** y **Análisis técnico**: las diferencias deben ser mínimas (redondeo, o la
ventana exacta de fechas).

## 3. En Python (cuaderno)

```python
import pandas as pd, numpy as np
from sqlalchemy import create_engine
eng = create_engine("postgresql+psycopg://fri_bi:...@localhost:5434/fri")
df = pd.read_sql("SELECT date_key, close, return_1d FROM bi.fact_price_daily f "
                 "JOIN bi.dim_asset a USING (asset_key) WHERE a.symbol='ETH' ORDER BY date_key", eng)
r = df["return_1d"].dropna()
print("VaR95", -np.quantile(r, 0.05), "CVaR95", -r[r <= np.quantile(r, 0.05)].mean())
print("Vol anual", np.log(df.close).diff().std() * np.sqrt(365))
```

## 4. Ejercicios guiados

1. **Sin look-ahead:** calcule la SMA 20 con 300 filas y luego con 310. ¿Cambian los primeros 300 valores?
   (No deben cambiar.) Repita con `rolling(..., center=True)` y observe por qué esa versión sí filtra el futuro.
2. **Backtest a mano:** con 10 días de precios, aplique «comprar si cierre > SMA3» ejecutando en la apertura del
   día siguiente; compare con la tabla de operaciones del módulo Backtesting.
3. **Matriz de confusión bancaria:** ejecute la consulta 14 de `sql/02_consultas_educativas.sql` y calcule
   precisión = TP/(TP+FP) y recall = TP/(TP+FN). Cambie el umbral (55 → 40) y explique el efecto.
4. **Embargo:** con 1 000 filas y h = 5, ¿qué índices quedan en cada bloque de `temporal_split`? Verifique con
   `uv run python -c "from app.analytics.ml import temporal_split ..."`.
5. **Monte Carlo:** con 1 000 simulaciones de 20 días por bootstrap de rendimientos, calcule el percentil 5 del
   valor final y compárelo con el VaR histórico × √20.

## 5. Ruta sugerida de lectura del código

`analytics/indicators.py` → `analytics/risk.py` → `etl/http.py` → `etl/quality.py` → `etl/pipeline.py` →
`analytics/ml.py` → `analytics/backtest.py` → `analytics/signals.py` → `banking/monitoring.py` → `main.py`.
