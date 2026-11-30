-- =====================================================================================
-- Financial Risk Intelligence · Consultas SQL educativas (nivel intermedio y avanzado)
-- Cada consulta se ejecuta en las pruebas automaticas (tests/test_banking_sql.py).
-- Conectese con:  psql -h localhost -p 5434 -U fri_app -d fri
-- =====================================================================================

-- 1) JOIN basico: ultimo cierre de cada activo con su fuente y licencia.
--    DISTINCT ON es una extension de PostgreSQL: devuelve la PRIMERA fila de cada grupo segun ORDER BY.
SELECT DISTINCT ON (a.symbol)
       a.symbol, a.asset_class, p.date, p.close, s.name AS fuente
FROM assets a
JOIN prices_daily p ON p.asset_id = a.id
JOIN data_sources s ON s.id = p.source_id
ORDER BY a.symbol, p.date DESC;

-- 2) LEFT JOIN + IS NULL: activos que todavia NO tienen precios (anti-join).
SELECT a.symbol, a.name, s.code AS fuente
FROM assets a
JOIN data_sources s ON s.id = a.source_id
LEFT JOIN prices_daily p ON p.asset_id = a.id
WHERE p.asset_id IS NULL;

-- 3) GROUP BY + HAVING: clases de activo con mas de 2 activos y su historia media.
SELECT a.asset_class, COUNT(DISTINCT a.id) AS activos, COUNT(p.date) AS velas,
       ROUND(COUNT(p.date)::numeric / NULLIF(COUNT(DISTINCT a.id), 0), 1) AS velas_por_activo
FROM assets a
LEFT JOIN prices_daily p ON p.asset_id = a.id
GROUP BY a.asset_class
HAVING COUNT(DISTINCT a.id) > 2
ORDER BY velas DESC;

-- 4) Funcion de ventana LAG: rendimiento diario y logaritmico.
SELECT a.symbol, p.date, p.close,
       p.close / LAG(p.close) OVER w - 1          AS rendimiento_simple,
       LN(p.close / LAG(p.close) OVER w)          AS rendimiento_log
FROM prices_daily p
JOIN assets a ON a.id = p.asset_id
WHERE a.symbol = 'BTC'
WINDOW w AS (PARTITION BY p.asset_id ORDER BY p.date)
ORDER BY p.date DESC
LIMIT 10;

-- 5) Ventanas moviles: SMA 20 y volatilidad 30 dias calculadas en SQL (marco ROWS BETWEEN).
WITH r AS (
  SELECT p.asset_id, p.date, p.close,
         LN(p.close / LAG(p.close) OVER (PARTITION BY p.asset_id ORDER BY p.date)) AS lr
  FROM prices_daily p
)
SELECT a.symbol, r.date, r.close,
       AVG(r.close) OVER (PARTITION BY r.asset_id ORDER BY r.date ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) AS sma_20,
       STDDEV_SAMP(r.lr) OVER (PARTITION BY r.asset_id ORDER BY r.date ROWS BETWEEN 29 PRECEDING AND CURRENT ROW)
         * SQRT(365) AS vol_30d_anual
FROM r JOIN assets a ON a.id = r.asset_id
WHERE a.symbol = 'ETH'
ORDER BY r.date DESC
LIMIT 10;

-- 6) CTE encadenadas: maximo drawdown por activo (pico acumulado con MAX() OVER).
WITH serie AS (
  SELECT asset_id, date, close,
         MAX(close) OVER (PARTITION BY asset_id ORDER BY date ROWS UNBOUNDED PRECEDING) AS pico
  FROM prices_daily
), dd AS (
  SELECT asset_id, date, close / pico - 1 AS drawdown FROM serie
)
SELECT a.symbol, ROUND(MIN(dd.drawdown)::numeric, 4) AS max_drawdown
FROM dd JOIN assets a ON a.id = dd.asset_id
GROUP BY a.symbol
ORDER BY max_drawdown;

-- 7) Subconsulta correlacionada: activos cuyo ultimo cierre supera su promedio de 50 dias.
SELECT a.symbol, x.close AS ultimo_cierre
FROM assets a
JOIN LATERAL (SELECT close, date FROM prices_daily p WHERE p.asset_id = a.id ORDER BY date DESC LIMIT 1) x ON TRUE
WHERE x.close > (SELECT AVG(close) FROM (SELECT close FROM prices_daily p2 WHERE p2.asset_id = a.id
                                         ORDER BY date DESC LIMIT 50) ult50);

-- 8) CASE: clasificacion de cada dia segun la magnitud del movimiento.
WITH r AS (
  SELECT asset_id, date, close / LAG(close) OVER (PARTITION BY asset_id ORDER BY date) - 1 AS ret
  FROM prices_daily
)
SELECT a.symbol,
       CASE WHEN r.ret >= 0.05 THEN 'subida fuerte (>=5%)'
            WHEN r.ret > 0 THEN 'subida'
            WHEN r.ret <= -0.05 THEN 'caida fuerte (<=-5%)'
            WHEN r.ret < 0 THEN 'caida'
            ELSE 'sin cambio' END AS tipo_dia,
       COUNT(*) AS dias
