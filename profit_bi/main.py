from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import settings
from .database import Base, engine
from .dependencies import LoginRequired
from .routers import auth, dashboard, share
from .services.etl import cleanup_expired_uploads
from .templating import base_context, templates

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent


def _create_tables_with_retry(attempts: int = 10, delay: float = 2.0) -> None:
    for attempt in range(1, attempts + 1):
        try:
            Base.metadata.create_all(bind=engine)
            logger.info("Tabelas verificadas/criadas com sucesso.")
            return
        except Exception as exc:
            if attempt == attempts:
                raise
            logger.warning(
                "Banco indisponível (tentativa %s/%s): %s", attempt, attempts, exc
            )
            time.sleep(delay)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.auto_create_tables:
        _create_tables_with_retry()
    cleanup_expired_uploads()
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    docs_url=None,
    redoc_url=None,
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=1000)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(share.router)


CSP = (
    "default-src 'self'; "
    "base-uri 'self'; "
    "object-src 'none'; "
    "frame-ancestors 'none'; "
    "form-action 'self'; "
    "img-src 'self' data:; "
    "font-src 'self' https://fonts.gstatic.com; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
    "script-src 'self' 'unsafe-inline' 'unsafe-eval' "
    "https://cdn.jsdelivr.net https://unpkg.com https://cdn.plot.ly; "
    "connect-src 'self' https://cdn.jsdelivr.net https://unpkg.com https://cdn.plot.ly;"
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Content-Security-Policy", CSP)

    if settings.is_production:
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains",
        )

    path = request.url.path
    if path.startswith("/share/"):
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        response.headers["Cache-Control"] = "private, no-store"
    elif path.startswith("/dashboard/"):
        response.headers["Cache-Control"] = "private, no-store"
    return response


@app.get("/")
def landing_page(request: Request):
    return templates.TemplateResponse(request, "landing.html", base_context(request, None))


@app.get("/terms")
def terms_page(request: Request):
    return templates.TemplateResponse(request, "legal/terms.html", base_context(request, None))


@app.get("/privacy")
def privacy_page(request: Request):
    return templates.TemplateResponse(request, "legal/privacy.html", base_context(request, None))


@app.get("/healthz")
@app.get("/health")
def healthz():
    return JSONResponse({"status": "ok", "app": settings.app_name})


@app.exception_handler(LoginRequired)
async def login_required_handler(request: Request, exc: LoginRequired):
    return RedirectResponse("/login", status_code=303)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404:
        return templates.TemplateResponse(
            request,
            "errors/404.html",
            base_context(request, None),
            status_code=404,
        )
    if exc.status_code == 403:
        return templates.TemplateResponse(
            request,
            "errors/403.html",
            base_context(request, None, detail=exc.detail),
            status_code=403,
        )
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return templates.TemplateResponse(
        request,
        "errors/400.html",
        base_context(request, None, detail="Dados inválidos. Verifique o formulário e tente novamente."),
        status_code=400,
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Erro não tratado em %s", request.url.path)
    return templates.TemplateResponse(
        request,
        "errors/500.html",
        base_context(request, None),
        status_code=500,
    )
