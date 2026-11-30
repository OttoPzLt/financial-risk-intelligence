# Tareas

## Requieren intervención del usuario

- [ ] **Producción con la clave real de Twelve Data** (hoy usa `demo`): actualizar el secreto
      `TWELVEDATA_API_KEY` en GitHub (Settings → Secrets → Actions) y la variable de Render `fri-api`.
      Luego ejecutar *Actions → ETL programado → Run workflow* con `job=equities` y `force=true`.
- [ ] Cambiar la contraseña del usuario `admin` local y la de producción (Configuración → Seguridad). La de
      producción está en `%USERPROFILE%\fri-local\fri-secrets.txt` (`PROD_ADMIN_PASSWORD`).
- [ ] (Opcional) Clave gratuita de **Alpha Vantage** como respaldo y **CoinGecko Demo**.
- [ ] (Opcional) Elegir un tema privado de **ntfy.sh** y/o SMTP para notificaciones push/correo.
- [ ] (Opcional) Construir el informe de Power BI con `powerbi/medidas.dax`.
- [ ] Cuando confirme que todo funciona tras reiniciar Windows, decidir si se borra la copia antigua de los datos en
      `AppData\Local\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Local\fri-pgdata` (respaldo).

## Pendientes menores detectados en la prueba de Docker (29/11/2026)

- [ ] Actualizar ESLint (aviso de versión 9 obsoleta en el build) y evaluar reducir la imagen del
      backend (937 MB).

## Mejoras futuras (fuera del alcance actual)

- [ ] Datos intradía y velas de 1 h para cripto.
- [ ] 2FA (TOTP) y rate limiting distribuido (Redis/Upstash) si se usan varias réplicas.
- [ ] Reentrenamiento programado de modelos con monitoreo de deriva.
- [ ] Pruebas E2E con Playwright en CI.
- [ ] Renderizar diagramas Mermaid dentro de la página de Documentación (hoy se ven en GitHub).
- [ ] CSP con *nonces* para eliminar `'unsafe-inline'`.

## Completadas

- [x] Docker: imágenes y stack completo probados con Compose en proyecto aislado (29/11/2026).
- [x] Compose: puertos configurables sin choques (13000/18000/55434), publicados solo en `127.0.0.1`, y frontend
      que espera a la API sana; verificado con una segunda corrida aislada (29/11/2026).
- [x] Commits `ed1275a` y `a7f608f` (Twelve Data, script de PostgreSQL local, documentación) en GitHub.
- [x] Datos locales movidos a `C:\Users\pazot\fri-local` y tarea programada de arranque automático (29/11/2026).
- [x] Auditoría y recuperación del PostgreSQL local (29/11/2026); Twelve Data verificado en local (12/12 símbolos).
- [x] Repositorio público en GitHub, Supabase, Render, Vercel y secretos de Actions (29/11/2026).
- [x] Primera ejecución real de `ci.yml` (verde) y `etl.yml` (éxito contra Supabase).
- [x] Backend, ETL, analítica, ML, señales, backtesting, paper trading, portafolio, riesgo, banca sintética.
- [x] Frontend con 19 módulos, responsivo y en tema oscuro; exportación CSV/Excel.
- [x] Seguridad: autenticación, sesiones, CSRF, rate limit, roles, auditoría, mínimo privilegio, RLS.
- [x] 114 pruebas automatizadas en verde; ruff, tsc, ESLint y build sin errores.
- [x] Documentación educativa (22 guías), consultas SQL, Power BI, guía de entrevista.
