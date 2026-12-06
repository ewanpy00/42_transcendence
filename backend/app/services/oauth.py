"""OAuth 2.0 login with Google, GitHub and 42 (authorization code flow).

Flow (docs/OAUTH.md):
1. `GET /auth/oauth/{provider}/login` stores a random `state` in Redis and in
   a cookie, then redirects to the provider.
2. The provider redirects back to `/auth/oauth/{provider}/callback?code&state`.
   The backend checks `state`, trades `code` for the provider's access token,
   reads the profile, finds or creates the user and stores a one-time ticket.
3. The browser lands on the frontend with `?ticket=...`; the frontend trades it
   for our JWT pair at `POST /auth/oauth/exchange`. Tokens never appear in a URL.
"""

import base64
import hashlib
import json
import logging
import re
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from typing import Protocol
from urllib.parse import urlencode

import httpx
from redis.asyncio import Redis

from app.core.config import Settings
from app.schemas.auth import TokenPair
from app.services.auth import AuthService, UserRecord, UserRepository

logger = logging.getLogger("app.oauth")

STATE_TTL_SECONDS = 600
TICKET_TTL_SECONDS = 60


class OAuthError(Exception):
    """Login could not complete. `code` is passed to the frontend as `?error=`."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


@dataclass(frozen=True)
class OAuthProfile:
    subject: str  # the provider's stable user id
    email: str | None
    email_verified: bool
    username_hint: str | None


ProfileFetcher = Callable[[httpx.AsyncClient, str], Awaitable[OAuthProfile]]


@dataclass(frozen=True)
class OAuthProvider:
    name: str
    label: str
    authorize_url: str
    token_url: str
    scope: str
    fetch_profile: ProfileFetcher
    client_id: str = ""
    client_secret: str = ""
    use_pkce: bool = False
    extra_params: dict[str, str] = field(default_factory=dict)


async def _get_json(http: httpx.AsyncClient, url: str, token: str, **headers: str):
    response = await http.get(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json", **headers})
    response.raise_for_status()
    return response.json()


async def _google_profile(http: httpx.AsyncClient, token: str) -> OAuthProfile:
    data = await _get_json(http, "https://openidconnect.googleapis.com/v1/userinfo", token)
    email = data.get("email")
    return OAuthProfile(
        subject=str(data["sub"]),
        email=email,
        email_verified=data.get("email_verified") is True,
        username_hint=data.get("given_name") or (email.split("@")[0] if email else None),
    )


async def _github_profile(http: httpx.AsyncClient, token: str) -> OAuthProfile:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    user = await _get_json(http, "https://api.github.com/user", token, **headers)
    # The public profile email may be hidden or unverified; /user/emails says which is verified.
    emails = await _get_json(http, "https://api.github.com/user/emails", token, **headers)
    verified = [e for e in emails if e.get("verified")]
    primary = next((e for e in verified if e.get("primary")), verified[0] if verified else None)
    return OAuthProfile(
        subject=str(user["id"]),
        email=primary["email"] if primary else None,
        email_verified=primary is not None,
        username_hint=user.get("login"),
    )


async def _fortytwo_profile(http: httpx.AsyncClient, token: str) -> OAuthProfile:
    data = await _get_json(http, "https://api.intra.42.fr/v2/me", token)
    return OAuthProfile(
        subject=str(data["id"]),
        email=data.get("email"),
        # 42 intra addresses are issued by the school, so they belong to the student.
        email_verified=bool(data.get("email")),
        username_hint=data.get("login"),
    )


PROVIDERS: dict[str, OAuthProvider] = {
    "google": OAuthProvider(
        name="google",
        label="Google",
        authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
        token_url="https://oauth2.googleapis.com/token",
        scope="openid email profile",
        fetch_profile=_google_profile,
        use_pkce=True,
        extra_params={"prompt": "select_account"},
    ),
    "github": OAuthProvider(
        name="github",
        label="GitHub",
        authorize_url="https://github.com/login/oauth/authorize",
        token_url="https://github.com/login/oauth/access_token",
        scope="read:user user:email",
        fetch_profile=_github_profile,
    ),
    "42": OAuthProvider(
        name="42",
        label="42",
        authorize_url="https://api.intra.42.fr/oauth/authorize",
        token_url="https://api.intra.42.fr/oauth/token",
        scope="public",
        fetch_profile=_fortytwo_profile,
    ),
}

# Settings prefix per provider ("42" is not a valid env var prefix).
_SETTINGS_PREFIX = {"google": "google", "github": "github", "42": "fortytwo"}


def configured_providers(settings: Settings) -> dict[str, OAuthProvider]:
    """Providers whose client id and secret are set, with those filled in."""
    result = {}
    for name, provider in PROVIDERS.items():
        prefix = _SETTINGS_PREFIX[name]
        client_id = getattr(settings, f"{prefix}_client_id")
        client_secret = getattr(settings, f"{prefix}_client_secret")
        if client_id and client_secret:
            result[name] = replace(provider, client_id=client_id, client_secret=client_secret)
    return result


def callback_url(settings: Settings, provider: str) -> str:
    """Must be registered as the redirect URI in the provider's app settings."""
    return f"{settings.oauth_public_base_url}/api/v1/auth/oauth/{provider}/callback"


class OAuthIdentityRepository(Protocol):
    """Which local user a provider account belongs to: (provider, subject) -> user id."""

    async def get_user_id(self, provider: str, subject: str) -> int | None: ...
    async def link(self, provider: str, subject: str, user_id: int) -> None: ...


