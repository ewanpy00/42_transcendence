import asyncio
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from app.core.config import get_settings
from app.core.deps import get_oauth_http_client
from app.main import app


class FakeProviders:
    """Google, GitHub and 42 as one mock transport. `accounts[code]` is the
    profile behind an authorization code."""

    def __init__(self):
        self.accounts: dict[str, dict] = {}
        self.token_requests: list[dict] = []
        self.fail_with: int | None = None

    def add(self, code: str, **profile) -> str:
        self.accounts[code] = profile
        return code

    def handler(self, request: httpx.Request) -> httpx.Response:
        if self.fail_with:
            return httpx.Response(self.fail_with)
        url = str(request.url)
        if request.method == "POST":
            form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
            self.token_requests.append({"url": url, **form})
            if form["code"] not in self.accounts:
                # GitHub style: 200 with an error body.
                return httpx.Response(200, json={"error": "bad_verification_code"})
            return httpx.Response(200, json={"access_token": f"token-{form['code']}", "token_type": "bearer"})

        code = request.headers["Authorization"].removeprefix("Bearer token-")
        account = self.accounts[code]
        if url == "https://openidconnect.googleapis.com/v1/userinfo":
            return httpx.Response(200, json=account)
        if url == "https://api.github.com/user":
            return httpx.Response(200, json={k: v for k, v in account.items() if k != "emails"})
        if url == "https://api.github.com/user/emails":
            return httpx.Response(200, json=account.get("emails", []))
        if url == "https://api.intra.42.fr/v2/me":
            return httpx.Response(200, json=account)
        return httpx.Response(404)


@pytest.fixture
def providers(client):
    settings = get_settings().model_copy(
        update={
            "google_client_id": "google-id",
            "google_client_secret": "google-secret",
            "github_client_id": "github-id",
            "github_client_secret": "github-secret",
            "fortytwo_client_id": "42-id",
            "fortytwo_client_secret": "42-secret",
            "frontend_url": "https://app.example",
            # The test client talks plain HTTP, so the state cookie must not be Secure.
            "oauth_redirect_base_url": "http://testserver",
        }
    )
    fake = FakeProviders()

    async def http_client():
        async with httpx.AsyncClient(transport=httpx.MockTransport(fake.handler)) as http:
            yield http

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_oauth_http_client] = http_client
    return fake


def start(client, provider):
    r = client.get(f"/api/v1/auth/oauth/{provider}/login", follow_redirects=False)
    assert r.status_code == 302, r.text
    return r, parse_qs(urlsplit(r.headers["location"]).query)


def callback(client, provider, **params):
    r = client.get(f"/api/v1/auth/oauth/{provider}/callback", params=params, follow_redirects=False)
    assert r.status_code == 302, r.text
    location = urlsplit(r.headers["location"])
    assert f"{location.scheme}://{location.netloc}{location.path}" == "https://app.example/oauth/callback"
    return {k: v[0] for k, v in parse_qs(location.query).items()}


def oauth_login(client, provider, code):
    """Full browser round trip; returns the frontend callback query."""
    _, query = start(client, provider)
    return callback(client, provider, code=code, state=query["state"][0])


def exchange(client, ticket):
    return client.post("/api/v1/auth/oauth/exchange", json={"ticket": ticket})


def me(client, tokens):
    return client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}).json()


def google(sub="g-1", email="alice@gmail.com", verified=True, given_name="Alice"):
    return {"sub": sub, "email": email, "email_verified": verified, "given_name": given_name}


def github(id_=101, login="alice-gh", emails=None):
    if emails is None:
        emails = [{"email": "alice@example.com", "primary": True, "verified": True}]
    return {"id": id_, "login": login, "email": None, "emails": emails}


def test_providers_lists_only_configured(client, providers):
    settings = app.dependency_overrides[get_settings]()
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(update={"fortytwo_client_secret": ""})

    r = client.get("/api/v1/auth/oauth/providers")

    assert r.status_code == 200
    assert r.json() == [
        {"name": "google", "label": "Google", "login_url": "/api/v1/auth/oauth/google/login"},
        {"name": "github", "label": "GitHub", "login_url": "/api/v1/auth/oauth/github/login"},
    ]


def test_no_providers_without_credentials(client):
    assert client.get("/api/v1/auth/oauth/providers").json() == []
    assert client.get("/api/v1/auth/oauth/google/login", follow_redirects=False).status_code == 404


def test_login_redirects_to_provider_with_state_cookie(client, providers):
    r, query = start(client, "google")

    assert r.headers["location"].startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert query["client_id"] == ["google-id"]
    assert query["redirect_uri"] == ["http://testserver/api/v1/auth/oauth/google/callback"]
    assert query["response_type"] == ["code"]
    assert query["scope"] == ["openid email profile"]
    assert query["code_challenge_method"] == ["S256"]
    cookie = r.headers["set-cookie"]
    assert f"oauth_state={query['state'][0]}" in cookie
    assert "HttpOnly" in cookie and "Path=/api/v1/auth/oauth" in cookie and "samesite=lax" in cookie.lower()


def test_unknown_provider(client, providers):
    r = client.get("/api/v1/auth/oauth/facebook/login", follow_redirects=False)

    assert r.status_code == 404
    assert r.json()["error"]["message"] == "OAuth provider 'facebook' is not available"


def test_first_login_creates_user(client, providers):
    code = providers.add("c1", **google())

    result = oauth_login(client, "google", code)
    tokens = exchange(client, result["ticket"]).json()

    user = me(client, tokens)
    assert user["email"] == "alice@gmail.com"
    assert user["username"] == "Alice"
    # Code exchanged server-side with the secret and the PKCE verifier.
    request = providers.token_requests[-1]
    assert request["client_secret"] == "google-secret"
    assert request["redirect_uri"] == "http://testserver/api/v1/auth/oauth/google/callback"
    assert len(request["code_verifier"]) >= 43
    # An OAuth-only account has no password.
    r = client.post("/api/v1/auth/login", json={"email": "alice@gmail.com", "password": "anything"})
    assert r.status_code == 401


