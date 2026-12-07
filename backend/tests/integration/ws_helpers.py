"""Helpers for tests that drive several WebSocket users at once."""

import itertools
import time
from contextlib import contextmanager

from app.ws.manager import manager

PROFILE = {"role": "student", "birth_date": "2000-01-15", "gender": "female", "language": "en"}

_ids = itertools.count(1)


def wait_until(condition, timeout=2.0):
    """Server-side work after a client action (cleanup, timers) is not awaited by the client."""
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "condition not met in time"
        time.sleep(0.01)


def signup(client, username, complete=True, **profile):
    """Register, log in and fill in the profile (`PROFILE` updated with `profile`).
    Returns (user_id, access_token)."""
    email = f"{username}@example.com"
    client.post("/api/v1/auth/register", json={"email": email, "username": username, "password": "s3cret-pass"})
    token = client.post("/api/v1/auth/login", json={"email": email, "password": "s3cret-pass"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    if complete:
        r = client.patch("/api/v1/users/me", headers=headers, json={**PROFILE, **profile})
        assert r.status_code == 200, r.text
    return client.get("/api/v1/users/me", headers=headers).json()["id"], token


class Socket:
    def __init__(self, ws):
        self.ws = ws

    def send(self, event_type, data=None, id=None):
        message = {"type": event_type, "data": data or {}}
        if id is not None:
            message["id"] = id
        self.ws.send_json(message)

    def recv(self, event_type=None):
        message = self.ws.receive_json()
        while message["type"] == "ping":  # heartbeat, not part of the test
            message = self.ws.receive_json()
        if event_type is not None:
            assert message["type"] == event_type, message
        return message

    def request(self, event_type, data=None):
        """Send with an id and return the direct reply (pushed events before it are returned too)."""
        request_id = f"r{next(_ids)}"
        self.send(event_type, data, id=request_id)
        before = []
        while True:
            message = self.recv()
            if message.get("id") == request_id:
                return message, before
            before.append(message)

    def expect_nothing(self):
        """No event is pending: a ping round trip comes back first."""
        message, before = self.request("ping")
        assert message["type"] == "pong"
        assert before == [], before


@contextmanager
def connect(client, token):
    with client.websocket_connect("/ws") as ws:
        socket = Socket(ws)
        socket.send("auth", {"token": token})
        socket.recv("auth.ok")
        yield socket


def no_leftover_connections():
    wait_until(lambda: not manager.online_user_ids())