class InMemoryOAuthIdentityRepository:
    """Temporary store until an `oauth_accounts` table exists (DB-02, #10)."""

    def __init__(self) -> None:
        self._links: dict[tuple[str, str], int] = {}

    async def get_user_id(self, provider: str, subject: str) -> int | None:
        return self._links.get((provider, subject))

    async def link(self, provider: str, subject: str, user_id: int) -> None:
        self._links[(provider, subject)] = user_id


def _pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _username_base(hint: str | None) -> str:
    base = re.sub(r"[^A-Za-z0-9_]+", "_", hint or "").strip("_")[:24]
    if len(base) < 3:
        base = f"{base}_user" if base else "user"
    return base


class OAuthService:
    STATE_PREFIX = "oauth:state:"
    TICKET_PREFIX = "oauth:ticket:"

    def __init__(
        self,
        settings: Settings,
        users: UserRepository,
        identities: OAuthIdentityRepository,
        auth: AuthService,
        redis: Redis,
    ):
        self._settings = settings
        self._users = users
        self._identities = identities
        self._auth = auth
        self._redis = redis

    def providers(self) -> dict[str, OAuthProvider]:
        return configured_providers(self._settings)

    def get_provider(self, name: str) -> OAuthProvider:
        provider = self.providers().get(name)
        if provider is None:
            raise OAuthError("unknown_provider", f"OAuth provider '{name}' is not available")
        return provider

    async def start(self, name: str) -> tuple[str, str]:
        """Return the provider's authorize URL and the `state` bound to this attempt."""
        provider = self.get_provider(name)
        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(48) if provider.use_pkce else None
        await self._redis.set(
            self.STATE_PREFIX + state,
            json.dumps({"provider": name, "verifier": verifier}),
            ex=STATE_TTL_SECONDS,
        )
        params = {
            "client_id": provider.client_id,
            "redirect_uri": callback_url(self._settings, name),
            "response_type": "code",
            "scope": provider.scope,
            "state": state,
            **provider.extra_params,
        }
        if verifier:
            params |= {"code_challenge": _pkce_challenge(verifier), "code_challenge_method": "S256"}
        return f"{provider.authorize_url}?{urlencode(params)}", state

    async def finish(
        self,
        name: str,
        code: str | None,
        state: str | None,
        browser_state: str | None,
        http: httpx.AsyncClient,
    ) -> str:
        """Handle the provider's callback; return a one-time ticket for `exchange`."""
        provider = self.get_provider(name)
        # The state must be the one this browser started with (login CSRF) and unused.
        if not state or not browser_state or not secrets.compare_digest(state, browser_state):
            raise OAuthError("invalid_state", "OAuth state is missing or does not match this browser")
        raw = await self._redis.getdel(self.STATE_PREFIX + state)
        saved = json.loads(raw) if raw else None
        if saved is None or saved["provider"] != name:
            raise OAuthError("invalid_state", "OAuth state is unknown, expired or already used")
        if not code:
            raise OAuthError("invalid_request", "Provider did not return a code")

        try:
            access_token = await self._exchange_code(provider, code, saved["verifier"], http)
            profile = await provider.fetch_profile(http, access_token)
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            logger.warning("OAuth with %s failed: %r", name, exc)
            raise OAuthError("provider_error", f"Could not complete login with {provider.label}") from exc

        user = await self._resolve_user(name, profile)
        ticket = secrets.token_urlsafe(32)
        await self._redis.set(self.TICKET_PREFIX + ticket, str(user.id), ex=TICKET_TTL_SECONDS)
        return ticket

    async def exchange(self, ticket: str) -> TokenPair:
        user_id = await self._redis.getdel(self.TICKET_PREFIX + ticket)
        user = await self._users.get_by_id(int(user_id)) if user_id else None
        if user is None:
            raise OAuthError("invalid_ticket", "Login ticket is invalid, expired or already used")
        return await self._auth.issue_tokens(user)

    async def _exchange_code(
        self, provider: OAuthProvider, code: str, verifier: str | None, http: httpx.AsyncClient
    ) -> str:
        data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": callback_url(self._settings, provider.name),
            "client_id": provider.client_id,
            "client_secret": provider.client_secret,
        }
        if verifier:
            data["code_verifier"] = verifier
        response = await http.post(provider.token_url, data=data, headers={"Accept": "application/json"})
        response.raise_for_status()
        # GitHub answers 200 with {"error": ...} for a bad code.
        token = response.json().get("access_token")
        if not isinstance(token, str) or not token:
            raise ValueError(f"no access_token in token response from {provider.name}")
        return token

    async def _resolve_user(self, provider: str, profile: OAuthProfile) -> UserRecord:
        """Known provider account -> its user; else link by verified email; else create a user."""
        user_id = await self._identities.get_user_id(provider, profile.subject)
        if user_id is not None:
            user = await self._users.get_by_id(user_id)
            if user is not None:
                return user

        if not profile.email or not profile.email_verified:
            raise OAuthError(
                "email_unverified",
                "The provider did not share a verified email address, so the account cannot be created or linked",
            )
        email = profile.email.lower()
        user = await self._users.get_by_email(email)
        if user is None:
            username = await self._free_username(profile.username_hint or email.split("@")[0])
            user = await self._users.create(email, username, None)
            logger.info("Created user %s from %s login", user.id, provider)
        else:
            logger.info("Linked %s account to existing user %s by email", provider, user.id)
        await self._identities.link(provider, profile.subject, user.id)
        return user

    async def _free_username(self, hint: str) -> str:
        base = _username_base(hint)
        candidates = [base, *(f"{base}_{n}" for n in range(2, 100))]
        for candidate in candidates:
            if await self._users.get_by_username(candidate) is None:
                return candidate
        return f"{base}_{secrets.token_hex(3)}"
