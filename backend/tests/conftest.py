import os

# Must be set before `app` is imported: settings are read at import time.
os.environ.setdefault("SECRET_KEY", "test-secret-key-that-is-long-enough-0123456789")

import fakeredis
import pytest
from fastapi.testclient import TestClient

from app.core.deps import (
    get_oauth_identity_repository,
    get_realtime,
    get_redis,
    get_user_repository,
)
from app.main import app
from app.services.auth import InMemoryUserRepository
from app.services.oauth import InMemoryOAuthIdentityRepository
from app.services.realtime import build_realtime


@pytest.fixture
def redis():
    return fakeredis.FakeAsyncRedis(decode_responses=True)


@pytest.fixture
def client(redis):
    users = InMemoryUserRepository()
    identities = InMemoryOAuthIdentityRepository()
    app.dependency_overrides[get_redis] = lambda: redis
    app.dependency_overrides[get_user_repository] = lambda: users
    app.dependency_overrides[get_oauth_identity_repository] = lambda: identities
    realtime = build_realtime(users, redis)
    app.dependency_overrides[get_realtime] = lambda: realtime
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
