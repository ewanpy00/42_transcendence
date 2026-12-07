import asyncio
import time

import pytest

from app.core.deps import get_realtime
from app.main import app
from app.schemas.matchmaking import MatchPreferences
from app.services.matchmaking import QueueEntry
from app.ws.manager import manager
from tests.integration.test_users_api import years_ago
from tests.integration.ws_helpers import (
    connect,
    no_leftover_connections,
    signup,
    wait_until,
)

TEACHER = {"role": "teacher", "gender": "male", "birth_date": years_ago(40)}
STUDENT = {"role": "student", "gender": "female", "birth_date": years_ago(25)}


@pytest.fixture(autouse=True)
def clean_sockets():
    no_leftover_connections()
    yield
    no_leftover_connections()


def queue_user_ids():
    realtime = app.dependency_overrides[get_realtime]()
    return {e.user_id for e in asyncio.run(realtime.matchmaking._queue.all())}


def join(socket, **preferences):
    reply, pushed = socket.request("matchmaking.join", {"preferences": preferences})
    return reply, pushed


def test_incomplete_profile_cannot_join(client):
    _, token = signup(client, "alice", complete=False)

    with connect(client, token) as ws:
        reply, _ = join(ws)

    assert reply["type"] == "error"
    assert reply["data"]["code"] == "profile_incomplete"
    assert reply["data"]["details"] == {"missing": ["role", "birth_date", "gender", "language"]}


def test_join_status_cancel(client):
    _, token = signup(client, "alice")

    with connect(client, token) as ws:
        reply, _ = join(ws, role="teacher", min_age=18, max_age=60)
        assert reply["type"] == "matchmaking.status"
        assert reply["data"]["state"] == "queued"
        assert reply["data"]["preferences"] == {"role": "teacher", "gender": "any", "min_age": 18, "max_age": 60}
        assert reply["data"]["joined_at"]

        status, _ = ws.request("matchmaking.status")
        assert status["data"] == reply["data"]

        cancelled, _ = ws.request("matchmaking.cancel")
        assert cancelled["data"] == {"state": "idle", "preferences": None, "joined_at": None}
        assert ws.request("matchmaking.status")[0]["data"]["state"] == "idle"
        # Cancelling when not queued is harmless.
        assert ws.request("matchmaking.cancel")[0]["data"]["state"] == "idle"


def test_compatible_users_are_matched(client):
    alice_id, alice = signup(client, "alice", **STUDENT)
    bob_id, bob = signup(client, "bob", **TEACHER)

    with connect(client, alice) as a, connect(client, bob) as b:
        assert join(a, role="teacher")[0]["data"]["state"] == "queued"

        reply, pushed = join(b, role="student")
        assert reply["data"]["state"] == "matched"
        assert [m["type"] for m in pushed] == ["matchmaking.matched"]
        partner = pushed[0]["data"]["partner"]
        assert partner["id"] == alice_id and partner["username"] == "alice" and partner["role"] == "student"
        assert "email" not in partner

        matched = a.recv("matchmaking.matched")
        assert matched["data"]["partner"]["id"] == bob_id
        assert queue_user_ids() == set()
        assert a.request("matchmaking.status")[0]["data"]["state"] == "idle"


@pytest.mark.parametrize(
    ("alice_wants", "bob_wants"),
    [
        ({"role": "student"}, {}),  # alice wants a student, bob is a teacher
        ({}, {"role": "teacher"}),  # bob wants a teacher, alice is a student
        ({"gender": "female"}, {}),
        ({}, {"gender": "male"}),
        ({"min_age": 45}, {}),  # bob is 40
        ({}, {"max_age": 24}),  # alice is 25
    ],
)
def test_preferences_must_match_both_ways(client, alice_wants, bob_wants):
    _, alice = signup(client, "alice", **STUDENT)
    _, bob = signup(client, "bob", **TEACHER)

    with connect(client, alice) as a, connect(client, bob) as b:
        join(a, **alice_wants)
        assert join(b, **bob_wants)[0]["data"]["state"] == "queued"
        a.expect_nothing()
        assert len(queue_user_ids()) == 2


