import asyncio
import json

import httpx
import pytest

from app.core.config import get_settings
from app.core.deps import get_realtime, get_redis, get_user_repository
from app.main import app
from app.services.realtime import build_realtime
from app.services.translation import DeepL, LibreTranslate, translator_from_settings
from tests.integration.test_chat_sessions import STUDENT, TEACHER, auth, match
from tests.integration.ws_helpers import connect, no_leftover_connections, signup

DICTIONARY = {
    ("Hola", "en"): ("Hello", "es"),
    ("Hola", "fr"): ("Bonjour", "es"),
    ("Hello", "en"): ("Hello", "en"),
}


class FakeLibreTranslate:
    def __init__(self):
        self.calls: list[dict] = []
        self.fail = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.calls.append(body)
        if self.fail:
            return httpx.Response(500, json={"error": "boom"})
        key = (body["q"], body["target"])
        if key not in DICTIONARY:
            return httpx.Response(400, json={"error": f"{body['target']} is not supported"})
        text, source = DICTIONARY[key]
        return httpx.Response(200, json={"translatedText": text, "detectedLanguage": {"language": source, "confidence": 90}})


@pytest.fixture(autouse=True)
def clean_sockets():
    no_leftover_connections()
    yield
    no_leftover_connections()


@pytest.fixture
def provider(client):
    fake = FakeLibreTranslate()
    http = httpx.AsyncClient(transport=httpx.MockTransport(fake.handler))
    translator = LibreTranslate(http, "http://translate.test")
    realtime = build_realtime(app.dependency_overrides[get_user_repository](), app.dependency_overrides[get_redis](), translator=translator)
    app.dependency_overrides[get_realtime] = lambda: realtime
    return fake


@pytest.fixture
def users(client):
    alice = signup(client, "alice", language="es", **STUDENT)
    bob = signup(client, "bob", language="en", **TEACHER)
    return {"alice": alice, "bob": bob}


def set_auto_translate(client, token, value):
    r = client.patch("/api/v1/users/me", headers=auth(token), json={"auto_translate": value})
    assert r.status_code == 200, r.text
    return r.json()


def test_profile_toggle(client):
    _, token = signup(client, "alice")

    assert client.get("/api/v1/users/me", headers=auth(token)).json()["auto_translate"] is False
    assert set_auto_translate(client, token, True)["auto_translate"] is True
    assert client.patch("/api/v1/users/me", headers=auth(token), json={"auto_translate": None}).status_code == 422
    other_id, _ = signup(client, "bob")
    assert "auto_translate" not in client.get(f"/api/v1/users/{other_id}", headers=auth(token)).json()


def test_incoming_messages_are_translated_when_enabled(client, users, provider):
    _, alice = users["alice"]
    _, bob = users["bob"]
    set_auto_translate(client, bob, True)

    with connect(client, alice) as a, connect(client, bob) as b:
        match(a, b)
        sent = a.request("chat.send", {"text": "Hola"})[0]["data"]

        original = b.recv("chat.message")["data"]
        assert original["text"] == "Hola" and original["translation"] is None
        translated = b.recv("chat.translation")["data"]
        assert translated == {
            "message_id": sent["id"],
            "session_id": sent["session_id"],
            "language": "en",
            "text": "Hello",
            "source_language": "es",
        }
        a.expect_nothing()  # the sender does not get a translation of their own text

    assert provider.calls == [{"q": "Hola", "source": "auto", "target": "en", "format": "text"}]


def test_no_translation_when_disabled(client, users, provider):
    with connect(client, users["alice"][1]) as a, connect(client, users["bob"][1]) as b:
        match(a, b)
        a.request("chat.send", {"text": "Hola"})
        b.recv("chat.message")
        b.expect_nothing()

    assert provider.calls == []


def test_translations_are_cached(client, users, provider):
    _, alice = users["alice"]
    _, bob = users["bob"]
    set_auto_translate(client, bob, True)

    with connect(client, alice) as a, connect(client, bob) as b:
        match(a, b)
        for _ in range(3):
            a.request("chat.send", {"text": "Hola"})
            b.recv("chat.message")
            assert b.recv("chat.translation")["data"]["text"] == "Hello"

    assert len(provider.calls) == 1
    redis = app.dependency_overrides[get_redis]()
    keys = asyncio.run(redis.keys("translation:*"))
    assert len(keys) == 1 and asyncio.run(redis.ttl(keys[0])) > 0


