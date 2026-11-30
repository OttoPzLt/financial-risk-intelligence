# 08 · Machine Learning: metodología anti-fuga

## Modelos disponibles

| Modelo | Tarea | Objetivo | Referencias de comparación |
|---|---|---|---|
| Random Forest (`class_weight="balanced"`) | Clasificación | ¿El precio sube en h sesiones? | Clase mayoritaria, persistencia (signo de los últimos 5 días) |
| Ridge (regresión lineal regularizada, escalada) | Regresión | Rendimiento a h sesiones | Pronóstico 0, media histórica |
| Regresión lineal CAPM | Descriptiva | Alfa y beta frente al índice | — |

Variables (12): rendimientos 1/2/5/10, volatilidad 10/30, RSI, histograma MACD normalizado, distancia a SMA50 y
SMA200, %B de Bollinger y z-score del volumen. **Todas** usan datos ≤ t (verificado en
`tests/test_ml.py::test_features_do_not_use_future_data`).

## Partición temporal con embargo

```
|------------ entrenamiento 60 % ------------|h|---- validación 20 % ----|h|---- prueba 20 % ----|
```

* **Nunca se barajan** las filas.
* El objetivo de la última fila de entrenamiento mira h días hacia adelante: si la validación empezara
  inmediatamente, compartirían información. El **embargo** de h filas elimina esa fuga
  (López de Prado, *Advances in Financial Machine Learning*, cap. 7).
* Hiperparámetros elegidos **solo** con validación. Luego se reentrena con entrenamiento + validación y se evalúa
  **una única vez** en prueba.
* El escalado (`StandardScaler`) vive dentro de un `Pipeline`: se ajusta solo con los datos de entrenamiento.

## Métricas

| Métrica | Fórmula / lectura |
|---|---|
| Exactitud | aciertos / total (engañosa si las clases están desbalanceadas) |
| Exactitud balanceada | promedio del recall de cada clase (la usada para comparar) |
| Precisión | TP / (TP + FP): de lo que predije «sube», cuánto subió |
| Recall | TP / (TP + FN): de lo que subió, cuánto detecté |
| F1 | media armónica de precisión y recall |
| Brier | error cuadrático de la probabilidad (calibración); 0,25 = azar |
| RMSE / MAE | error del rendimiento pronosticado |
| Acierto direccional | % de veces que el signo pronosticado coincide |

## Honestidad en los resultados

* El modelo se declara útil solo si supera a la mejor referencia por **más de 2 puntos** de exactitud
  balanceada (clasificación) o reduce el RMSE ≥ 1 % (regresión). En los datos reales de BTC (nov-2026) el Random
  Forest **no** supera a las referencias, y la interfaz lo dice explícitamente.
* **No se muestran probabilidades como «confianza»**: la probabilidad de un bosque aleatorio no está calibrada;
  se muestra solo la clase predicha y la calibración (Brier) observada en prueba.
* Cada entrenamiento queda registrado en `model_runs` con parámetros, variables, periodos, métricas,
  referencias y limitaciones.

## Riesgos de sobreajuste y cómo se mitigan

| Riesgo | Mitigación |
|---|---|
| Look-ahead | Variables causales, objetivo separado, embargo |
| Selección por suerte | Rejilla pequeña (6 combinaciones), evaluación única en prueba |
| Árboles memorizan | `min_samples_leaf` ≥ 20, profundidad máxima ≤ 8 |
| No estacionariedad | Evaluación en el periodo más reciente; se recomienda reentrenar periódicamente |
| Optimismo del backtest | Ver `10_backtesting.md` (fuera de muestra separado) |
