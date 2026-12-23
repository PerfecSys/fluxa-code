"""The editor opening again by itself (backend/restart.py, desktop.py)."""

import json
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import restart
import vault


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CE_MANAGED", str(tmp_path / "managed.json"))
    monkeypatch.setattr(vault, "_managed_read", None)
    monkeypatch.setattr(restart, "close", None)
    monkeypatch.setattr(restart, "wanted", False)
    app = FastAPI()
    app.include_router(restart.router, prefix="/api")
    return TestClient(app)


def test_a_window_that_isnt_the_editors_own_is_the_persons_to_close(client, tmp_path, monkeypatch):
    assert client.get("/api/restart").json() == {"can": False}
    assert client.post("/api/restart").status_code == 409
    monkeypatch.setattr(restart, "close", lambda: None)
    (tmp_path / "managed.json").write_text(json.dumps({"server": {"url": "https://code.test"}}))
    assert client.post("/api/restart").status_code == 409  # served to browsers: never by one of them
    assert restart.wanted is False


def test_the_window_closes_after_the_answer(client, monkeypatch):
    closed = []
    monkeypatch.setattr(restart, "close", lambda: closed.append(True))
    assert client.get("/api/restart").json() == {"can": True}
    assert client.post("/api/restart").json() == {"restarting": True}
    assert restart.wanted is True
    deadline = time.time() + 5
    while not closed and time.time() < deadline:
        time.sleep(0.02)
    assert closed == [True]
