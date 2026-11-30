"""Vistas analiticas (esquema bi), modelo dimensional para Power BI y RLS para Supabase.

Revision ID: 0002
Revises: 0001
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

VIEWS = r"""
CREATE SCHEMA IF NOT EXISTS bi;

-- ============================== DIMENSIONES ==============================
CREATE OR REPLACE VIEW bi.dim_asset AS
SELECT a.id AS asset_key, a.symbol, a.name, a.asset_class,
       CASE a.asset_class WHEN 'crypto' THEN 'Criptomoneda' WHEN 'stock' THEN 'Accion' WHEN 'etf' THEN 'ETF'
            WHEN 'index' THEN 'Indice' WHEN 'commodity' THEN 'Materia prima' ELSE 'Divisa' END AS asset_class_es,
       a.currency, COALESCE(a.sector, 'Sin sector') AS sector, a.exchange, s.name AS source_name,
       s.data_latency, a.is_active, a.is_benchmark
FROM assets a JOIN data_sources s ON s.id = a.source_id;

CREATE OR REPLACE VIEW bi.dim_date AS
WITH bounds AS (SELECT LEAST(COALESCE(MIN(date), CURRENT_DATE), CURRENT_DATE - 365) AS d0,
                       GREATEST(COALESCE(MAX(date), CURRENT_DATE), CURRENT_DATE) AS d1 FROM prices_daily)
SELECT d::date AS date_key, EXTRACT(YEAR FROM d)::int AS year, EXTRACT(QUARTER FROM d)::int AS quarter,
       EXTRACT(MONTH FROM d)::int AS month,
       (ARRAY['Enero','Febrero','Marzo','Abril','Mayo','Junio','Julio','Agosto','Septiembre','Octubre','Noviembre','Diciembre'])
           [EXTRACT(MONTH FROM d)::int] AS month_name,
       to_char(d, 'YYYY-MM') AS year_month, EXTRACT(ISOYEAR FROM d)::int AS iso_year, EXTRACT(WEEK FROM d)::int AS iso_week,
       EXTRACT(ISODOW FROM d)::int AS day_of_week, (EXTRACT(ISODOW FROM d) >= 6) AS is_weekend
FROM bounds, generate_series(bounds.d0, bounds.d1, interval '1 day') AS g(d);

CREATE OR REPLACE VIEW bi.dim_macro_series AS
SELECT id AS series_key, code, name, category, unit, frequency, source_code AS fred_code FROM macro_series;

-- Clientes bancarios SINTETICOS: se omite el nombre (minimizacion de datos aun siendo ficticios)
CREATE OR REPLACE VIEW bi.dim_bank_customer AS
SELECT id AS customer_key, code, customer_type, occupation, monthly_income, kyc_level, declared_risk, is_pep,
       region, opened_at, COALESCE(segment, 'sin_segmento') AS segment, risk_score
FROM bank_customers;

-- ============================== HECHOS: MERCADOS ==============================
CREATE OR REPLACE VIEW bi.fact_price_daily AS
SELECT p.asset_id AS asset_key, p.date AS date_key, p.open, p.high, p.low, p.close, p.volume,
       p.close / NULLIF(LAG(p.close) OVER w, 0) - 1 AS return_1d,
       LN(p.close / NULLIF(LAG(p.close) OVER w, 0)) AS log_return_1d,
       p.close * COALESCE(p.volume, 0) AS traded_value, p.data_type, p.ingested_at
FROM prices_daily p
WINDOW w AS (PARTITION BY p.asset_id ORDER BY p.date);

CREATE OR REPLACE VIEW bi.fact_indicators AS
SELECT asset_id AS asset_key, date AS date_key, close, ret_1d, ret_7d, ret_30d, sma_20, sma_50, sma_200, rsi_14,
       macd_hist, atr_14, adx_14, vol_30d_ann, zscore_ret, regime, (sma_50 > sma_200) AS golden_regime
FROM indicator_snapshots;

CREATE OR REPLACE VIEW bi.fact_monthly_returns AS
WITH m AS (
  SELECT asset_id, date_trunc('month', date)::date AS month,
         (ARRAY_AGG(close ORDER BY date DESC))[1] AS month_close
  FROM prices_daily GROUP BY asset_id, date_trunc('month', date)
)
SELECT asset_id AS asset_key, month AS date_key, month_close,
       month_close / NULLIF(LAG(month_close) OVER (PARTITION BY asset_id ORDER BY month), 0) - 1 AS monthly_return
FROM m;

CREATE OR REPLACE VIEW bi.fact_quote_latest AS
SELECT q.asset_id AS asset_key, q.price, q.change_24h_pct, q.volume_24h, q.market_cap, q.as_of, q.data_type,
       s.name AS source_name, q.fetched_at
FROM quotes_latest q JOIN data_sources s ON s.id = q.source_id;

CREATE OR REPLACE VIEW bi.fact_macro AS
SELECT series_id AS series_key, date AS date_key, value FROM macro_observations;

CREATE OR REPLACE VIEW bi.fact_fx_usd_gtq AS
SELECT f.date AS date_key, f.rate::float8 AS usd_gtq, s.name AS source_name
FROM fx_rates f JOIN data_sources s ON s.id = f.source_id WHERE f.base = 'USD' AND f.quote = 'GTQ';

CREATE OR REPLACE VIEW bi.fact_signal AS
SELECT id AS signal_key, asset_id AS asset_key, as_of_date AS date_key, generated_at, classification, score,
       risk_level, horizon_days, price_at_signal, outcome_return, outcome_label, evaluated_at, engine_version,
       jsonb_array_length(reasons) AS n_reasons, jsonb_array_length(contradictions) AS n_contradictions
FROM signals;

