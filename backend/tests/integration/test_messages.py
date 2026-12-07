import pytest

from tests.integration.test_chat_sessions import STUDENT, TEACHER, auth, match
from tests.integration.ws_helpers import connect, no_leftover_connections, signup


@pytest.fixture(autouse=True)
def clean_sockets(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "chat_reconnect_grace_seconds", 5)
    no_leftover_connections()
    yield
    no_leftover_connections()


@pytest.fixture
def users(client):
    return {"alice": signup(client, "alice", **STUDENT), "bob": signup(client, "bob", **TEACHER)}


def send(socket, text):
    reply, _ = socket.request("chat.send", {"text": text})
    return reply


def history(client, token, session_id, **params):
    r = client.get(f"/api/v1/chat/sessions/{session_id}/messages", headers=auth(token), params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_message_is_delivered_and_stored(client, users):
    alice_id, alice = users["alice"]
    _, bob = users["bob"]

    with connect(client, alice) as a, connect(client, alice) as a2, connect(client, bob) as b:
        session_id = match(a, b)
        a2.recv("matchmaking.status")  # a's join, synced to the other tab
        a2.recv("matchmaking.matched")

        reply = send(a, "  Hola, ¿qué tal?  ")
        assert reply["type"] == "chat.message"
        message = reply["data"]
        assert message["text"] == "Hola, ¿qué tal?"
        assert message["sender_id"] == alice_id and message["session_id"] == session_id
        assert message["id"] and message["sent_at"]

        received = b.recv("chat.message")
        assert received["data"] == message and "id" not in received
        assert a2.recv("chat.message")["data"] == message  # the sender's other tab stays in sync
        a.expect_nothing()

        send(b, "Bien, ¿y tú?")
        assert a.recv("chat.message")["data"]["text"] == "Bien, ¿y tú?"

    for token in (alice, bob):
        page = history(client, token, session_id)
        assert [m["text"] for m in page["items"]] == ["Hola, ¿qué tal?", "Bien, ¿y tú?"]
        assert page["has_more"] is False


@pytest.mark.parametrize("data", [{"text": "   "}, {"text": "x" * 2001}, {}, {"text": "hi", "to": 2}])
def test_invalid_message(client, users, data):
    with connect(client, users["alice"][1]) as a, connect(client, users["bob"][1]) as b:
        match(a, b)
        reply, _ = a.request("chat.send", data)
        assert reply["data"]["code"] == "invalid_data"
        b.expect_nothing()


def test_message_needs_a_connected_chat(client, users):
    _, alice = users["alice"]

    with connect(client, alice) as a, connect(client, users["bob"][1]) as b:
        assert send(a, "anyone?")["data"]["code"] == "not_in_chat"
        session_id = match(a, b)
        send(a, "bye")
        a.request("chat.leave")
        b.recv("chat.message")
        b.recv("chat.ended")
        assert send(b, "wait!")["data"]["code"] == "not_in_chat"
        assert a.request("chat.typing")[0]["data"]["code"] == "not_in_chat"

    # The ended chat can still be read.
    assert [m["text"] for m in history(client, alice, session_id)["items"]] == ["bye"]


def test_history_pagination(client, users):
    _, alice = users["alice"]

    with connect(client, alice) as a, connect(client, users["bob"][1]) as b:
        session_id = match(a, b)
        ids = [send(a, f"m{i}")["data"]["id"] for i in range(7)]

    latest = history(client, alice, session_id, limit=3)
    assert [m["text"] for m in latest["items"]] == ["m4", "m5", "m6"] and latest["has_more"] is True
    older = history(client, alice, session_id, limit=3, before=latest["items"][0]["id"])
    assert [m["text"] for m in older["items"]] == ["m1", "m2", "m3"] and older["has_more"] is True
    oldest = history(client, alice, session_id, limit=3, before=older["items"][0]["id"])
    assert [m["text"] for m in oldest["items"]] == ["m0"] and oldest["has_more"] is False

    newer = history(client, alice, session_id, after=ids[2], limit=2)
    assert [m["text"] for m in newer["items"]] == ["m3", "m4"] and newer["has_more"] is True
    assert history(client, alice, session_id, after=ids[-1]) == {"items": [], "has_more": False}
    assert len(history(client, alice, session_id)["items"]) == 7


def test_history_access_and_validation(client, users):
    _, alice = users["alice"]
    _, eve = signup(client, "eve")

    with connect(client, alice) as a, connect(client, users["bob"][1]) as b:
        session_id = match(a, b)
        a.request("chat.leave")

    url = f"/api/v1/chat/sessions/{session_id}/messages"
    assert client.get(url, headers=auth(eve)).status_code == 404
    assert client.get(url).status_code == 401
    both = client.get(url, headers=auth(alice), params={"before": 5, "after": 1})
    assert both.status_code == 422
    assert both.json()["error"]["message"] == "Use either `before` or `after`, not both"
    assert client.get(url, headers=auth(alice), params={"limit": 101}).status_code == 422


def test_catch_up_after_reconnect(client, users):
    """Messages sent while a partner is away are fetched with `after` on return."""
    _, alice = users["alice"]
    _, bob = users["bob"]

    with connect(client, alice) as a:
        with connect(client, bob) as b:
            session_id = match(a, b)
            last_seen = send(a, "first")["data"]["id"]
            b.recv("chat.message")
        a.recv("chat.partner_away")
        send(a, "are you there?")

        with connect(client, bob) as b:
            b.recv("chat.session")
            missed = history(client, bob, session_id, after=last_seen)
            assert [m["text"] for m in missed["items"]] == ["are you there?"]
            a.recv("chat.partner_back")
            b.request("chat.leave")


def test_typing_goes_to_partner_only(client, users):
    with connect(client, users["alice"][1]) as a, connect(client, users["bob"][1]) as b:
        session_id = match(a, b)
        a.send("chat.typing")
        assert b.recv("chat.typing")["data"] == {"session_id": session_id}
        a.expect_nothing()


def test_sessions_do_not_share_messages(client, users):
    _, alice = users["alice"]
    _, bob = users["bob"]

    with connect(client, alice) as a, connect(client, bob) as b:
        first = match(a, b)
        send(a, "in first")
        b.recv("chat.message")
        a.request("chat.leave")
        b.recv("chat.ended")
        second = match(b, a)
        send(b, "in second")

    assert [m["text"] for m in history(client, alice, first)["items"]] == ["in first"]
    assert [m["text"] for m in history(client, alice, second)["items"]] == ["in second"]
