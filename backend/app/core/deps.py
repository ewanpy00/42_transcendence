"""Shared FastAPI dependencies."""

from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Annotated

import httpx
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis

from app.core.config import Settings, get_settings
from app.core.security import InvalidTokenError, decode_token
from app.services.auth import (
    AuthService,
    InMemoryUserRepository,
    RefreshTokenStore,
    UserRecord,
    UserRepository,
)
from app.services.oauth import (
    InMemoryOAuthIdentityRepository,
    OAuthIdentityRepository,
    OAuthService,
)

_bearer = HTTPBearer(auto_error=False)


@lru_cache
def get_redis() -> Redis:
    return Redis.from_url(get_settings().redis_url, decode_responses=True)


@lru_cache
def get_user_repository() -> UserRepository:
    # TODO(DB-02, #10): return the SQLAlchemy-backed repository.
    return InMemoryUserRepository()


def get_auth_service(
    users: Annotated[UserRepository, Depends(get_user_repository)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> AuthService:
    return AuthService(users, RefreshTokenStore(redis))


@lru_cache
def get_oauth_identity_repository() -> OAuthIdentityRepository:
    # TODO(DB-02, #10): return the SQLAlchemy-backed repository (oauth_accounts table).
    return InMemoryOAuthIdentityRepository()


def get_oauth_service(
    settings: Annotated[Settings, Depends(get_settings)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
    identities: Annotated[OAuthIdentityRepository, Depends(get_oauth_identity_repository)],
    auth: Annotated[AuthService, Depends(get_auth_service)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> OAuthService:
    return OAuthService(settings, users, identities, auth, redis)


async def get_oauth_http_client() -> AsyncIterator[httpx.AsyncClient]:
    """Client for calls to the OAuth providers; overridden in tests."""
    async with httpx.AsyncClient(timeout=get_settings().oauth_http_timeout_seconds) as client:
        yield client


def _unauthorized(message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=message,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
) -> UserRecord:
    if credentials is None:
        raise _unauthorized("Not authenticated")
    try:
        payload = decode_token(credentials.credentials, "access")
    except InvalidTokenError:
        raise _unauthorized("Invalid or expired access token") from None
    user = await users.get_by_id(int(payload.sub))
    if user is None:
        raise _unauthorized("User no longer exists")
    return user


CurrentUser = Annotated[UserRecord, Depends(get_current_user)]
