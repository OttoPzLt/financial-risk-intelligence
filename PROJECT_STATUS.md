# Estado del proyecto · Financial Risk Intelligence

**Última actualización:** 27/11/2026 · **Versión:** 1.0.0

## Resumen

| Área | Estado | Evidencia |
|---|---|---|
| Backend FastAPI (14 routers, 91 operaciones en 85 rutas) | ✅ Completo | `scripts/smoke_api.py`: 72/72 verificaciones OK |
| Base de datos (30 tablas, 2 migraciones, 18 vistas `bi`) | ✅ Completo | Migraciones aplicadas en local y en pruebas |
| ETL (10 procesos, 7 fuentes) | ✅ Funcionando con datos reales | Cripto 5 años, FRED (índices/commodities/FX), Banguat 5 años, macro, noticias |
| Acciones / ETF / oro | ⚠️ Parcial | Requiere `TWELVEDATA_API_KEY` gratuita; con la clave `demo` solo cargan algunos símbolos |
| Análisis técnico, minería, ML, señales, backtesting, riesgo | ✅ Completo | Pruebas unitarias + verificación en navegador |
| Portafolio, paper trading, alertas | ✅ Completo | Pruebas de API |
| Módulo bancario sintético | ✅ Completo | 28 177 transacciones, 700 clientes, 4 capas evaluadas |
| Frontend (19 módulos + login) | ✅ Completo | `tsc` y ESLint sin errores, `next build` OK, navegación de las 19 páginas sin errores |
| Seguridad | ✅ Completo | 16 pruebas de seguridad automatizadas |
| Pruebas | ✅ 114/114 | `uv run pytest` (incluye red y PostgreSQL) |
| CI/CD y ETL programado (GitHub Actions) | ✅ Activo | Repo público OttoPzLt/financial-risk-intelligence; secretos cargados |
| Docker | ✅ Backend / 📝 frontend | Render construye y ejecuta `backend/Dockerfile`; compose y Dockerfile del frontend sin probar |
| Despliegue (Supabase/Render/Vercel) | ✅ En producción | https://financial-risk-intelligence.vercel.app · API https://fri-api-c2w0.onrender.com |
| Documentación (22 guías en español) | ✅ Completo | `docs/` y página Documentación |

## Entorno local creado

* PostgreSQL 19 propio en **puerto 5434**, datos en `%LOCALAPPDATA%\fri-pgdata` (fuera de OneDrive). Las
  instancias existentes en 5432/5433 no se tocaron.
* Contraseñas de los roles en `%LOCALAPPDATA%\fri-secrets.txt`; cadenas de conexión y usuario inicial en
  `backend/.env` (ambos fuera del control de versiones).
* Usuario de la aplicación: `admin` (contraseña aleatoria en `backend/.env`, clave `FRI_LOCAL_ADMIN_PASSWORD`).
  **Cámbiela** en Configuración → Seguridad.
* Servidores de desarrollo: `fri-api` (8000) y `fri-web` (3000) en `ProyectosOP/.claude/launch.json`.

## Datos cargados (27/11/2026)

* 64 582 velas e indicadores; 28 activos en catálogo (18 con historia).
* 10 series macro (≈ 46 000 observaciones), USD/GTQ diario desde 2021.
* 160 titulares GDELT; 18 señales generadas; 28 177 transacciones bancarias sintéticas, 429 alertas.

## Decisiones relevantes tomadas durante el desarrollo

* **Stooq descartado** (exige verificación JavaScript); **Yahoo** implementado pero deshabilitado (no oficial).
* Índices desde **FRED** (solo cierre) → ATR/ADX/VWAP no aplican a índices: se informa en la interfaz.
* Se eliminaron del portafolio local 2 operaciones y 1 cuenta simulada creadas por la prueba de humo
  (registrado en la auditoría como `limpieza_datos_prueba`).
