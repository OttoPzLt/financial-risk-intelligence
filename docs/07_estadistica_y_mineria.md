# 07 · Estadística aplicada y minería de datos

## Rendimientos

* Simple: `r_t = P_t / P_{t-1} - 1` (se agrega entre activos: rendimiento de portafolio = Σ wᵢ rᵢ).
* Logarítmico: `ℓ_t = ln(P_t / P_{t-1})` (se suma en el tiempo; se usa para volatilidad y modelos).
* Anualización: volatilidad × √N con N = 252 (bolsa) o 365 (cripto, cotiza todos los días).

## Detección de anomalías (4 métodos)

| Método | Idea | Causal | Uso |
|---|---|---|---|
| **Z-Score móvil** | `z = (r_t − μ) / σ` con μ, σ de los 60 días **previos** | Sí | Señales y alertas |
| **IQR móvil** | Fuera de `[Q1 − 3·IQR, Q3 + 3·IQR]` de la ventana previa; robusto a colas | Sí | Descriptivo |
| **Isolation Forest** | Árboles aleatorios: lo que se aísla con pocas particiones es atípico | No (se ajusta a toda la historia) | Descriptivo |
| **Local Outlier Factor** | Densidad local frente a 35 vecinos | No | Descriptivo |

Variables de IF/LOF: rendimiento, |rendimiento|, rango relativo `(H−L)/C` y volumen relativo a su media de
20 días, estandarizadas. La columna «votos» cuenta cuántos métodos coinciden.

**Limitación:** en finanzas las colas son gruesas: un |z| > 3 ocurre más que el 0,27 % que predice la normal.
Una anomalía estadística no es un error de datos ni una oportunidad: es un evento a revisar.

## Correlaciones

* **Pearson**: relación lineal; sensible a valores extremos.
* **Spearman**: correlación de rangos; capta relaciones monótonas no lineales y es robusta a extremos.
* Se calculan sobre días hábiles comunes (las acciones no cotizan fines de semana) y se muestra la correlación
  móvil de 60 días BTC–S&P 500 para ver que la correlación **cambia con el tiempo**.

## Clustering K-Means

Variables por activo: CAGR, volatilidad, máximo drawdown, asimetría y beta frente al S&P 500, **estandarizadas**
(media 0, desviación 1) para que ninguna domine por escala. Se prueba k = 2…5 y se elige el mayor
**coeficiente de silueta** (−1 a 1; mayor = grupos compactos y separados).

## Series de tiempo

| Prueba | Hipótesis nula | Lectura |
|---|---|---|
| **ADF** (Dickey-Fuller aumentada) | La serie tiene raíz unitaria (no estacionaria) | p < 0,05 → estacionaria. Precios: casi nunca; rendimientos: casi siempre |
| **Ljung-Box** (10 rezagos) | No hay autocorrelación | p < 0,05 → hay memoria aprovechable (rara en rendimientos diarios) |
| **ACF** | — | Barras fuera de ±1,96/√n son significativas |
| **ARIMA(1,0,1)** | — | Estimado solo con entrenamiento; pronóstico un paso adelante en prueba vs pronóstico 0 |

## Regímenes de mercado

Modelo de **Markov con cambio de varianza** (statsmodels `MarkovRegression`, 2 estados): cada régimen tiene su
media y su volatilidad, y una matriz de transición entre estados. Se reportan:

* Probabilidad **filtrada** P(estado_t | datos hasta t): utilizable en tiempo real.
* Probabilidad **suavizada** P(estado_t | toda la muestra): solo análisis histórico (mira el futuro).
* Duración esperada de cada régimen = 1 / (1 − p_ii).

Respaldo si no converge: umbral causal del percentil 66 de la volatilidad de 30 días.

## Clasificación de tendencias (reglas transparentes)

Alcista si precio > SMA50 > SMA200 y la SMA50 sube en 10 sesiones; bajista en el caso inverso; lateral en otro
caso. El ADX (> 25) califica la fuerza. Se eligió una regla y no un modelo para que la clasificación sea
auditable y estable.
