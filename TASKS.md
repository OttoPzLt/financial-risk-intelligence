# Tareas

## Requieren intervención del usuario

- [ ] Obtener una clave gratuita de **Twelve Data** (https://twelvedata.com/pricing → Basic) y ponerla en
      `backend/.env` (`TWELVEDATA_API_KEY`) → luego `uv run python -m app.cli etl --job equities --force`.
- [ ] (Opcional) Clave gratuita de **Alpha Vantage** como respaldo y **CoinGecko Demo**.
- [ ] Cambiar la contraseña del usuario `admin` local y la de producción (Configuración → Seguridad). La de
      producción está en `%LOCALAPPDATA%\fri-secrets.txt` (`PROD_ADMIN_PASSWORD`).
- [ ] Al obtener la clave de Twelve Data, actualizarla en: `backend/.env`, secreto `TWELVEDATA_API_KEY` de
      GitHub y variable de Render `fri-api`.
- [x] Repositorio público en GitHub, Supabase, Render, Vercel y secretos de Actions (29/11/2026).
- [ ] (Opcional) Elegir un tema privado de **ntfy.sh** y/o SMTP para notificaciones push/correo.
- [ ] (Opcional) Construir el informe de Power BI con `powerbi/medidas.dax`.
- [ ] Tras reiniciar Windows, iniciar el PostgreSQL local del proyecto (comando en `docs/16_despliegue.md`).

## Verificaciones pendientes por limitaciones del entorno

- [ ] `docker compose up --build` (Docker Desktop apagado durante el desarrollo).
- [ ] Primera ejecución real de `ci.yml` y `etl.yml` en GitHub Actions.

## Mejoras futuras (fuera del alcance actual)

- [ ] Datos intradía y velas de 1 h para cripto.
- [ ] 2FA (TOTP) y rate limiting distribuido (Redis/Upstash) si se usan varias réplicas.
- [ ] Reentrenamiento programado de modelos con monitoreo de deriva.
- [ ] Pruebas E2E con Playwright en CI.
- [ ] Renderizar diagramas Mermaid dentro de la página de Documentación (hoy se ven en GitHub).
- [ ] CSP con *nonces* para eliminar `'unsafe-inline'`.

## Completadas

- [x] Backend, ETL, analítica, ML, señales, backtesting, paper trading, portafolio, riesgo, banca sintética.
- [x] Frontend con 19 módulos, responsivo y en tema oscuro; exportación CSV/Excel.
- [x] Seguridad: autenticación, sesiones, CSRF, rate limit, roles, auditoría, mínimo privilegio, RLS.
- [x] 114 pruebas automatizadas en verde; ruff, tsc, ESLint y build sin errores.
- [x] Documentación educativa (22 guías), consultas SQL, Power BI, guía de entrevista.
