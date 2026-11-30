# 14 · Automatizaciones y alertas

## GitHub Actions

| Workflow | Disparo | Qué hace |
|---|---|---|
| `ci.yml` | push a `main`, PR, manual | Backend: ruff + pytest con PostgreSQL de servicio y cobertura. Frontend: `tsc`, ESLint, `next build` |
| `etl.yml` | 4 horarios cron + manual (grupo, proceso, forzar) | Ejecuta el grupo de procesos contra la base de producción |
| `migraciones.yml` | Manual | `alembic upgrade head` + catálogos |

### Control de minutos

GitHub factura por job redondeando al minuto. Estimación mensual del ETL: frecuente 24×30 ≈ 720 min, noticias
4×30 ≈ 120 min, diario 30 × ~3 min ≈ 90 min, semanal ≈ 4 min → **≈ 935 min/mes**. Repositorio **público**:
ilimitado. **Privado**: 2 000 min gratis → cabe con margen. Para reducir, cambie el cron frecuente a `15 */2 * * *`.
`concurrency` evita ejecuciones superpuestas y `timeout-minutes` corta procesos colgados.

> GitHub desactiva los workflows programados de repositorios públicos sin actividad durante 60 días: un commit o
> una ejecución manual los reactiva.

### Secretos requeridos (Settings → Secrets and variables → Actions)

`DATABASE_URL` (Supabase, *session pooler*), `JWT_SECRET`, y opcionales `TWELVEDATA_API_KEY`,
`ALPHAVANTAGE_API_KEY`, `FRED_API_KEY`, `COINGECKO_DEMO_API_KEY`, `NTFY_TOPIC`, `SMTP_*`, `ALERT_EMAIL_TO`,
`MIGRATION_DATABASE_URL` (para el workflow de migraciones).

## Alertas

Tipos: variación de precio, nivel de precio, cambio de tendencia, RSI en zona extrema, pico de volatilidad,
anomalía (z-score), cambio de nivel de riesgo de la señal y fallo de ETL.

| Control | Cómo |
|---|---|
| Sin duplicados | `notifications.dedup_key` ÚNICO = regla + condición + fecha de datos → `ON CONFLICT DO NOTHING` |
| Sin repetición | Enfriamiento (`cooldown_minutes`) por regla; reglas de estado solo disparan al **cambiar** |
| Periodos de silencio | Por regla o global (22:00-07:00 Guatemala): se guarda en la app pero no se envía push/correo |
| Almacenamiento | Notificaciones leídas se eliminan a los 90 días (retención) |

## Canales gratuitos evaluados

| Canal | Implementación | Costo | Nota |
|---|---|---|---|
| En la app | Campana con contador + centro de alertas | 0 | Siempre activo |
| Push | **ntfy.sh**: POST a un tema privado; app móvil gratuita (Android/iOS) | 0 | Use un tema largo y aleatorio: quien lo conozca puede leerlo |
| Correo | SMTP propio (p. ej. Gmail con contraseña de aplicación) | 0 | Límite diario del proveedor |
| Web Push (VAPID) | No implementado | 0 | Requiere *service worker* y almacenar suscripciones; ntfy cubre el caso con menos complejidad |
