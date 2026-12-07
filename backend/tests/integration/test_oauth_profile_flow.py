"""BE-03 + BE-04 together: an account created through OAuth goes through the
same profile flow as a password account."""

import pytest

from app.core.deps import MatchmakingUser
from app.main import app
from tests.integration.test_oauth_api import exchange, google, oauth_login, providers  # noqa: F401

PROFILE = {"role": "teacher", "birth_date": "1990-01-02", "gender": "male", "language": "es"}


@pytest.fixture
def matchmaking_route():
    path = "/__test__/matchmaking-oauth"

    async def join(user: MatchmakingUser):
        return {"user_id": user.id}

    app.add_api_route(path, join, methods=["POST"])
    yield path
    app.router.routes[:] = [r for r in app.router.routes if getattr(r, "path", None) != path]


def auth(tokens):
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_oauth_user_completes_profile_and_is_visible_to_others(client, providers, matchmaking_route):  # noqa: F811
    providers.add("c1", **google(email="carol@gmail.com", given_name="Carol"))
    carol = auth(exchange(client, oauth_login(client, "google", "c1")["ticket"]).json())

    me = client.get("/api/v1/users/me", headers=carol).json()
    assert me["username"] == "Carol" and me["email"] == "carol@gmail.com"
    assert me["profile_complete"] is False
    assert client.post(matchmaking_route, headers=carol).status_code == 403

    r = client.patch("/api/v1/users/me", headers=carol, json={**PROFILE, "username": "carol_t"})
    assert r.status_code == 200 and r.json()["profile_complete"] is True
    assert client.post(matchmaking_route, headers=carol).json() == {"user_id": me["id"]}

    client.post("/api/v1/auth/register", json={"email": "dan@example.com", "username": "dan", "password": "s3cret-pass"})
    dan = auth(client.post("/api/v1/auth/login", json={"email": "dan@example.com", "password": "s3cret-pass"}).json())
    public = client.get(f"/api/v1/users/{me['id']}", headers=dan).json()
    assert public["username"] == "carol_t" and public["role"] == "teacher" and "email" not in public


def test_profile_survives_oauth_relogin_and_linking(client, providers):  # noqa: F811
    client.post("/api/v1/auth/register", json={"email": "erin@example.com", "username": "erin", "password": "s3cret-pass"})
    erin = auth(client.post("/api/v1/auth/login", json={"email": "erin@example.com", "password": "s3cret-pass"}).json())
    client.patch("/api/v1/users/me", headers=erin, json={**PROFILE, "bio": "hola"})
    providers.add("c1", **google(sub="g-erin", email="erin@example.com", given_name="Erin"))

    # Linked by email: same account, profile and username kept.
    linked = auth(exchange(client, oauth_login(client, "google", "c1")["ticket"]).json())
    me = client.get("/api/v1/users/me", headers=linked).json()
    assert me["username"] == "erin" and me["bio"] == "hola" and me["profile_complete"] is True

    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "auth", "data": {"token": linked["Authorization"].removeprefix("Bearer ")}})
        assert ws.receive_json()["type"] == "auth.ok"
