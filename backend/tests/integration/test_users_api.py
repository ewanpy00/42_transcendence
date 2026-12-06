from datetime import date

import pytest

from app.core.deps import MatchmakingUser
from app.main import app
from app.services.profile import age_on, today

COMPLETE_PROFILE = {"role": "student", "birth_date": "2000-05-17", "gender": "female", "language": "fr"}


def signup(client, username="alice"):
    email = f"{username}@example.com"
    client.post("/api/v1/auth/register", json={"email": email, "username": username, "password": "s3cret-pass"})
    tokens = client.post("/api/v1/auth/login", json={"email": email, "password": "s3cret-pass"}).json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def years_ago(years: int, days_later: int = 0) -> str:
    """Birth date of someone who turns `years` today (shifted by `days_later`)."""
    now = today()
    day = 28 if (now.month, now.day) == (2, 29) else now.day
    born = date(now.year - years, now.month, day)
    return date.fromordinal(born.toordinal() + days_later).isoformat()


def error_fields(response):
    return {tuple(e["loc"]): e["msg"] for e in response.json()["error"]["details"]}


def test_new_user_has_empty_incomplete_profile(client):
    headers = signup(client)

    r = client.get("/api/v1/users/me", headers=headers)

    assert r.status_code == 200
    body = r.json()
    assert body["username"] == "alice"
    assert body["email"] == "alice@example.com"
    for name in ("role", "birth_date", "age", "gender", "language", "bio"):
        assert body[name] is None
    assert body["profile_complete"] is False
    assert body["missing_fields"] == ["role", "birth_date", "gender", "language"]


def test_profile_endpoints_require_auth(client):
    assert client.get("/api/v1/users/me").status_code == 401
    assert client.patch("/api/v1/users/me", json={"role": "teacher"}).status_code == 401
    assert client.get("/api/v1/users/1").status_code == 401


def test_patch_fills_in_profile(client):
    headers = signup(client)

    r = client.patch("/api/v1/users/me", headers=headers, json={**COMPLETE_PROFILE, "bio": "  Bonjour!  "})

    assert r.status_code == 200
    body = r.json()
    assert body["role"] == "student"
    assert body["birth_date"] == "2000-05-17"
    assert body["age"] == age_on(date(2000, 5, 17), today())
    assert body["language"] == "fr"
    assert body["bio"] == "Bonjour!"
    assert body["profile_complete"] is True
    assert body["missing_fields"] == []
    # Persisted, not just echoed.
    assert client.get("/api/v1/users/me", headers=headers).json() == body


def test_patch_is_partial(client):
    headers = signup(client)
    client.patch("/api/v1/users/me", headers=headers, json=COMPLETE_PROFILE)

    r = client.patch("/api/v1/users/me", headers=headers, json={"role": "teacher"})

    body = r.json()
    assert body["role"] == "teacher"
    assert body["gender"] == "female" and body["language"] == "fr"
    assert client.patch("/api/v1/users/me", headers=headers, json={}).json() == body


def test_language_is_normalized(client):
    headers = signup(client)

    r = client.patch("/api/v1/users/me", headers=headers, json={"language": " EN "})

    assert r.status_code == 200
    assert r.json()["language"] == "en"


def test_bio_can_be_cleared(client):
    headers = signup(client)
    client.patch("/api/v1/users/me", headers=headers, json={"bio": "hello"})

    assert client.patch("/api/v1/users/me", headers=headers, json={"bio": ""}).json()["bio"] is None
    client.patch("/api/v1/users/me", headers=headers, json={"bio": "hello"})
    assert client.patch("/api/v1/users/me", headers=headers, json={"bio": None}).json()["bio"] is None


@pytest.mark.parametrize(
    ("payload", "field", "message"),
    [
        ({"role": "admin"}, "role", "Input should be 'teacher' or 'student'"),
        ({"gender": "robot"}, "gender", "Input should be 'male', 'female' or 'other'"),
        ({"language": "xx"}, "language", "Unknown language code 'xx'"),
        ({"birth_date": "17/05/2000"}, "birth_date", "Input should be a valid date"),
        ({"birth_date": years_ago(-1)}, "birth_date", "Birth date cannot be in the future"),
        ({"birth_date": years_ago(13, days_later=1)}, "birth_date", "You must be at least 13 years old"),
        ({"birth_date": years_ago(121)}, "birth_date", "Age cannot be more than 120 years"),
        ({"bio": "x" * 501}, "bio", "String should have at most 500 characters"),
        ({"username": "a b"}, "username", "String should match pattern"),
        ({"role": None}, "role", "Input should be 'teacher' or 'student'"),
        ({"email": "new@example.com"}, "email", "Extra inputs are not permitted"),
    ],
)
def test_validation_errors_name_the_field(client, payload, field, message):
    headers = signup(client)

    r = client.patch("/api/v1/users/me", headers=headers, json=payload)

    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"
    errors = error_fields(r)
    assert list(errors) == [("body", field)]
    assert errors[("body", field)].startswith(message)