def test_message_already_in_readers_language_is_not_pushed(client, users, provider):
    _, alice = users["alice"]
    _, bob = users["bob"]
    set_auto_translate(client, bob, True)

    with connect(client, alice) as a, connect(client, bob) as b:
        match(a, b)
        a.request("chat.send", {"text": "Hello"})
        b.recv("chat.message")
        b.expect_nothing()


def test_history_shows_translation_to_the_reader_only(client, users, provider):
    _, alice = users["alice"]
    _, bob = users["bob"]
    set_auto_translate(client, bob, True)

    with connect(client, alice) as a, connect(client, bob) as b:
        session_id = match(a, b)
        a.request("chat.send", {"text": "Hola"})
        b.recv("chat.message")
        b.recv("chat.translation")

    url = f"/api/v1/chat/sessions/{session_id}/messages"
    bob_view = client.get(url, headers=auth(bob)).json()["items"][0]
    assert bob_view["translation"] == {"language": "en", "text": "Hello", "source_language": "es"}
    assert client.get(url, headers=auth(alice)).json()["items"][0]["translation"] is None


def test_translate_on_demand(client, users, provider):
    _, alice = users["alice"]
    _, bob = users["bob"]
    _, eve = signup(client, "eve")

    with connect(client, alice) as a, connect(client, bob) as b:
        session_id = match(a, b)
        message_id = a.request("chat.send", {"text": "Hola"})[0]["data"]["id"]
        b.recv("chat.message")

        reply, _ = b.request("chat.translate", {"message_id": message_id})
        assert reply["type"] == "chat.translation"
        assert reply["data"]["text"] == "Hello" and reply["data"]["session_id"] == session_id
        # Same answer from the cache.
        assert b.request("chat.translate", {"message_id": message_id})[0]["data"] == reply["data"]

        with connect(client, eve) as e:
            assert e.request("chat.translate", {"message_id": message_id})[0]["data"]["code"] == "message_not_found"
        assert b.request("chat.translate", {"message_id": 999})[0]["data"]["code"] == "message_not_found"

    assert len(provider.calls) == 1


def test_provider_failure_does_not_break_the_chat(client, users, provider):
    _, alice = users["alice"]
    _, bob = users["bob"]
    set_auto_translate(client, bob, True)
    provider.fail = True

    with connect(client, alice) as a, connect(client, bob) as b:
        match(a, b)
        message_id = a.request("chat.send", {"text": "Hola"})[0]["data"]["id"]
        assert b.recv("chat.message")["data"]["text"] == "Hola"
        b.expect_nothing()

        reply, _ = b.request("chat.translate", {"message_id": message_id})
        assert reply["data"]["code"] == "translation_failed"


def test_translation_off_without_provider(client, users):
    _, bob = users["bob"]

    assert client.get("/api/v1/chat/translation").json() == {"available": False}
    with connect(client, bob) as b:
        reply, _ = b.request("chat.translate", {"message_id": 1})
    assert reply["data"]["code"] == "translation_unavailable"


def test_translation_available_with_provider(client, provider):
    assert client.get("/api/v1/chat/translation").json() == {"available": True}


def test_deepl_request():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["Authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"translations": [{"detected_source_language": "ES", "text": "Hello"}]})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            return await DeepL(http, "key-123", "https://api-free.deepl.com").translate("Hola", "en")

    result = asyncio.run(run())

    assert seen == {
        "url": "https://api-free.deepl.com/v2/translate",
        "auth": "DeepL-Auth-Key key-123",
        "body": {"text": ["Hola"], "target_lang": "EN"},
    }
    assert (result.text, result.source_language, result.language) == ("Hello", "es", "en")


@pytest.mark.parametrize(
    ("settings", "expected"),
    [
        ({}, None),
        ({"translation_provider": "libretranslate"}, None),  # no URL
        ({"translation_provider": "libretranslate", "libretranslate_url": "http://lt:5000"}, LibreTranslate),
        ({"translation_provider": "DeepL", "deepl_api_key": "k"}, DeepL),
        ({"translation_provider": "deepl"}, None),  # no key
    ],
)
def test_translator_from_settings(settings, expected):
    translator = translator_from_settings(get_settings().model_copy(update=settings), httpx.AsyncClient())

    assert translator is None if expected is None else isinstance(translator, expected)
