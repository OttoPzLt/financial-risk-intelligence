# 22 · Presentación profesional y preguntas de entrevista

## Discurso de 60 segundos

> «Construí Financial Risk Intelligence, una plataforma de análisis financiero de punta a punta. Un ETL en
> GitHub Actions extrae datos de siete fuentes públicas —Binance, CoinGecko, Twelve Data, FRED, Banco de
> Guatemala, GDELT— con reintentos, control de cuotas y cargas incrementales idempotentes en PostgreSQL. Sobre
> esos datos, una API en FastAPI calcula indicadores técnicos, riesgo (VaR, CVaR, Monte Carlo, estrés),
> detección de anomalías y modelos predictivos con partición temporal y embargo para evitar fuga de
> información; y un motor de señales explicables que se evalúa a posteriori. Incluye backtesting dentro y
> fuera de muestra, un módulo de monitoreo AML con 28 000 transacciones sintéticas, un modelo dimensional para
> Power BI con rol de solo lectura y 114 pruebas automatizadas, incluidas de seguridad.»

## Demostración sugerida (8 minutos)

1. **Monitoreo ETL**: corridas, duplicados detectados, próxima ejecución → ingeniería de datos.
2. **Análisis técnico** de BTC con parámetros cambiados → visualización.
3. **Modelos**: entrenar RF y mostrar que **no** supera la referencia → criterio estadístico.
4. **Backtesting** con optimización: dentro vs fuera de muestra → sobreajuste.
5. **Riesgos**: VaR y Monte Carlo del portafolio → riesgo.
6. **Riesgo bancario**: alerta → investigación → trazabilidad; matriz de confusión por capa.
7. **Power BI** conectado al esquema `bi` con `fri_bi`.

## Preguntas probables y respuestas guía

### Data Analyst
* **¿Diferencia entre Pearson y Spearman?** Pearson mide relación lineal y es sensible a extremos; Spearman usa
  rangos y capta relaciones monótonas. En retornos con colas gruesas, Spearman es más robusta.
* **¿Por qué rendimientos logarítmicos?** Son aditivos en el tiempo y más simétricos; los simples se agregan
  entre activos del portafolio.
* **¿Cómo comparas activos con escalas distintas?** Normalizo a base 100 o comparo rendimientos y volatilidad.
* **¿Cómo detectas datos atípicos?** z-score móvil causal, IQR robusto, Isolation Forest y LOF; reviso el
  contexto antes de eliminar (un salto real de cripto no es un error).

### Data Engineer
* **¿Cómo garantizas idempotencia?** PK natural `(asset_id, date)` + `INSERT ... ON CONFLICT DO UPDATE WHERE
  IS DISTINCT FROM`; reprocesar no duplica y cuenta solo filas cambiadas con `RETURNING`.
* **¿Carga incremental y correcciones?** Desde la última fecha menos 3 días; macro re-descarga 120 días porque
  se revisa.
* **¿Qué pasa si la API falla a mitad?** Reintentos con backoff, aislamiento por activo (estado `partial`),
  registro de error, notificación y recuperación automática en la siguiente corrida.
* **¿Límites de API?** Limitador por minuto en memoria + cuota diaria persistida que detiene antes de exceder.
* **¿Por qué GitHub Actions y no un cron en el servidor?** El servidor gratuito se suspende; Actions da
  ejecución programada, logs y reintento manual sin costo.
* **¿Límite de 65 535 parámetros?** Lo encontré con FRED (30 años de datos): se resolvió con lotes.

### Data Scientist / ML
* **¿Qué es data leakage y cómo lo evitaste?** Variables causales, objetivo separado, partición temporal sin
  barajar, embargo de h días, escalado dentro del pipeline, hiperparámetros solo en validación.
* **¿Por qué tu modelo no supera la referencia?** Los rendimientos diarios se parecen a una caminata aleatoria;
  reportarlo es más valioso que maquillar métricas.
* **¿Por qué exactitud balanceada?** Con clases desbalanceadas la exactitud premia predecir siempre la mayoritaria.
* **¿Por qué no muestras probabilidad?** No está calibrada; muestro Brier como diagnóstico.

### Risk Analyst
* **Limitaciones del VaR:** no mide la cola, depende de la ventana, la regla √t supone independencia; por eso
  añado CVaR, estrés y Monte Carlo.
* **Bootstrap vs normal en Monte Carlo:** bootstrap conserva colas gruesas y correlaciones del mismo día; la
  normal las subestima.
* **¿Concentración con 5 criptos?** El HHI puede verse bajo, pero su correlación ≈ 0,8 hace que no diversifiquen:
  por eso muestro contribución al riesgo y matriz de correlación.
* **AML:** estructuración, fondos de paso, PEP; diferencia entre anomalía, alerta y fraude confirmado;
  compromiso precisión/recall según capacidad de analistas.

### Seguridad
* **¿Por qué cookie HttpOnly y no localStorage?** Un XSS no puede leerla; CSRF se mitiga con token y SameSite.
* **¿Cómo evitas SQL injection?** Parámetros enlazados siempre; símbolos validados; pruebas con cargas maliciosas.
* **¿Mínimo privilegio?** Tres roles (DDL, DML, solo lectura BI) y RLS en Supabase.

## Lo que mejoraría con más tiempo (respuesta honesta)

Datos intradía, 2FA, rate limit distribuido, reentrenamiento programado con monitoreo de deriva, pruebas E2E
con Playwright en CI, y un catálogo de datos (dbt docs) sobre el esquema `bi`.