FROM r JOIN assets a ON a.id = r.asset_id
WHERE r.ret IS NOT NULL
GROUP BY a.symbol, tipo_dia
ORDER BY a.symbol, dias DESC;

-- 9) PERCENTILE_CONT (agregado ordenado): VaR historico 95 % de cada activo en SQL puro.
WITH r AS (
  SELECT asset_id, close / LAG(close) OVER (PARTITION BY asset_id ORDER BY date) - 1 AS ret
  FROM prices_daily
)
SELECT a.symbol, -PERCENTILE_CONT(0.05) WITHIN GROUP (ORDER BY r.ret) AS var_95_1d, COUNT(r.ret) AS n
FROM r JOIN assets a ON a.id = r.asset_id
WHERE r.ret IS NOT NULL
GROUP BY a.symbol
HAVING COUNT(r.ret) >= 60
ORDER BY var_95_1d DESC;

-- 10) RANK / NTILE: ranking de rendimiento a 30 dias y quintiles.
WITH ult AS (
  SELECT asset_id, date, close, ROW_NUMBER() OVER (PARTITION BY asset_id ORDER BY date DESC) AS rn FROM prices_daily
), perf AS (
  SELECT u0.asset_id, u0.close / u30.close - 1 AS ret_30
  FROM ult u0 JOIN ult u30 ON u30.asset_id = u0.asset_id AND u30.rn = 31
  WHERE u0.rn = 1
)
SELECT a.symbol, ROUND(perf.ret_30::numeric, 4) AS ret_30,
       RANK() OVER (ORDER BY perf.ret_30 DESC) AS posicion,
       NTILE(5) OVER (ORDER BY perf.ret_30 DESC) AS quintil
FROM perf JOIN assets a ON a.id = perf.asset_id;

-- 11) Union "as-of": valor en quetzales de cada operacion con el tipo de cambio vigente ese dia.
SELECT t.trade_date, a.symbol, t.quantity * t.price AS monto_usd, fx.rate AS usd_gtq,
       t.quantity * t.price * fx.rate AS monto_gtq
FROM portfolio_transactions t
JOIN assets a ON a.id = t.asset_id
LEFT JOIN LATERAL (SELECT rate FROM fx_rates f WHERE f.base = 'USD' AND f.quote = 'GTQ' AND f.date <= t.trade_date
                   ORDER BY f.date DESC LIMIT 1) fx ON TRUE
ORDER BY t.trade_date;

-- 12) Monitoreo ETL: tasa de exito y duracion p95 por proceso (FILTER + percentil).
SELECT job_code,
       COUNT(*) AS ejecuciones,
       ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'success') / COUNT(*), 1) AS pct_exito,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY duration_seconds) AS duracion_p95_s,
       SUM(rows_loaded) AS filas_cargadas
FROM etl_runs
GROUP BY job_code
ORDER BY job_code;

-- 13) AML: posibles estructuraciones (>= 3 depositos en efectivo en 24 h cerca del umbral) con ventana por rango de tiempo.
WITH dep AS (
  SELECT customer_id, ts, amount,
         COUNT(*) OVER (PARTITION BY customer_id ORDER BY ts RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND CURRENT ROW) AS dep_24h
  FROM bank_transactions
  WHERE txn_type = 'deposito' AND channel = 'agencia' AND amount BETWEEN 65000 AND 76500 AND currency = 'GTQ'
)
SELECT c.code, d.ts, d.amount, d.dep_24h
FROM dep d JOIN bank_customers c ON c.id = d.customer_id
WHERE d.dep_24h >= 3
ORDER BY d.ts;

-- 14) Matriz de confusion del risk score (umbral 55) contra la etiqueta sintetica.
SELECT SUM(CASE WHEN risk_score >= 55 AND is_fraud_label THEN 1 ELSE 0 END)     AS verdaderos_positivos,
       SUM(CASE WHEN risk_score >= 55 AND NOT is_fraud_label THEN 1 ELSE 0 END) AS falsos_positivos,
       SUM(CASE WHEN risk_score < 55 AND is_fraud_label THEN 1 ELSE 0 END)      AS falsos_negativos,
       SUM(CASE WHEN risk_score < 55 AND NOT is_fraud_label THEN 1 ELSE 0 END)  AS verdaderos_negativos
FROM bank_transactions
WHERE risk_score IS NOT NULL;

-- 15) EXPLAIN ANALYZE: plan real de ejecucion. Debe usar el indice de la PK (asset_id, date).
EXPLAIN (ANALYZE, BUFFERS)
SELECT date, close FROM prices_daily
WHERE asset_id = (SELECT id FROM assets WHERE symbol = 'BTC') AND date >= CURRENT_DATE - 90
ORDER BY date;
