"""OAuth 2.0 login (BE-03). Flow and setup: docs/OAUTH.md."""

from typing import Annotated
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Cookie, Depends, HTTPException, status
from fastapi.responses import RedirectResponse

from app.core.config import Settings, get_settings
from app.core.deps import get_oauth_http_client, get_oauth_service
from app.schemas.auth import OAuthExchangeRequest, OAuthProviderInfo, TokenPair
from app.services.oauth import STATE_TTL_SECONDS, OAuthError, OAuthService

router = APIRouter(prefix="/auth/oauth", tags=["oauth"])

Service = Annotated[OAuthService, Depends(get_oauth_service)]
STATE_COOKIE = "oauth_state"
COOKIE_PATH = "/api/v1/auth/oauth"


def _frontend_redirect(settings: Settings, **params: str) -> RedirectResponse:
    url = f"{settings.frontend_url.rstrip('/')}{settings.oauth_frontend_callback_path}?{urlencode(params)}"
    response = RedirectResponse(url, status_code=status.HTTP_302_FOUND)
    response.delete_cookie(STATE_COOKIE, path=COOKIE_PATH)
    return response


@router.get("/providers", response_model=list[OAuthProviderInfo])
async def list_providers(service: Service):
    """Providers configured on this server. Show one login button per entry."""
    return [
        OAuthProviderInfo(name=p.name, label=p.label, login_url=f"/api/v1/auth/oauth/{p.name}/login")
        for p in service.providers().values()
    ]


@router.get(
    "/{provider}/login",
    status_code=status.HTTP_302_FOUND,
    response_class=RedirectResponse,
    responses={302: {"description": "Redirect to the provider"}, 404: {"description": "Provider not configured"}},
)
async def login(provider: str, service: Service, settings: Annotated[Settings, Depends(get_settings)]):
    """Start the login: the browser must navigate here (not fetch)."""
    try:
        url, state = await service.start(provider)
    except OAuthError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    response = RedirectResponse(url, status_code=status.HTTP_302_FOUND)
    response.set_cookie(
        STATE_COOKIE,
        state,
        max_age=STATE_TTL_SECONDS,
        path=COOKIE_PATH,
        httponly=True,
        samesite="lax",  # sent on the provider's top-level redirect back to us
        secure=settings.oauth_public_base_url.startswith("https://"),
    )
    return response


@router.get(
    "/{provider}/callback",
    status_code=status.HTTP_302_FOUND,
    response_class=RedirectResponse,
    responses={302: {"description": "Redirect to the frontend with `ticket` or `error`"}},
)
async def callback(
    provider: str,
    service: Service,
    settings: Annotated[Settings, Depends(get_settings)],
    http: Annotated[httpx.AsyncClient, Depends(get_oauth_http_client)],
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    oauth_state: Annotated[str | None, Cookie()] = None,
):
    """The provider sends the browser here. Always ends on the frontend callback page:
    `?ticket=...` on success, `?error=<code>` otherwise (see docs/OAUTH.md)."""
    if error:
        code_out = "access_denied" if error == "access_denied" else "provider_error"
        return _frontend_redirect(settings, error=code_out, provider=provider)
    try:
        ticket = await service.finish(provider, code, state, oauth_state, http)
    except OAuthError as exc:
        return _frontend_redirect(settings, error=exc.code, provider=provider)
    return _frontend_redirect(settings, ticket=ticket)


@router.post(
    "/exchange",
    response_model=TokenPair,
    responses={401: {"description": "Ticket invalid, expired or already used"}},
)
async def exchange(body: OAuthExchangeRequest, service: Service):
    """Trade the one-time ticket from the callback page for an access/refresh token pair."""
    try:
        return await service.exchange(body.ticket)
    except OAuthError as exc:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, str(exc), headers={"WWW-Authenticate": "Bearer"}
        ) from None