def test_minimum_age_boundary(client):
    headers = signup(client)

    r = client.patch("/api/v1/users/me", headers=headers, json={"birth_date": years_ago(13)})

    assert r.status_code == 200
    assert r.json()["age"] == 13


def test_all_invalid_fields_reported_at_once(client):
    headers = signup(client)

    r = client.patch("/api/v1/users/me", headers=headers, json={"role": "x", "gender": "y", "language": "zz"})

    assert set(error_fields(r)) == {("body", "role"), ("body", "gender"), ("body", "language")}


def test_invalid_patch_changes_nothing(client):
    headers = signup(client)

    client.patch("/api/v1/users/me", headers=headers, json={"role": "teacher", "gender": "robot"})

    assert client.get("/api/v1/users/me", headers=headers).json()["role"] is None


def test_username_change(client):
    headers = signup(client)
    signup(client, "bob")

    taken = client.patch("/api/v1/users/me", headers=headers, json={"username": "BOB"})
    assert taken.status_code == 409
    assert taken.json()["error"]["message"] == "Username is already taken"

    # Changing the case of one's own name is fine.
    assert client.patch("/api/v1/users/me", headers=headers, json={"username": "Alice"}).json()["username"] == "Alice"
    renamed = client.patch("/api/v1/users/me", headers=headers, json={"username": "alice_2"})
    assert renamed.json()["username"] == "alice_2"
    # Login is by email, so it keeps working after a rename.
    r = client.post("/api/v1/auth/login", json={"email": "alice@example.com", "password": "s3cret-pass"})
    assert r.status_code == 200


def test_public_profile_hides_private_fields(client):
    alice = signup(client)
    client.patch("/api/v1/users/me", headers=alice, json={**COMPLETE_PROFILE, "bio": "hi"})
    alice_id = client.get("/api/v1/users/me", headers=alice).json()["id"]
    bob = signup(client, "bob")

    r = client.get(f"/api/v1/users/{alice_id}", headers=bob)

    assert r.status_code == 200
    body = r.json()
    assert body["username"] == "alice"
    assert body["role"] == "student" and body["language"] == "fr" and body["bio"] == "hi"
    assert body["age"] == age_on(date(2000, 5, 17), today())
    for private in ("email", "birth_date", "hashed_password", "profile_complete", "missing_fields"):
        assert private not in body


def test_public_profile_unknown_user(client):
    headers = signup(client)

    r = client.get("/api/v1/users/999", headers=headers)

    assert r.status_code == 404
    assert r.json()["error"]["message"] == "User not found"


def test_languages_list(client):
    r = client.get("/api/v1/languages")

    assert r.status_code == 200
    languages = r.json()
    assert {"code": "fr", "name": "French"} in languages
    names = [lang["name"] for lang in languages]
    assert names == sorted(names)


@pytest.fixture
def matchmaking_route():
    """A stand-in for the BE-06 queue endpoint, guarded like the real one will be."""
    path = "/__test__/matchmaking"

    async def join(user: MatchmakingUser):
        return {"user_id": user.id}

    app.add_api_route(path, join, methods=["POST"])
    yield path
    app.router.routes[:] = [r for r in app.router.routes if getattr(r, "path", None) != path]


def test_matchmaking_requires_complete_profile(client, matchmaking_route):
    headers = signup(client)

    r = client.post(matchmaking_route, headers=headers)
    assert r.status_code == 403
    error = r.json()["error"]
    assert error["code"] == "profile_incomplete"
    assert error["message"] == "Complete your profile before matchmaking. Missing: role, birth_date, gender, language"
    assert [d["loc"][1] for d in error["details"]] == ["role", "birth_date", "gender", "language"]

    client.patch("/api/v1/users/me", headers=headers, json={k: v for k, v in COMPLETE_PROFILE.items() if k != "role"})
    r = client.post(matchmaking_route, headers=headers)
    assert r.status_code == 403
    assert r.json()["error"]["message"].endswith("Missing: role")

    client.patch("/api/v1/users/me", headers=headers, json={"role": "teacher"})
    assert client.post(matchmaking_route, headers=headers).status_code == 200


def test_profile_endpoints_in_openapi(client):
    paths = client.get("/api/openapi.json").json()["paths"]

    assert {"get", "patch"} <= set(paths["/api/v1/users/me"])
    assert "/api/v1/users/{user_id}" in paths
    assert "/api/v1/languages" in paths