CREATE OR REPLACE VIEW bi.fact_backtest AS
SELECT b.id AS backtest_key, b.asset_id AS asset_key, b.created_at::date AS date_key, b.strategy,
       (b.metrics_in_sample->>'total_return')::float8 AS is_total_return, (b.metrics_in_sample->>'sharpe')::float8 AS is_sharpe,
       (b.metrics_out_sample->>'total_return')::float8 AS oos_total_return, (b.metrics_out_sample->>'sharpe')::float8 AS oos_sharpe,
       (b.metrics_out_sample->>'max_drawdown')::float8 AS oos_max_drawdown, (b.benchmark_metrics->>'total_return')::float8 AS bh_total_return
FROM backtest_runs b;

-- ============================== HECHOS: PORTAFOLIO ==============================
CREATE OR REPLACE VIEW bi.fact_portfolio_transaction AS
SELECT t.id AS transaction_key, t.asset_id AS asset_key, t.trade_date AS date_key, t.side,
       CASE WHEN t.side = 'buy' THEN t.quantity ELSE -t.quantity END AS signed_quantity,
       t.quantity, t.price, t.fee, t.quantity * t.price AS gross_amount,
       CASE WHEN t.side = 'buy' THEN t.quantity * t.price + t.fee ELSE -(t.quantity * t.price - t.fee) END AS net_cash_flow,
       fx.rate::float8 AS usd_gtq_on_trade_date
FROM portfolio_transactions t
LEFT JOIN LATERAL (SELECT rate FROM fx_rates f WHERE f.base = 'USD' AND f.quote = 'GTQ' AND f.date <= t.trade_date
                   ORDER BY f.date DESC LIMIT 1) fx ON TRUE;

CREATE OR REPLACE VIEW bi.fact_portfolio_holding AS
WITH q AS (
  SELECT asset_id, SUM(CASE WHEN side = 'buy' THEN quantity ELSE -quantity END) AS quantity
  FROM portfolio_transactions GROUP BY asset_id
), last_px AS (
  SELECT DISTINCT ON (asset_id) asset_id, close, date FROM prices_daily ORDER BY asset_id, date DESC
)
SELECT q.asset_id AS asset_key, q.quantity, lp.close AS last_close, lp.date AS price_date, q.quantity * lp.close AS market_value
FROM q LEFT JOIN last_px lp ON lp.asset_id = q.asset_id WHERE q.quantity > 0;

-- ============================== HECHOS: OPERACION ==============================
CREATE OR REPLACE VIEW bi.fact_etl_run AS
SELECT id AS run_key, job_code, trigger, started_at, started_at::date AS date_key, finished_at, status,
       rows_extracted, rows_loaded, rows_rejected, duplicates, api_calls, duration_seconds,
       (error_message IS NOT NULL) AS has_error
FROM etl_runs;

CREATE OR REPLACE VIEW bi.fact_data_quality AS
SELECT id AS issue_key, run_id AS run_key, asset_id AS asset_key, detected_at::date AS date_key, check_name, severity, affected_rows
FROM data_quality_issues;

-- ============================== HECHOS: BANCA (SINTETICO) ==============================
CREATE OR REPLACE VIEW bi.fact_bank_transaction AS
SELECT id AS transaction_key, customer_id AS customer_key, ts, ts::date AS date_key, txn_type, amount, currency,
       CASE WHEN currency = 'USD' THEN amount ELSE amount / 7.65 END AS amount_usd_sim,
       channel, counterparty_country, is_fraud_label, scenario, rule_score, anomaly_score, model_probability, risk_score
FROM bank_transactions;

CREATE OR REPLACE VIEW bi.fact_bank_alert AS
SELECT a.id AS alert_key, a.transaction_id AS transaction_key, a.customer_id AS customer_key, a.created_at::date AS date_key,
       a.alert_kind, a.risk_score, a.priority, a.status,
       (a.status = 'fraude_confirmado') AS is_confirmed_fraud,
       (a.status IN ('nueva','en_investigacion','escalada')) AS is_open,
       t.is_fraud_label
FROM bank_alerts a JOIN bank_transactions t ON t.id = a.transaction_id;
"""

GRANTS = r"""
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fri_bi') THEN
    EXECUTE 'GRANT USAGE ON SCHEMA bi TO fri_bi';
    EXECUTE 'GRANT SELECT ON ALL TABLES IN SCHEMA bi TO fri_bi';
  END IF;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fri_app') THEN
    EXECUTE 'GRANT USAGE ON SCHEMA bi TO fri_app';
    EXECUTE 'GRANT SELECT ON ALL TABLES IN SCHEMA bi TO fri_app';
  END IF;
  -- Supabase: las tablas del esquema public quedan expuestas via PostgREST a los roles anon/authenticated.
  -- Se habilita RLS SIN politicas (denegar todo) y se revocan privilegios: solo el backend accede.
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
    -- (sin format('%I'): el caracter % se duplicaria en el modo SQL offline de Alembic)
    EXECUTE (SELECT string_agg('ALTER TABLE public.' || quote_ident(tablename) || ' ENABLE ROW LEVEL SECURITY', '; ')
             FROM pg_tables WHERE schemaname = 'public' AND tableowner = current_user);
    EXECUTE 'REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated';
    EXECUTE 'REVOKE ALL ON ALL TABLES IN SCHEMA bi FROM anon, authenticated';
    EXECUTE 'REVOKE USAGE ON SCHEMA bi FROM anon, authenticated';
  END IF;
END $$;
"""

DROP = """
DROP SCHEMA IF EXISTS bi CASCADE;
CREATE SCHEMA bi;
"""


def upgrade() -> None:
    op.execute(VIEWS)
    op.execute(GRANTS)


def downgrade() -> None:
    op.execute(DROP)
