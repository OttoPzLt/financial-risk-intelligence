# 16 · Instalación y despliegue

## A. Local sin Docker (el entorno con el que se desarrolló)

1. PostgreSQL 15+ en ejecución. Cree roles y bases con `sql/00_roles_y_base.sql` (ver README).
   En esta máquina hay un clúster propio en el puerto **5434** con datos en `%USERPROFILE%\fri-local\pgdata`
   (`C:\Users\pazot\fri-local\pgdata`), independiente de las instancias 5432/5433. No es un servicio de
   Windows: inícielo **desde su propia ventana de PowerShell** (o con la tarea programada) con el script:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\postgres-local.ps1 start   # también: status | stop
   ```
   * **Arranque automático:** la tarea programada de Windows *«FRI PostgreSQL local (5434)»* (usuario actual,
     sin administrador) ejecuta `C:\Users\pazot\fri-local\postgres-local.ps1 start` 30 s después de iniciar
     sesión. Usa una copia del script fuera de OneDrive; si modifica `scripts/postgres-local.ps1`, vuelva a
     copiarlo allí. Comandos útiles:
     ```powershell
     Start-ScheduledTask -TaskName "FRI PostgreSQL local (5434)"            # iniciar ahora
     Get-ScheduledTaskInfo -TaskName "FRI PostgreSQL local (5434)"          # último resultado (0 = OK)
     Unregister-ScheduledTask -TaskName "FRI PostgreSQL local (5434)"       # quitar la tarea
     ```
   * **No guarde datos del proyecto en `%LOCALAPPDATA%` desde Claude Desktop.** Claude Desktop es una
     aplicación empaquetada (MSIX): sus procesos ven `%LOCALAPPDATA%` redirigido a
     `AppData\Local\Packages\Claude_<id>\LocalCache\Local`, carpeta invisible para una consola normal y que
     Windows elimina si la aplicación se restablece o desinstala. Además, un servidor lanzado desde Claude se
     detiene cuando Claude se cierra. Esa fue la causa real de los incidentes del 29/11/2026.
   * Si el servidor se cerró abruptamente, al iniciar verá «database system was interrupted» seguido de
     «ready to accept connections»: es la recuperación automática del WAL, no una pérdida de datos.
   * Recrear desde cero (solo si el directorio se perdió): `initdb` con PostgreSQL 19 en un directorio fuera de
     OneDrive, `sql/00_roles_y_base.sql`, `alembic upgrade head`, `python -m app.cli seed`, ETL y `bank --load`.
2. `backend/.env` desde `backend/.env.example`.
3. Backend: `uv sync`, `uv run alembic upgrade head`, `uv run python -m app.cli seed`, crear usuario, ETL inicial,
   `uv run uvicorn app.main:app --port 8000`.
4. Frontend: `npm install`, `npm run dev` (proxy `/api` → `BACKEND_URL`, por defecto `http://localhost:8000`).

## B. Docker

```powershell
copy .env.example .env        # reemplace TODOS los valores
docker compose up --build
docker compose exec backend python -m app.cli create-user --username admin
docker compose exec backend python -m app.cli etl --group todo --trigger manual
docker compose exec backend python -m app.cli bank --load --monitor
```

* Interfaz: http://localhost:13000 · API: http://localhost:18000/api/docs · PostgreSQL: `localhost:55434`.
* Los puertos se cambian en `.env` (`FRI_WEB_PORT`, `FRI_API_PORT`, `FRI_DB_PORT`) y por defecto no chocan con el
  desarrollo local (3000, 8000, 5434) ni con instancias en 5432/5433. `FRI_BIND_ADDRESS=127.0.0.1` los publica solo
  en este equipo.
* El frontend espera a que la API esté sana (healthcheck cada 5 s) antes de arrancar.
* `docker compose down` detiene y elimina los contenedores conservando los datos; **`down -v` borra el volumen
  `pgdata`** con toda la base de datos.

## Producción actual (desplegada el 29/11/2026)

| Componente | Dónde |
|---|---|
| Repositorio | https://github.com/OttoPzLt/financial-risk-intelligence (público) |
| Base de datos | Supabase, proyecto `financial-risk-intelligence` (`jwqhziffqvjsfasgqqtv`, us-east-1, plan Free) |
| API | Render `fri-api` → https://fri-api-c2w0.onrender.com (Docker, Free, Virginia) |
| Interfaz | Vercel `financial-risk-intelligence` → https://financial-risk-intelligence-otto-pz-lt-s-projects.vercel.app |
| ETL | GitHub Actions `etl.yml` (secretos `DATABASE_URL`, `MIGRATION_DATABASE_URL`, `JWT_SECRET`, claves de APIs) |