def test_second_login_returns_same_user(client, providers):
    providers.add("c1", **google())
    providers.add("c2", **google(email="renamed@gmail.com"))

    first = me(client, exchange(client, oauth_login(client, "google", "c1")["ticket"]).json())
    # Matched by the provider's user id, even if the email changed there.
    second = me(client, exchange(client, oauth_login(client, "google", "c2")["ticket"]).json())

    assert second["id"] == first["id"]
    assert second["email"] == "alice@gmail.com"


def test_existing_account_is_linked_by_email(client, providers):
    client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "username": "alice", "password": "s3cret-pass"},
    )
    providers.add("gh", **github(emails=[{"email": "Alice@Example.com", "primary": True, "verified": True}]))
    providers.add("ft", id=42, login="alogin", email="alice@example.com")

    via_github = me(client, exchange(client, oauth_login(client, "github", "gh")["ticket"]).json())
    via_42 = me(client, exchange(client, oauth_login(client, "42", "ft")["ticket"]).json())

    assert via_github["username"] == "alice"
    assert via_github["id"] == via_42["id"]
    # The password keeps working after linking.
    r = client.post("/api/v1/auth/login", json={"email": "alice@example.com", "password": "s3cret-pass"})
    assert r.status_code == 200


def test_github_uses_verified_email(client, providers):
    emails = [
        {"email": "unverified@example.com", "primary": True, "verified": False},
        {"email": "verified@example.com", "primary": False, "verified": True},
    ]
    providers.add("gh", **github(emails=emails))

    user = me(client, exchange(client, oauth_login(client, "github", "gh")["ticket"]).json())

    assert user["email"] == "verified@example.com"
    assert user["username"] == "alice_gh"


@pytest.mark.parametrize(
    ("provider", "profile"),
    [
        ("github", github(emails=[{"email": "a@example.com", "primary": True, "verified": False}])),
        ("google", google(verified=False)),
    ],
)
def test_unverified_email_is_refused(client, providers, provider, profile):
    client.post("/api/v1/auth/register", json={"email": "a@example.com", "username": "a_user", "password": "s3cret-pass"})
    providers.add("c", **profile)

    assert oauth_login(client, provider, "c") == {"error": "email_unverified", "provider": provider}


def test_username_collision_gets_suffix(client, providers):
    client.post("/api/v1/auth/register", json={"email": "x@example.com", "username": "Alice", "password": "s3cret-pass"})
    providers.add("c1", **google())

    user = me(client, exchange(client, oauth_login(client, "google", "c1")["ticket"]).json())

    assert user["username"] == "Alice_2"


def test_state_must_match_browser_cookie(client, providers):
    providers.add("c1", **google())
    _, query = start(client, "google")
    client.cookies.clear()

    assert callback(client, "google", code="c1", state=query["state"][0]) == {
        "error": "invalid_state",
        "provider": "google",
    }


def test_state_is_single_use_and_bound_to_provider(client, providers):
    providers.add("c1", **google())
    _, query = start(client, "google")
    state = query["state"][0]

    client.cookies.set("oauth_state", state, path="/api/v1/auth/oauth")
    assert callback(client, "github", code="c1", state=state)["error"] == "invalid_state"
    client.cookies.set("oauth_state", state, path="/api/v1/auth/oauth")
    assert callback(client, "google", code="c1", state=state)["error"] == "invalid_state"


def test_callback_clears_state_cookie(client, providers):
    providers.add("c1", **google())
    _, query = start(client, "google")

    r = client.get(
        "/api/v1/auth/oauth/google/callback",
        params={"code": "c1", "state": query["state"][0]},
        follow_redirects=False,
    )

    assert 'oauth_state=""' in r.headers["set-cookie"] and "Max-Age=0" in r.headers["set-cookie"]


def test_user_cancels_at_provider(client, providers):
    start(client, "github")

    assert callback(client, "github", error="access_denied") == {"error": "access_denied", "provider": "github"}


def test_bad_code_and_provider_outage(client, providers):
    assert oauth_login(client, "github", "unknown-code")["error"] == "provider_error"

    providers.add("c1", **google())
    providers.fail_with = 503
    assert oauth_login(client, "google", "c1")["error"] == "provider_error"


def test_ticket_is_single_use_and_short_lived(client, providers, redis):
    providers.add("c1", **google())
    ticket = oauth_login(client, "google", "c1")["ticket"]

    async def ttl():
        return await redis.ttl(f"oauth:ticket:{ticket}")

    assert 0 < asyncio.run(ttl()) <= 60
    assert exchange(client, ticket).status_code == 200
    r = exchange(client, ticket)
    assert r.status_code == 401
    assert r.json()["error"]["message"] == "Login ticket is invalid, expired or already used"
    assert exchange(client, "made-up").status_code == 401


def test_oauth_tokens_work_with_refresh_and_websocket(client, providers):
    providers.add("c1", **google())
    tokens = exchange(client, oauth_login(client, "google", "c1")["ticket"]).json()

    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "auth", "data": {"token": refreshed.json()["access_token"]}})
        assert ws.receive_json()["type"] == "auth.ok"


def test_oauth_endpoints_in_openapi(client):
    paths = client.get("/api/openapi.json").json()["paths"]

    for path in ("providers", "{provider}/login", "{provider}/callback", "exchange"):
        assert f"/api/v1/auth/oauth/{path}" in paths
