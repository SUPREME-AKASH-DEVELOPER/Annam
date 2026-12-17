"""Annam API.

AI powered food waste prediction, recovery and redistribution.
"""
from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app import __version__
from app.api.v1.router import api_router
from app.core.config import settings
from app.core.i18n import set_language
from app.core.ratelimit import LIMITED_PATHS, client_key
from app.db.base import Base
from app.db.session import engine
from app.models import *  # noqa: F401,F403  (registers every table)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
)
logger = logging.getLogger("annam")

DESCRIPTION = """
Annam predicts which food is about to be wasted, tries to sell it, then
gives it away, and only then sends what is left down the recovery cascade.

**Two sides, one API.** Food businesses manage stock and surplus. NGOs,
community kitchens and food banks work from a live donation feed.

**The cascade.** People, then animals, then compost, then biogas, and
landfill only as a logged last resort.

Sign in through `/api/v1/auth/login` and send the access token as
`Authorization: Bearer <token>`.
"""

@asynccontextmanager
async def lifespan(_: FastAPI):
    from app.services import scheduler
    on_startup()
    scheduler.start()
    try:
        yield
    finally:
        await scheduler.stop()


app = FastAPI(
    lifespan=lifespan,
    title="Annam API",
    description=DESCRIPTION,
    version=__version__,
    openapi_url=f"{settings.api_v1_prefix}/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
    contact={"name": "Annam"},
    license_info={"name": "MIT"},
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-Id", "X-Response-Time-Ms", "Content-Language"],
)


SECURITY_HEADERS = {
    # Stop a browser guessing a type and running a JSON body as script.
    "X-Content-Type-Options": "nosniff",
    # The API is never meant to be framed.
    "X-Frame-Options": "DENY",
    # Do not leak the dashboard path to third parties.
    "Referrer-Policy": "strict-origin-when-cross-origin",
    # Nothing here needs these, so they are switched off explicitly.
    "Permissions-Policy": "geolocation=(self), microphone=(), payment=()",
}


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    """Throttle only the endpoints an attacker would hammer."""
    limiter = LIMITED_PATHS.get(request.url.path)
    if limiter is not None and request.method == "POST":
        allowed, retry_after = limiter.check(client_key(request))
        if not allowed:
            limiter.prune()
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "detail": "Too many attempts. Please wait a moment and try again."
                },
                headers={"Retry-After": str(int(retry_after) + 1)},
            )
    return await call_next(request)


@app.middleware("http")
async def request_context(request: Request, call_next):
    """Tag every request, and pick the language for generated text.

    An explicit ?lang= wins over Accept-Language, which lets the front end
    switch language without touching the browser's own settings.
    """
    language = set_language(
        request.query_params.get("lang") or request.headers.get("Accept-Language")
    )
    request_id = request.headers.get("X-Request-Id") or uuid.uuid4().hex[:12]
    started = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - started) * 1000
    response.headers["X-Request-Id"] = request_id
    response.headers["Content-Language"] = language
    for header, value in SECURITY_HEADERS.items():
        response.headers.setdefault(header, value)
    if settings.environment == "production":
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    response.headers["X-Response-Time-Ms"] = f"{elapsed_ms:.1f}"
    if elapsed_ms > 1500:
        logger.warning("Slow request %s %s took %.0f ms",
                       request.method, request.url.path, elapsed_ms)
    return response


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    """Readable validation errors, because shop staff see these too."""
    problems = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error.get("loc", [])
                            if part not in ("body", "query", "path"))
        problems.append({"field": location or "request",
                         "problem": str(error.get("msg", "is not valid"))
                         .removeprefix("Value error, ")})
    # A rule about the request as a whole (not one field) is already a
    # sentence written for people, so it becomes the message itself.
    whole = [p["problem"] for p in problems if p["field"] == "request"]
    detail = " ".join(whole) if whole else "Some of what you sent could not be accepted."
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": detail, "problems": problems},
    )


@app.exception_handler(IntegrityError)
async def integrity_handler(request: Request, exc: IntegrityError):
    logger.warning("Integrity error on %s: %s", request.url.path, exc)
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": "That conflicts with something already saved."},
    )


@app.exception_handler(SQLAlchemyError)
async def database_handler(request: Request, exc: SQLAlchemyError):
    logger.exception("Database error on %s", request.url.path)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "The database is not reachable right now."},
    )


INSECURE_DEFAULT_SECRET = "change-me-in-production-a-long-random-string"


def on_startup():
    # Refuse to serve production traffic with the shipped signing key. Every
    # session token is signed with it, so a known value is a full compromise.
    if settings.environment == "production":
        if settings.secret_key == INSECURE_DEFAULT_SECRET or len(settings.secret_key) < 32:
            raise RuntimeError(
                "SECRET_KEY is still the default or is shorter than 32 characters. "
                "Generate one with: python -c \"import secrets; "
                "print(secrets.token_urlsafe(48))\""
            )
        if any(origin in ("*", "") for origin in settings.cors_origins):
            raise RuntimeError("CORS_ORIGINS must list real origins in production.")
    # SQLite development runs create their schema automatically. A PostgreSQL
    # deployment uses the migration in scripts/, so nothing is created behind
    # an operator's back.
    if settings.is_sqlite:
        Base.metadata.create_all(bind=engine)
        _add_missing_sqlite_columns()
    logger.info("Annam %s started in %s mode", __version__, settings.environment)


def _add_missing_sqlite_columns() -> None:
    """create_all makes new tables but never new columns on old ones.

    A development database made before a column existed gets it added here,
    so nobody has to delete their data to pick up a small change.
    """
    from sqlalchemy import inspect, text

    wanted = {"users": {"avatar": "VARCHAR(32)"}}
    inspector = inspect(engine)
    with engine.begin() as connection:
        for table, columns in wanted.items():
            present = {column["name"] for column in inspector.get_columns(table)}
            for name, sql_type in columns.items():
                if name not in present:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}"))


@app.get("/", tags=["system"], summary="What this service is")
def root():
    return {
        "name": settings.app_name,
        "tagline": settings.app_tagline,
        "version": __version__,
        "docs": "/docs",
        "api": settings.api_v1_prefix,
    }


app.include_router(api_router, prefix=settings.api_v1_prefix)
