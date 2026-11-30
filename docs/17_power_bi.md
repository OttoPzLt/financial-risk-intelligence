# 17 · Integración con Power BI

## Conexión

1. *Obtener datos → Base de datos PostgreSQL*. Servidor `localhost:5434` (local) o el host del *session pooler*
   de Supabase; base `fri`.
2. Modo **Importar** (recomendado: el modelo es pequeño y la actualización diaria basta) o DirectQuery.
3. Usuario **`fri_bi`** (solo lectura, solo esquema `bi`). Seleccione únicamente vistas `bi.*`.
4. En Power BI Service, la actualización programada contra un PostgreSQL local requiere *On-premises data
   gateway*; contra Supabase no.

## Modelo estrella

```mermaid
erDiagram
  dim_date ||--o{ fact_price_daily : date_key
  dim_asset ||--o{ fact_price_daily : asset_key
  dim_asset ||--o{ fact_indicators : asset_key
  dim_asset ||--o{ fact_signal : asset_key
  dim_asset ||--o{ fact_portfolio_transaction : asset_key
  dim_asset ||--o{ fact_portfolio_holding : asset_key
  dim_date ||--o{ fact_signal : date_key
  dim_date ||--o{ fact_portfolio_transaction : date_key
  dim_date ||--o{ fact_fx_usd_gtq : date_key
  dim_macro_series ||--o{ fact_macro : series_key
  dim_bank_customer ||--o{ fact_bank_transaction : customer_key
  dim_bank_customer ||--o{ fact_bank_alert : customer_key
  dim_date ||--o{ fact_etl_run : date_key
```

Relaciones: todas **uno a varios**, filtro **unidireccional** desde la dimensión. Marque `dim_date` como tabla
de fechas (columna `date_key`). `fact_indicators` y `fact_price_daily` comparten `asset_key` + `date_key`:
relacione ambas solo con las dimensiones (no entre hechos).

## Medidas DAX

