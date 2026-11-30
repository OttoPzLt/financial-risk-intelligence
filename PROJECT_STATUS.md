# Estado del proyecto · Financial Risk Intelligence

**Última actualización:** 29/11/2026 · **Versión:** 1.0.1

## Resumen

| Área | Estado | Evidencia |
|---|---|---|
| Backend FastAPI (14 routers, 91 operaciones en 85 rutas) | ✅ Completo | `scripts/smoke_api.py`: 72/72 verificaciones OK |
| Base de datos (30 tablas, 2 migraciones, 18 vistas `bi`) | ✅ Completo | Migraciones aplicadas en local y en pruebas |
| ETL (10 procesos, 7 fuentes) | ✅ Funcionando con datos reales | Cripto 5 años, FRED (índices/commodities/FX), Banguat 5 años, macro, noticias |
| Acciones / ETF / oro (local) | ✅ Completo | Clave real de Twelve Data en `backend/.env`: 12/12 símbolos, 47 784 velas (2007-2026), 24 créditos |
| Acciones / ETF / oro (producción) | ⚠️ Parcial | GitHub Actions y Render siguen con la clave `demo` hasta que el usuario actualice esos secretos |
| Análisis técnico, minería, ML, señales, backtesting, riesgo | ✅ Completo | Pruebas unitarias + verificación en navegador |
| Portafolio, paper trading, alertas | ✅ Completo | Pruebas de API |
| Módulo bancario sintético | ✅ Completo | 28 177 transacciones, 700 clientes, 4 capas evaluadas |
| Frontend (19 módulos + login) | ✅ Completo | `tsc` y ESLint sin errores, `next build` OK, navegación de las 19 páginas sin errores |
| Seguridad | ✅ Completo | 16 pruebas de seguridad automatizadas |
| Pruebas | ✅ 114/114 | `uv run pytest` (incluye red y PostgreSQL) |
| CI/CD y ETL programado (GitHub Actions) | ✅ Activo | Repo público OttoPzLt/financial-risk-intelligence; secretos cargados |
| Docker / Docker Compose | ✅ Probado (29/11/2026) | Imágenes backend (937 MB) y frontend (323 MB) construidas; stack completo verificado en proyecto aislado `fri-dockertest` |
| Despliegue (Supabase/Render/Vercel) | ✅ En producción | https://financial-risk-intelligence.vercel.app · API https://fri-api-c2w0.onrender.com |
| Documentación (22 guías en español) | ✅ Completo | `docs/` y página Documentación |

## Entorno local

* PostgreSQL 19 propio en **puerto 5434**, datos en `C:\Users\pazot\fri-local\pgdata` (fuera de OneDrive y de
  AppData). Las instancias existentes en 5432/5433 (PG18 y PG19 como servicios) no se tocan.
* **Arranque automático** al iniciar sesión mediante la tarea programada *«FRI PostgreSQL local (5434)»* (creada el
  29/11/2026, sin administrador; verificada: resultado 0, servidor fuera del contexto de Claude). Manual:
  `scripts\postgres-local.ps1 start` desde una ventana propia de PowerShell.
* `backend/.env` apunta solo a la base local (`fri`, y `fri_test` para pruebas). Producción usa sus propias
  credenciales en Render y GitHub Actions.

### Prueba de Docker Compose (29/11/2026)

Ejecutada con Docker Engine 29.8.1 / Compose v5.5.1 en un proyecto aislado (`-p fri-dockertest`) con un override
temporal fuera del repo: puertos alternativos solo en `127.0.0.1` (DB 55434, API 18000, web 13000), base de datos
en `tmpfs` (sin volúmenes) y credenciales de prueba aleatorias desechadas al terminar.

| Prueba | Resultado |
|---|---|
| `docker compose config` | ✅ válido |
| Build de imágenes (`backend/Dockerfile`, `frontend/Dockerfile`) | ✅ 58 s, sin errores (solo aviso npm de ESLint 9 obsoleto) |
| Arranque: `db` healthy, API responde `/api/health` en ~4 s | ✅ |
| Inicialización de roles y bases (`sql/docker-init.sh`) | ✅ `fri_owner`, `fri_app`, `fri_bi`; bases `fri` y `fri_test` |
| Migraciones Alembic `0001`→`0002` y catálogos al arrancar | ✅ 31 tablas, 18 vistas `bi`, 28 FK, 62 índices, 28 activos |
| Mínimo privilegio | ✅ `fri_bi` lee `bi` y no `public`; `fri_app` sin `CREATE` |
| Frontend → backend por el proxy `/api` | ✅ login 200 con cookie HttpOnly; 401 sin sesión; 403 sin CSRF; 8 endpoints 200; 22 documentos |
| ETL dentro del contenedor (`fx_gtq`, Banguat) | ✅ 1 826 filas, 11 llamadas, 2,2 s |
| Limpieza `docker compose down` (sin `-v`) | ✅ 0 contenedores, 0 volúmenes, 0 redes; imágenes conservadas |
| Entorno local y servicios 5432/5433 durante la prueba | ✅ sin cambios |

