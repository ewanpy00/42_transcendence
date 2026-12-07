import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1 import api_router
from app.api.v1.health import router as health_router
from app.core.config import get_settings
from app.services.profile import ProfileIncompleteError
from app.ws import chat as _ws_chat  # noqa: F401  (registers WS handlers)
from app.ws import matchmaking as _ws_matchmaking  # noqa: F401
from app.ws.endpoint import router as ws_router

logger = logging.getLogger("app")
settings = get_settings()

if len(settings.secret_key) < 32:
    # Fail at startup instead of answering 500 on the first login.
    raise RuntimeError("SECRET_KEY must be set and at least 32 characters long (openssl rand -hex 32)")

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    debug=settings.debug,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _error(status: int, code: str, message: str, details=None, headers=None) -> JSONResponse:
    body = {"error": {"code": code, "message": message}}
    if details is not None:
        body["error"]["details"] = details
    return JSONResponse(status_code=status, content=body, headers=headers)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(_: Request, exc: StarletteHTTPException):
    return _error(exc.status_code, "http_error", str(exc.detail), headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_: Request, exc: RequestValidationError):
    return _error(422, "validation_error", "Invalid request", jsonable_encoder(exc.errors()))


@app.exception_handler(ProfileIncompleteError)
async def profile_incomplete_handler(_: Request, exc: ProfileIncompleteError):
    details = [{"loc": ["profile", name], "msg": "Required before matchmaking", "type": "missing"} for name in exc.missing]
    return _error(403, exc.code, str(exc), details)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, exc: Exception):
    logger.exception("Unhandled error", exc_info=exc)
    return _error(500, "internal_error", "Internal server error")


# /health for container/nginx probes, /api/v1/health for API clients.
app.include_router(health_router)
app.include_router(api_router)
app.include_router(ws_router)
