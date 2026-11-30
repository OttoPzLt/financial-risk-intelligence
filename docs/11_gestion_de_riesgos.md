# 11 · Gestión de riesgos

| Medida | Cálculo | Lectura | Limitación |
|---|---|---|---|
| **VaR histórico** | −percentil (1−c) de los rendimientos; h días: × √h | «En el 95 % de los días no se pierde más de X» | No dice cuánto en el 5 % restante; regla √h supone independencia |
| **VaR paramétrico** | −(μ + z₁₋c·σ) | Comparación con la normal | Subestima colas gruesas |
| **CVaR / Expected Shortfall** | media de las pérdidas peores que el VaR | Severidad en la cola | Inestable con poca historia |
| **Máximo drawdown** | min(P / máx. acumulado − 1) | Peor caída sufrida, con fechas de pico, valle y recuperación | Depende del periodo |
| **Beta** | cov(rᵢ, r_m) / var(r_m) contra S&P 500 (o BTC para cripto) | Sensibilidad al mercado | Inestable; con R² bajo es poco útil |
| **Volatilidad** | σ × √N | Dispersión anual | Simétrica |
| **Correlación** | Pearson entre posiciones | Diversificación real | Cambia en crisis (tiende a 1) |
| **Concentración** | HHI = Σ wᵢ²; N efectivo = 1/HHI | baja < 0,15 ≤ moderada < 0,25 ≤ alta | Ignora correlaciones |
| **Contribución al riesgo** | wᵢ(Σw)ᵢ / wᵀΣw | Qué posición aporta la varianza | Basada en covarianza histórica |
| **Liquidez** | ADV 30 d en USD, iliquidez de Amihud, días para liquidar vendiendo ≤ 10 % del ADV | Capacidad de salir | Volumen de una plaza; FRED no publica volumen |
| **Monte Carlo** | 5 000 trayectorias por *bootstrap* de días completos o normal multivariada | Percentiles, probabilidad de pérdida, VaR/CVaR del horizonte | Modelo: no prevé eventos sin precedente |
| **Estrés histórico** | Rendimiento real de cada activo en: COVID 2020, bajista 2022, FTX 2022, SVB 2023 | Impacto de crisis pasadas | Activos sin historia no se cubren (se informa la cobertura) |
| **Estrés hipotético** | Choques por clase (corrección, caída tipo 2008, invierno cripto, inflación) | Escenarios de caída del mercado | Choques fijos |

## Ejemplo manual de VaR histórico

Con 250 rendimientos diarios ordenados de menor a mayor, el VaR 95 % es el valor en la posición 0,05·250 ≈ 12.
Si ese rendimiento es −3,1 % y la posición vale USD 10 000, el VaR 1 día ≈ **USD 310**. El CVaR es el promedio
de los 12 peores rendimientos (p. ej. −4,6 % → USD 460).

## Uso en la plataforma

* **Por activo:** VaR/CVaR, distribución con el umbral marcado, drawdown, volatilidad móvil, beta y liquidez.
* **Portafolio:** con sus posiciones registradas o un portafolio hipotético.
* **Ranking:** todos los activos ordenados por VaR 95 %.
* El motor de señales usa la volatilidad relativa, anomalías recientes, el drawdown y el VIX para fijar el
  **nivel de riesgo** de cada señal.