**Correcciones aplicadas tras la prueba y verificadas (29/11/2026):** el `docker-compose.yml` ahora publica por
defecto en `127.0.0.1` los puertos 55434 (DB), 18000 (API) y 13000 (web), configurables con `FRI_DB_PORT`,
`FRI_API_PORT`, `FRI_WEB_PORT` y `FRI_BIND_ADDRESS`; la API tiene healthcheck de 5 s y el frontend espera a que
esté sana. Segunda corrida (override solo con `tmpfs`, puertos tomados del compose): `config` válido; arranque en
15 s en orden db → backend (healthy) → frontend; puertos escuchando solo en `127.0.0.1` e inaccesibles desde la IP
de red; CORS = `http://localhost:13000`; prueba E2E por la interfaz idéntica a la primera (login 200, 401/403,
8 endpoints 200, 22 documentos, `X-Frame-Options: DENY`); `down` sin `-v` sin restos; entorno local intacto.

### Segunda auditoría (29/11/2026, noche): causa real

* Síntoma: desde la PowerShell del usuario `Test-Path "$env:LOCALAPPDATA\fri-pgdata"` devolvía `False`, mientras
  que desde la terminal de Claude existía.
* **Causa real:** Claude Desktop está instalado como paquete MSIX (`C:\Program Files\WindowsApps\Claude_…`). Los
  procesos que lanza ven `%LOCALAPPDATA%` **redirigido** a
  `C:\Users\pazot\AppData\Local\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Local\`. La instancia (y
  `fri-secrets.txt`) se crearon desde Claude, así que quedaron ahí: invisibles para una consola normal y en una
  carpeta que Windows borra si la app se restablece o desinstala. Por la misma razón el servidor moría al cerrar
  Claude (cierre abrupto del 27/11). El diagnóstico anterior (cmd/Git Bash) era incorrecto.
* Acción (sin borrar nada): apagado limpio, copia verificada (1 947 archivos, 209 118 274 bytes, 0 diferencias) a
  `C:\Users\pazot\fri-local\pgdata` y del archivo de secretos a `C:\Users\pazot\fri-local\fri-secrets.txt`;
  inicio desde la nueva ruta. La copia antigua sigue en la carpeta del paquete como respaldo.
* Verificado desde la nueva ruta: 31 tablas, 18 vistas `bi`, 28 FK, 62 índices, 112 366 velas (12/12 símbolos de
  Twelve Data); prueba de humo 72/72 directo y vía frontend.
### Auditoría del 29/11/2026 (primer diagnóstico, corregido arriba)

* Síntoma: `pg_ctl -D "$env:LOCALAPPDATA\fri-pgdata" ...` decía que el directorio no existía y 5434 no escuchaba.
* Hallazgos: el directorio **sí existía e íntegro** (PG 19, 185 MB). El error de ruta se reproduce al ejecutar el
  comando en **cmd o Git Bash**, donde `$env:LOCALAPPDATA` no se expande (se toma literal). El servidor estaba
  detenido porque su proceso terminó de forma abrupta el 27/11 (sin apagado limpio en el log, `postmaster.pid`
  huérfano); el equipo no se reinició, así que lo terminó el cierre del proceso que lo había lanzado.
* Acción: se inició la misma instancia; PostgreSQL aplicó la recuperación del WAL sin pérdida de datos. No fue
  necesario reconstruir nada ni borrar bases. Migraciones en `0002 (head)`, catálogos al día.
* Verificado: 31 tablas (30 + `alembic_version`), 18 vistas `bi`, 28 FK, 62 índices; backend y frontend locales;
  prueba de humo 72/72 directo y vía proxy del frontend; `pytest` 114/114; ruff, tsc y ESLint sin errores;
  ningún secreto en el árbol ni en el historial de git.
* Corrección de código: Twelve Data guardaba la vela **abierta** del día para XAU/USD; ahora se excluye el día en
  curso para todos los instrumentos (`etl/sources/twelvedata.py`).
* Contraseñas de los roles en `%USERPROFILE%\fri-local\fri-secrets.txt`; cadenas de conexión y usuario inicial en
  `backend/.env` (ambos fuera del control de versiones).
* Usuario de la aplicación: `admin` (contraseña aleatoria en `backend/.env`, clave `FRI_LOCAL_ADMIN_PASSWORD`).
  **Cámbiela** en Configuración → Seguridad.
* Servidores de desarrollo: `fri-api` (8000) y `fri-web` (3000) en `ProyectosOP/.claude/launch.json`.

## Datos cargados en la base local (29/11/2026)

* ≈ 112 000 velas (64 582 + 47 784 de Twelve Data); 28 activos en catálogo, todos con historia; 28 señales.
* 10 series macro (≈ 46 000 observaciones), USD/GTQ diario desde 2021.
* 160 titulares GDELT; 18 señales generadas; 28 177 transacciones bancarias sintéticas, 429 alertas.

## Decisiones relevantes tomadas durante el desarrollo

* **Stooq descartado** (exige verificación JavaScript); **Yahoo** implementado pero deshabilitado (no oficial).
* Índices desde **FRED** (solo cierre) → ATR/ADX/VWAP no aplican a índices: se informa en la interfaz.
* Se eliminaron del portafolio local 2 operaciones y 1 cuenta simulada creadas por la prueba de humo
  (registrado en la auditoría como `limpieza_datos_prueba`).