Roles en Supabase (cada consumidor con credencial propia y revocable):

| Rol | Uso | Permisos |
|---|---|---|
| `fri_owner` | Migraciones (Alembic) | Propietario de tablas y esquema `bi` |
| `fri_app` | ETL en GitHub Actions | DML en `public`, `BYPASSRLS` |
| `fri_api` | API en Render | Miembro de `fri_app`, `BYPASSRLS` |
| `fri_bi` | Power BI | Solo `SELECT` en `bi`, transacción de solo lectura |

* Conexión IPv4 (Render y GitHub): **session pooler `aws-2-us-east-1.pooler.supabase.com:5432`**, usuario
  `<rol>.jwqhziffqvjsfasgqqtv`. La conexión directa `db.<ref>.supabase.co` es solo IPv6.
* Credenciales: solo en `%USERPROFILE%\fri-local\fri-secrets.txt` (local), secretos de GitHub y variables de Render.
* El RLS está activo en todas las tablas sin políticas: la API REST pública de Supabase (`anon`) no puede leer nada.

## C. Producción gratuita: Supabase + Render + Vercel + GitHub Actions

> Pasos que requieren **su intervención** (crear cuentas, aceptar términos, copiar secretos). Ningún servicio de
> pago es necesario.

### 1. Supabase (base de datos)
1. Cree un proyecto (plan Free, región cercana, p. ej. `us-east-1`).
2. *Project Settings → Database → Connection string → Session pooler* (IPv4, compatible con GitHub Actions y
   Render). Use `postgresql+psycopg://...` como prefijo.
3. Opcional (recomendado): en el *SQL Editor* cree un rol de aplicación con menos privilegios que `postgres`
   y un rol `fri_bi` de solo lectura para Power BI (adapte `sql/00_roles_y_base.sql` sin `CREATE DATABASE`).
4. GitHub → *Actions → Migraciones de base de datos → Run workflow* (o local con `MIGRATION_DATABASE_URL`).
   La migración 0002 habilita RLS sin políticas en todas las tablas y revoca a `anon`/`authenticated`:
   los datos solo son accesibles por el backend.

### 2. GitHub
1. Cree el repositorio (público = minutos ilimitados; privado = 2 000 min/mes).
2. Cargue los secretos listados en `14_automatizaciones_y_alertas.md`.
3. Ejecute manualmente *ETL programado* con el grupo `todo` para la carga inicial.

### 3. Render (API)
1. *New → Blueprint* apuntando al repositorio (usa `render.yaml`) o *Web Service* Docker con
   `dockerfilePath: backend/Dockerfile` y contexto en la raíz.
2. Variables: `DATABASE_URL`, `CORS_ORIGINS` (= URL de Vercel), claves de APIs. `JWT_SECRET` se genera solo.
3. Cree el usuario: *Shell* de Render → `python -m app.cli create-user --username <usuario>`.
4. Limitación del plan gratuito: suspende el servicio a los 15 min sin tráfico; la primera visita tarda ~30-60 s.

### 4. Vercel (interfaz)
1. *Add New Project* → repositorio → **Root Directory: `frontend`**.
2. Variable `BACKEND_URL` = URL pública de Render (sin `/` final).
3. Despliegue. El navegador solo habla con Vercel; `/api/*` se reenvía a Render, por lo que la cookie de sesión
   es de primera parte (`Secure` + `HttpOnly`).

### Alternativas gratuitas evaluadas para el backend Python

| Opción | Pros | Contras |
|---|---|---|
| **Render Free** (elegida) | Docker, HTTPS, blueprint | Suspensión por inactividad |
| Koyeb Free | Sin suspensión agresiva | 1 servicio, recursos reducidos |
| Hugging Face Spaces (Docker) | Gratuito | Orientado a demos; espacio público por defecto |
| Google Cloud Run | Escala a cero, generoso | Requiere tarjeta de crédito para la cuenta |
| Fly.io | Buen rendimiento | Ya no ofrece plan gratuito para cuentas nuevas |
| Vercel Functions (Python) | Mismo proveedor que el frontend | Límite de tamaño/tiempo incompatible con scikit-learn/statsmodels |

## Verificación posterior al despliegue

* `GET https://<render>/api/health` → `{"status":"ok","env":"production"}`.
* Iniciar sesión en Vercel; **Monitoreo ETL** debe mostrar corridas recientes y la próxima ejecución.
* **Calidad de datos**: activos «al día».
