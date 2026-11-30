# 15 · Seguridad

| Amenaza / requisito | Control implementado | Dónde |
|---|---|---|
| Robo de contraseñas | `scrypt` (N=2¹⁴, r=8) con sal aleatoria; mínimo 10 caracteres; comparación en tiempo constante | `core/security.py` |
| Enumeración de usuarios | Mismo mensaje y mismo costo de cómputo (hash ficticio) para usuario inexistente | `routers/auth.py` |
| Fuerza bruta | Bloqueo 15 min tras 5 fallos + rate limit 10/min por IP en login + 240/min general | `routers/auth.py`, `main.py` |
| Robo de sesión por XSS | JWT en cookie **HttpOnly**, `SameSite=Lax`, `Secure` en producción | `routers/auth.py` |
| Sesiones persistentes y revocación | Expiración configurable (12 h); `token_version` invalida todas las sesiones (cambio de contraseña, «cerrar todas») | `deps.py` |
| CSRF | *Double submit cookie*: cookie `fri_csrf` + cabecera `X-CSRF-Token` obligatoria en POST/PUT/PATCH/DELETE | `main.py` |
| SQL Injection | Solo ORM / `text()` con parámetros enlazados; símbolos validados con expresión regular | todo el backend |
| XSS | React escapa todo el texto; `react-markdown` sin HTML crudo; enlaces externos con `rel="noopener noreferrer nofollow"` y URL filtradas a http(s) | frontend, `gdelt.py` |
| Clickjacking / sniffing | `X-Frame-Options: DENY`, CSP `frame-ancestors 'none'`, `nosniff`, `Referrer-Policy`, `Permissions-Policy` | `main.py`, `next.config.ts` |
| Inyección de fórmulas (CSV/Excel) | Celdas que empiezan con `= + - @` se prefijan con apóstrofo | `DataTable.tsx`, `exports.py` |
| XXE / billion laughs | `defusedxml` + rechazo de DTD | `banguat.py` |
| Path traversal | Documentos servidos por *slug* validado y ruta resuelta dentro de `docs/` | `routers/meta.py` |
| Redirección abierta | Login solo redirige a rutas internas (`/` y no `//`) | `login/page.tsx` |
| Tamaño de cuerpo | Límite de 2 MB por petición | `main.py` |
| Autorización | Roles `admin` / `analyst` / `viewer`; escrituras requieren admin/analyst; configuración y auditoría solo admin | `deps.py` |
| Registro público | Deshabilitado (403); usuarios por CLI | `routers/auth.py` |
| Mínimo privilegio en BD | `fri_owner` (DDL), `fri_app` (solo DML), `fri_bi` (solo SELECT en `bi`, lectura forzada) | `sql/00_roles_y_base.sql` |
| Supabase / PostgREST | RLS habilitado sin políticas (denegar todo) y privilegios revocados a `anon`/`authenticated` | migración `0002` |
| Secretos | Variables de entorno; `.env` en `.gitignore`; `.env.example` sin valores; JWT_SECRET rechaza valores de ejemplo | `config.py` |
| Auditoría | `audit_log`: login, cambios de configuración, ETL manual, altas/bajas, estados de alertas bancarias | `deps.audit` |
| ETL máquina-a-máquina | Token Bearer dedicado (`ETL_TRIGGER_TOKEN`), exento de CSRF por no usar cookies | `routers/etl.py` |
| Errores | Mensajes genéricos al cliente; detalle solo en registros del servidor; `/api/docs` deshabilitado en producción | `main.py` |

## Pruebas de seguridad automatizadas (`tests/test_api.py`)

Sesión requerida, cookie manipulada rechazada, bloqueo por intentos, mensaje idéntico para usuario inexistente,
registro deshabilitado, CSRF ausente/incorrecto → 403, revocación global de sesiones, rol *viewer* sin escritura,
cabeceras de seguridad, inyección SQL inerte, validación de entradas, XSS almacenado como texto, neutralización
de fórmulas en Excel, *path traversal* bloqueado, rate limit (429), token de disparo ETL obligatorio.

## Limitaciones conocidas

* El rate limiting es en memoria (una instancia). Con varias réplicas debe moverse a Redis/Upstash.
* La CSP del frontend permite `'unsafe-inline'` en scripts/estilos (requisito de la hidratación de Next.js sin
  *nonces*); se puede endurecer con *nonces* en un `proxy.ts`.
* No hay segundo factor (2FA); para uso personal se recomienda una contraseña larga y única.