```dax
-- ===== Mercados =====
Ultimo Cierre =
VAR UltimaFecha = MAX ( fact_price_daily[date_key] )
RETURN CALCULATE ( MAX ( fact_price_daily[close] ), fact_price_daily[date_key] = UltimaFecha )

Rendimiento Periodo =
VAR Ini = CALCULATE ( MIN ( fact_price_daily[date_key] ) )
VAR Fin = CALCULATE ( MAX ( fact_price_daily[date_key] ) )
VAR PIni = CALCULATE ( MAX ( fact_price_daily[close] ), fact_price_daily[date_key] = Ini )
VAR PFin = CALCULATE ( MAX ( fact_price_daily[close] ), fact_price_daily[date_key] = Fin )
RETURN DIVIDE ( PFin, PIni ) - 1

Volatilidad Anualizada =
VAR Factor = IF ( SELECTEDVALUE ( dim_asset[asset_class] ) = "crypto", 365, 252 )
RETURN STDEV.S ( fact_price_daily[log_return_1d] ) * SQRT ( Factor )

VaR 95 Historico = - PERCENTILE.INC ( fact_price_daily[return_1d], 0.05 )

CVaR 95 Historico =
VAR Umbral = PERCENTILE.INC ( fact_price_daily[return_1d], 0.05 )
RETURN - AVERAGEX ( FILTER ( fact_price_daily, fact_price_daily[return_1d] <= Umbral ), fact_price_daily[return_1d] )

Max Drawdown =
MINX (
    fact_price_daily,
    VAR F = fact_price_daily[date_key]
    VAR Pico = CALCULATE ( MAX ( fact_price_daily[close] ), fact_price_daily[date_key] <= F, ALLEXCEPT ( fact_price_daily, fact_price_daily[asset_key] ) )
    RETURN DIVIDE ( fact_price_daily[close], Pico ) - 1
)

Dias Alcistas % = DIVIDE ( COUNTROWS ( FILTER ( fact_price_daily, fact_price_daily[return_1d] > 0 ) ), COUNTROWS ( fact_price_daily ) )

-- ===== Portafolio =====
Valor Portafolio USD = SUM ( fact_portfolio_holding[market_value] )
USD GTQ Vigente = CALCULATE ( MAX ( fact_fx_usd_gtq[usd_gtq] ), LASTDATE ( fact_fx_usd_gtq[date_key] ) )
Valor Portafolio GTQ = [Valor Portafolio USD] * [USD GTQ Vigente]
Capital Invertido = CALCULATE ( SUM ( fact_portfolio_transaction[net_cash_flow] ), fact_portfolio_transaction[side] = "buy" )
Peso Activo = DIVIDE ( [Valor Portafolio USD], CALCULATE ( [Valor Portafolio USD], ALL ( dim_asset ) ) )
HHI Concentracion = SUMX ( VALUES ( dim_asset[asset_key] ), [Peso Activo] ^ 2 )

-- ===== Senales =====
Senales Evaluadas = CALCULATE ( COUNTROWS ( fact_signal ), NOT ISBLANK ( fact_signal[evaluated_at] ) )
Tasa Acierto Senales = DIVIDE ( CALCULATE ( COUNTROWS ( fact_signal ), fact_signal[outcome_label] = "acierto" ),
                                CALCULATE ( COUNTROWS ( fact_signal ), fact_signal[outcome_label] IN { "acierto", "fallo", "neutral" } ) )

-- ===== Operacion ETL =====
Tasa Exito ETL = DIVIDE ( CALCULATE ( COUNTROWS ( fact_etl_run ), fact_etl_run[status] = "success" ), COUNTROWS ( fact_etl_run ) )
Filas Cargadas = SUM ( fact_etl_run[rows_loaded] )
Errores Calidad = CALCULATE ( COUNTROWS ( fact_data_quality ), fact_data_quality[severity] = "error" )

-- ===== Banca (sintetico) =====
Alertas Abiertas = CALCULATE ( COUNTROWS ( fact_bank_alert ), fact_bank_alert[is_open] = TRUE () )
Fraude Confirmado = CALCULATE ( COUNTROWS ( fact_bank_alert ), fact_bank_alert[is_confirmed_fraud] = TRUE () )
Precision Alertas = DIVIDE ( CALCULATE ( COUNTROWS ( fact_bank_alert ), fact_bank_alert[is_fraud_label] = TRUE () ), COUNTROWS ( fact_bank_alert ) )
Monto Alto Riesgo USD = CALCULATE ( SUM ( fact_bank_transaction[amount_usd_sim] ), fact_bank_transaction[risk_score] >= 55 )
```

## KPIs y KRIs

| Tipo | Indicador | Umbral sugerido |
|---|---|---|
| KPI | Rendimiento del portafolio vs S&P 500 (TWR) | ≥ índice en 12 meses |
| KPI | Tasa de éxito ETL | ≥ 98 % |
| KPI | Frescura de datos (días de retraso) | cripto 0-1, acciones ≤ 3 |
| KPI | Tasa de acierto de señales direccionales | > 55 % para considerarlas informativas |
| KRI | VaR 95 % 1 día del portafolio | ≤ 3 % del valor |
| KRI | Máximo drawdown | > −25 % alerta |
| KRI | HHI de concentración | > 0,25 alerta |
| KRI | VIX | > 30 alerta |
| KRI | Alertas bancarias abiertas > 7 días | 0 |
| KRI | Errores de calidad de datos (7 días) | 0 |

## Páginas recomendadas

1. **Resumen ejecutivo**: tarjetas (valor USD/GTQ, P&L, VaR, VIX), línea de valor vs índice, top movimientos.
2. **Mercados**: matriz por clase de activo, velas/línea por activo con segmentador, rendimientos mensuales (mapa de calor).
3. **Riesgo**: VaR/CVaR por activo, drawdown, volatilidad móvil, concentración.
4. **Señales**: distribución por clasificación, tasa de acierto, tabla con razones (desde la app).
5. **Operación de datos**: corridas ETL por estado, duración, filas, errores de calidad.
6. **Riesgo bancario (sintético)**: alertas por estado/origen, embudo revisión → fraude confirmado, montos por segmento.
