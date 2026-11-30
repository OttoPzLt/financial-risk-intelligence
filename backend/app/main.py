"""Aplicacion FastAPI: middlewares de seguridad y registro de routers."""

from __future__ import annotations

import logging
import time

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app.api.deps import client_ip
from app.core.config import get_settings
from app.core.ratelimit import limiter
from app.core.security import constant_time_equals

log = logging.getLogger("fri.api")
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
CSRF_EXEMPT = {"/api/etl/trigger"}  # autenticado con token Bearer de maquina (no cookies)
MAX_BODY = 2_000_000


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title="Financial Risk Intelligence API",
        version="1.0.0",
        description="API de analisis financiero, riesgo y monitoreo bancario sintetico. Uso personal/educativo.",
        docs_url=None if s.is_production else "/api/docs",
        openapi_url=None if s.is_production else "/api/openapi.json",
        redoc_url=None,
    )
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origin_list, allow_credentials=True,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                       allow_headers=["Content-Type", "X-CSRF-Token", "Authorization"])

    @app.middleware("http")
    async def security(request: Request, call_next):
        t0 = time.perf_counter()
        path = request.url.path
        # 1) Limite de tamanio del cuerpo
        cl = request.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > MAX_BODY:
            return JSONResponse({"detail": "Cuerpo de la peticion demasiado grande"}, status_code=413)
        # 2) Rate limiting general por IP
        ok, retry = limiter.allow(f"api:{client_ip(request)}", s.rate_limit_per_minute, 60)
        if not ok:
            return JSONResponse({"detail": "Limite de solicitudes excedido"}, status_code=429,
                                headers={"Retry-After": str(int(retry) + 1)})
        # 3) CSRF (double submit) en metodos que modifican estado
        if request.method in UNSAFE and path.startswith("/api/") and path not in CSRF_EXEMPT:
            if not constant_time_equals(request.cookies.get(s.csrf_cookie_name), request.headers.get("x-csrf-token")):
                return JSONResponse({"detail": "Token CSRF ausente o invalido"}, status_code=403)
        response = await call_next(request)
        # 4) Cabeceras de seguridad
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        if s.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if path.startswith("/api/") and request.method == "GET" and "cache-control" not in response.headers:
            response.headers["Cache-Control"] = "private, max-age=30"
        response.headers["Server-Timing"] = f"app;dur={(time.perf_counter() - t0) * 1000:.1f}"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        errs = [{"campo": ".".join(str(x) for x in e["loc"][1:]), "error": e["msg"]} for e in exc.errors()]
        return JSONResponse({"detail": "Datos de entrada invalidos", "errores": errs}, status_code=422)

    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError):
        return JSONResponse({"detail": str(exc)[:300]}, status_code=422)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("Error no controlado en %s", request.url.path)
        return JSONResponse({"detail": "Error interno. Revise los registros del servidor."}, status_code=500)

    from app.api.routers import (
        alerts,
        analysis,
        auth,
        backtest,
        banking,
        etl,
        exports,
        markets,
        meta,
        portfolio,
        risk,
        signals,
    )

    for r in (auth, markets, analysis, signals, backtest, portfolio, risk, alerts, etl, banking, exports, meta):
        app.include_router(r.router)
    app.include_router(portfolio.paper)
    app.include_router(etl.quality)

    @app.get("/api/health", tags=["meta"])
    def health() -> dict:
        from sqlalchemy import text

        from app.db.session import SessionLocal

        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
            return {"status": "ok", "env": s.fri_env}
        finally:
            db.close()

    return app


app = create_app()
