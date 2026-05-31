"""Shared fixtures for integration tests — TcpFakeServer with Lua support."""

import threading

import pytest
import redis
from fakeredis import TcpFakeServer


@pytest.fixture(scope="session")
def fake_redis_server():
    """Session-scoped TcpFakeServer bound to an auto-assigned port."""
    server = TcpFakeServer(("127.0.0.1", 0))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()


@pytest.fixture()
def redis_client(fake_redis_server):
    """Per-test Redis client. Flushes DB after each test for isolation."""
    host, port = fake_redis_server.server_address
    client = redis.Redis(host=host, port=port, db=0, decode_responses=True, protocol=3)
    yield client
    client.flushdb()
    client.close()


@pytest.fixture()
def redis_factory(fake_redis_server):
    """Factory for creating per-thread Redis clients (concurrency tests)."""
    host, port = fake_redis_server.server_address
    clients: list[redis.Redis] = []

    def _make():
        c = redis.Redis(host=host, port=port, db=0, decode_responses=True, protocol=3)
        clients.append(c)
        return c

    yield _make
    for c in clients:
        c.flushdb()
        c.close()
