"""Saving over a file that changed on disk since the editor read it: nothing is written, and the
editor is told (backend/routers/fs.py). Who sends no version writes as ever (an extension's own file)."""

import os
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import config_store
from routers import fs

FILE = {"path": "a.txt"}


@pytest.fixture
def ws(tmp_path, monkeypatch):
    monkeypatch.setattr(config_store, "CONFIG_PATH", tmp_path / "config.json")
    monkeypatch.setattr(config_store, "_pinned_root", None)
    root = tmp_path / "ws"
    root.mkdir()
    config_store.save_config({"workspaceRoot": str(root), "language": "pt-BR"})
    app = FastAPI()
    app.include_router(fs.router, prefix="/api")
    return TestClient(app), root


def outside(file: Path, text: str, seconds: int = 5) -> int:
    """Another program writes the file, some time later; its new version, as the editor counts them."""
    later = (file.stat().st_mtime_ns if file.exists() else 1_700_000_000 * 10**9) + seconds * 10**9
    file.write_text(text, encoding="utf-8")
    os.utime(file, ns=(later, later))
    return file.stat().st_mtime_ns // 1_000_000


def test_a_file_that_changed_since_it_was_read_is_not_written_over(ws):
    client, root = ws
    (root / "a.txt").write_text("v1\n", encoding="utf-8")
    read = client.get("/api/fs/file", params=FILE).json()
    theirs = outside(root / "a.txt", "v2 de fora\n")
    res = client.put("/api/fs/file", params=FILE, json={"content": "v2 minha\n", "mtime": read["mtime"]})
    assert res.status_code == 409
    assert res.json()["changed"] is True and res.json()["mtime"] == theirs
    assert "mudou no disco" in res.json()["detail"]
    assert (root / "a.txt").read_text(encoding="utf-8") == "v2 de fora\n"
    # the person chose theirs over that version: that one, and no other, can be written over
    assert client.put("/api/fs/file", params=FILE, json={"content": "v2 minha\n", "mtime": theirs}).status_code == 200
    assert (root / "a.txt").read_text(encoding="utf-8") == "v2 minha\n"


def test_saving_twice_in_a_row_takes_the_version_the_first_one_left(ws):
    client, root = ws
    (root / "a.txt").write_text("v1\n", encoding="utf-8")
    mtime = client.get("/api/fs/file", params=FILE).json()["mtime"]
    for text in ("v2\n", "v3\n"):
        res = client.put("/api/fs/file", params=FILE, json={"content": text, "mtime": mtime})
        assert res.status_code == 200
        mtime = res.json()["mtime"]
    assert (root / "a.txt").read_text(encoding="utf-8") == "v3\n"


def test_a_file_deleted_outside_is_made_again_and_one_that_came_back_is_not_written_over(ws):
    client, root = ws
    (root / "a.txt").write_text("v1\n", encoding="utf-8")
    mtime = client.get("/api/fs/file", params=FILE).json()["mtime"]
    (root / "a.txt").unlink()
    assert client.put("/api/fs/file", params=FILE, json={"content": "v2\n", "mtime": mtime}).status_code == 200
    (root / "a.txt").unlink()
    assert client.put("/api/fs/file", params=FILE, json={"content": "v3\n", "mtime": None}).status_code == 200
    # null: the editor saw it gone — and somebody made another since
    outside(root / "a.txt", "de outro\n")
    assert client.put("/api/fs/file", params=FILE, json={"content": "v4\n", "mtime": None}).status_code == 409
    assert (root / "a.txt").read_text(encoding="utf-8") == "de outro\n"


def test_with_no_version_it_is_written_as_ever(ws):
    client, root = ws
    (root / "a.txt").write_text("v1\n", encoding="utf-8")
    outside(root / "a.txt", "v2\n")
    assert client.put("/api/fs/file", params=FILE, json={"content": "v3\n"}).status_code == 200
    assert (root / "a.txt").read_text(encoding="utf-8") == "v3\n"


def test_the_version_read_is_from_before_the_text(ws, monkeypatch):
    """A change between the two must leave the editor with the older version: with the newer one, a
    save would write over a text nobody here has seen."""
    client, root = ws
    (root / "a.txt").write_text("v1\n", encoding="utf-8")
    before = (root / "a.txt").stat().st_mtime_ns // 1_000_000
    read_bytes = Path.read_bytes

    def slow(self):
        raw = read_bytes(self)
        if self.name == "a.txt":
            outside(self, "v2 de fora\n")
        return raw

    monkeypatch.setattr(Path, "read_bytes", slow)
    got = client.get("/api/fs/file", params=FILE).json()
    assert (got["content"], got["mtime"]) == ("v1\n", before)


def test_a_disk_that_refuses_says_so(ws, monkeypatch):
    client, root = ws
    (root / "a.txt").write_text("v1\n", encoding="utf-8")
    mtime = client.get("/api/fs/file", params=FILE).json()["mtime"]

    def full(self, *args, **kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(Path, "write_text", full)
    res = client.put("/api/fs/file", params=FILE, json={"content": "v2\n", "mtime": mtime})
    assert res.status_code == 400 and "No space left" in res.json()["detail"]
    assert "changed" not in res.json()
    assert res.json()["mtime"] == (root / "a.txt").stat().st_mtime_ns // 1_000_000  # whatever was left there is ours