def test_age_range_bounds_are_inclusive(client):
    _, alice = signup(client, "alice", **STUDENT)
    _, bob = signup(client, "bob", **TEACHER)

    with connect(client, alice) as a, connect(client, bob) as b:
        join(a, min_age=40, max_age=40)
        assert join(b, min_age=25, max_age=25)[0]["data"]["state"] == "matched"


def test_longest_waiting_compatible_user_is_chosen(client):
    _, first = signup(client, "first", **STUDENT)
    second_id, second = signup(client, "second", **STUDENT)
    picky_id, picky = signup(client, "picky", **STUDENT)
    _, teacher = signup(client, "teacher", **TEACHER)

    with (
        connect(client, picky) as p,
        connect(client, first) as f,
        connect(client, second) as s,
        connect(client, teacher) as t,
    ):
        join(p, role="student")  # waits longest but does not accept a teacher
        join(f, role="teacher")
        join(s, role="teacher")
        assert join(t)[0]["data"]["state"] == "matched"
        f.recv("matchmaking.matched")
        assert queue_user_ids() == {picky_id, second_id}
        s.expect_nothing()
        p.expect_nothing()


def test_joining_twice_updates_preferences_without_duplicate(client):
    _, alice = signup(client, "alice")

    with connect(client, alice) as a:
        first, _ = join(a, role="teacher")
        second, _ = join(a, role="random", gender="male")

    assert second["data"]["state"] == "queued"
    assert second["data"]["preferences"]["gender"] == "male"
    # Keeps the place in the queue.
    assert second["data"]["joined_at"] == first["data"]["joined_at"]


def test_no_user_in_queue_twice(client):
    alice_id, alice = signup(client, "alice")

    with connect(client, alice) as tab1, connect(client, alice) as tab2:
        join(tab1)
        join(tab2)
        realtime = app.dependency_overrides[get_realtime]()
        entries = asyncio.run(realtime.matchmaking._queue.all())
        assert [e.user_id for e in entries] == [alice_id]


def test_other_tabs_follow_queue_status(client):
    _, alice = signup(client, "alice")

    with connect(client, alice) as tab1, connect(client, alice) as tab2:
        join(tab1)
        pushed = tab2.recv("matchmaking.status")
        assert pushed["data"]["state"] == "queued" and "id" not in pushed
        tab1.request("matchmaking.cancel")
        assert tab2.recv("matchmaking.status")["data"]["state"] == "idle"


def test_queue_cleaned_when_last_tab_disconnects(client):
    alice_id, alice = signup(client, "alice")

    with connect(client, alice) as tab1:
        with connect(client, alice) as tab2:
            join(tab2)
            tab1.recv("matchmaking.status")
        wait_until(lambda: len(manager._connections.get(alice_id, ())) == 1)
        time.sleep(0.1)  # let the disconnect hook of tab2 run
        # tab1 is still open: the user can still be told about a match.
        assert queue_user_ids() == {alice_id}

    wait_until(lambda: queue_user_ids() == set())


def test_stale_offline_entry_is_dropped(client):
    ghost_id, _ = signup(client, "ghost", **TEACHER)
    _, alice = signup(client, "alice", **STUDENT)
    realtime = app.dependency_overrides[get_realtime]()
    ghost = asyncio.run(realtime.users.get_by_id(ghost_id))
    asyncio.run(realtime.matchmaking._queue.put(QueueEntry.for_user(ghost, MatchPreferences())))

    with connect(client, alice) as a:
        assert join(a)[0]["data"]["state"] == "queued"
        assert ghost_id not in queue_user_ids()


@pytest.mark.parametrize(
    ("preferences", "field"),
    [
        ({"role": "learner"}, "role"),
        ({"gender": "robot"}, "gender"),
        ({"min_age": 12}, "min_age"),
        ({"max_age": 121}, "max_age"),
        ({"min_age": 40, "max_age": 30}, None),
        ({"language": "fr"}, "language"),
    ],
)
def test_invalid_preferences(client, preferences, field):
    _, alice = signup(client, "alice")

    with connect(client, alice) as a:
        reply, _ = join(a, **preferences)

    assert reply["type"] == "error"
    assert reply["data"]["code"] == "invalid_data"
    locs = [error["loc"] for error in reply["data"]["details"]]
    assert locs == [["preferences", field] if field else ["preferences"]]
    assert queue_user_ids() == set()
