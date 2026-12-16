"""The pages open (backend/routers/presence.py): a plain browser tab keeps the editor's server
running while it is open, and only then."""

import threading
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers import presence


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(presence, "_open", 0)
    monkeypatch.setattr(presence, "_seen", False)
    app = FastAPI()
    app.include_router(presence.router, prefix="/api")
    with TestClient(app) as client:
        yield client


def _waiting(**kw) -> threading.Thread:
    waiter = threading.Thread(target=presence.wait_until_closed, kwargs=kw, daemon=True)
    waiter.start()
    return waiter


def test_a_tab_that_never_opens_ends_the_wait(client):
    start = time.monotonic()
    presence.wait_until_closed(first=0.3, grace=5)
    assert time.monotonic() - start < 2


def test_the_server_waits_while_a_page_is_open_and_a_little_after(client):
    waiter = _waiting(first=5, grace=0.5)
    with client.websocket_connect("/api/presence/ws"):
        time.sleep(0.8)  # longer than the grace: an open page is never given up on
        assert waiter.is_alive()
    waiter.join(3)
    assert not waiter.is_alive()


def test_a_page_reloading_is_back_in_time(client):
    waiter = _waiting(first=5, grace=1.5)
    with client.websocket_connect("/api/presence/ws"):
        pass
    time.sleep(0.3)
    with client.websocket_connect("/api/presence/ws"):  # the same page, reloaded
        time.sleep(1.8)  # past the first grace: the second socket holds it
        assert waiter.is_alive()
    waiter.join(4)
    assert not waiter.is_alive()


def test_two_pages_and_the_last_one_ends_it(client):
    waiter = _waiting(first=5, grace=0.4)
    with client.websocket_connect("/api/presence/ws"):
        with client.websocket_connect("/api/presence/ws"):
            pass
        time.sleep(0.7)
        assert waiter.is_alive()
    waiter.join(3)
    assert not waiter.is_alive()
