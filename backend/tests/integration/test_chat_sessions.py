import pytest

from app.core.config import get_settings
from tests.integration.test_users_api import years_ago
from tests.integration.ws_helpers import connect, no_leftover_connections, signup

STUDENT = {"role": "student", "gender": "female", "birth_date": years_ago(25)}
TEACHER = {"role": "teacher", "gender": "male", "birth_date": years_ago(40)}


@pytest.fixture(autouse=True)
def clean_sockets():
    no_leftover_connections()
    yield
    no_leftover_connections()


@pytest.fixture
def grace(monkeypatch):
    def set_grace(seconds):
        monkeypatch.setattr(get_settings(), "chat_reconnect_grace_seconds", seconds)

    set_grace(5)
    return set_grace


@pytest.fixture
def users(client):
    alice_id, alice = signup(client, "alice", **STUDENT)
    bob_id, bob = signup(client, "bob", **TEACHER)
    return {"alice": (alice_id, alice), "bob": (bob_id, bob)}


def match(waiting, joining, joining_preferences=None):
    """`waiting` queues first, `joining` finds them. Returns the session id."""
    waiting.request("matchmaking.join")
    reply, pushed = joining.request("matchmaking.join", {"preferences": joining_preferences or {}})
    assert reply["data"]["state"] == "matched", reply
    session = pushed[0]["data"]["session"]
    assert waiting.recv("matchmaking.matched")["data"]["session"]["id"] == session["id"]
    return session["id"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_match_starts_a_connected_session(client, users, grace):
    alice_id, alice = users["alice"]
    bob_id, bob = users["bob"]

    with connect(client, alice) as a, connect(client, bob) as b:
        a.request("matchmaking.join")
        _, pushed = b.request("matchmaking.join")
        matched = a.recv("matchmaking.matched")["data"]

        session = matched["session"]
        assert session["status"] == "connected"
        assert session["partner"]["id"] == bob_id == matched["partner"]["id"]
        assert session["partner_online"] is True
        assert session["ended_at"] is None and session["end_reason"] is None
        assert pushed[0]["data"]["session"]["partner"]["id"] == alice_id

        for token, partner_id in ((alice, bob_id), (bob, alice_id)):
            current = client.get("/api/v1/chat/sessions/current", headers=auth(token)).json()
            assert current["id"] == session["id"] and current["partner"]["id"] == partner_id

        reply, _ = a.request("chat.current")
        assert reply["type"] == "chat.session" and reply["data"]["session"]["id"] == session["id"]


def test_cannot_queue_while_in_chat(client, users, grace):
    with connect(client, users["alice"][1]) as a, connect(client, users["bob"][1]) as b:
        match(a, b)
        reply, _ = a.request("matchmaking.join")

    assert reply["data"]["code"] == "already_in_chat"


def test_leave_notifies_partner(client, users, grace):
    alice_id, alice = users["alice"]

    with connect(client, alice) as a, connect(client, users["bob"][1]) as b:
        session_id = match(a, b)

        reply, _ = a.request("chat.leave")
        assert reply["type"] == "chat.ended"
        assert reply["data"] == {"session_id": session_id, "reason": "left", "ended_by": alice_id}
        assert b.recv("chat.ended")["data"] == reply["data"]

        assert a.request("chat.current")[0]["data"] == {"session": None}
        again, _ = b.request("chat.leave")
        assert again["type"] == "error" and again["data"]["code"] == "not_in_chat"
        # Free to look for someone else.
        assert b.request("matchmaking.join")[0]["data"]["state"] == "queued"

    ended = client.get(f"/api/v1/chat/sessions/{session_id}", headers=auth(alice)).json()
    assert ended["status"] == "disconnected"
    assert ended["end_reason"] == "left" and ended["ended_by"] == alice_id and ended["ended_at"]


def test_skip_requeues_with_last_preferences_and_avoids_partner(client, users, grace):
    alice_id, alice = users["alice"]
    _, bob = users["bob"]
    _, carl = signup(client, "carl", **TEACHER)

    with connect(client, alice) as a, connect(client, bob) as b:
        session_id = match(b, a, {"gender": "male"})  # alice looks for a man

        reply, pushed = a.request("chat.skip")
        assert [m["type"] for m in pushed] == ["chat.ended"]
        assert pushed[0]["data"] == {"session_id": session_id, "reason": "skipped", "ended_by": alice_id}
        assert reply["type"] == "matchmaking.status"
        assert reply["data"]["state"] == "queued"
        assert reply["data"]["preferences"]["gender"] == "male"
        assert b.recv("chat.ended")["data"]["reason"] == "skipped"

        # Bob looks again: alice is queued and compatible, but she just skipped him.
        assert b.request("matchmaking.join")[0]["data"]["state"] == "queued"

        with connect(client, carl) as c:
            reply, pushed = c.request("matchmaking.join")
            assert reply["data"]["state"] == "matched"
            assert pushed[0]["data"]["partner"]["id"] == alice_id  # waited longest
            a.recv("matchmaking.matched")
            c.request("chat.leave")


def test_skip_and_leave_need_a_chat(client, users):
    with connect(client, users["alice"][1]) as a:
        for event in ("chat.skip", "chat.leave"):
            reply, _ = a.request(event)
            assert reply["data"]["code"] == "not_in_chat"


def test_partner_reconnects_within_grace_period(client, users, grace):
    alice_id, alice = users["alice"]
    _, bob = users["bob"]

    with connect(client, alice) as a:
        with connect(client, bob) as b:
            session_id = match(a, b)

        away = a.recv("chat.partner_away")["data"]
        assert away == {"session_id": session_id, "grace_seconds": 5}
        current = client.get("/api/v1/chat/sessions/current", headers=auth(alice)).json()
        assert current["status"] == "connected" and current["partner_online"] is False

        with connect(client, bob) as b:
            resumed = b.recv("chat.session")["data"]["session"]
            assert resumed["id"] == session_id and resumed["partner"]["id"] == alice_id
            assert a.recv("chat.partner_back")["data"] == {"session_id": session_id}
            b.request("chat.leave")


def test_session_ends_when_grace_period_runs_out(client, users, grace):
    grace(0.2)
    _, alice = users["alice"]
    bob_id, bob = users["bob"]

    with connect(client, alice) as a:
        with connect(client, bob) as b:
            session_id = match(a, b)
        a.recv("chat.partner_away")

        ended = a.recv("chat.ended")["data"]
        assert ended == {"session_id": session_id, "reason": "connection_lost", "ended_by": bob_id}

    with connect(client, bob) as b:
        assert b.request("chat.current")[0]["data"] == {"session": None}
    assert client.get("/api/v1/chat/sessions/current", headers=auth(bob)).json() is None


def test_closing_one_of_several_tabs_is_not_a_disconnect(client, users, grace):
    with connect(client, users["alice"][1]) as a, connect(client, users["bob"][1]) as b1:
        match(a, b1)
        with connect(client, users["bob"][1]) as b2:
            b2.recv("chat.session")  # the new tab picks up the running chat
        a.expect_nothing()
        b1.request("chat.leave")


def test_session_history_and_access(client, users, grace):
    _, alice = users["alice"]
    _, bob = users["bob"]
    _, eve = signup(client, "eve")

    with connect(client, alice) as a, connect(client, bob) as b:
        first = match(a, b)
        a.request("chat.leave")
        b.recv("chat.ended")
        second = match(b, a)

    history = client.get("/api/v1/chat/sessions", headers=auth(bob)).json()
    assert [s["id"] for s in history] == [second, first]
    assert client.get("/api/v1/chat/sessions?limit=1", headers=auth(bob)).json()[0]["id"] == second
    assert client.get(f"/api/v1/chat/sessions/{first}", headers=auth(eve)).status_code == 404
    assert client.get("/api/v1/chat/sessions/999", headers=auth(bob)).status_code == 404
    assert client.get("/api/v1/chat/sessions/current").status_code == 401
    assert client.get("/api/v1/chat/sessions", headers=auth(eve)).json() == []
