"""A text file not in UTF-8 — the CSV Excel saves in Portuguese, in Windows-1252 — opens, and is
saved back in its own encoding (backend/routers/fs.py); a binary file still doesn't open."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import config_store
from routers import fs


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


def test_a_windows_1252_csv_opens_and_is_saved_in_windows_1252(ws):
    client, root = ws
    (root / "clientes.csv").write_bytes("Código;Observação\r\n1;São João\r\n".encode("cp1252"))
    got = client.get("/api/fs/file", params={"path": "clientes.csv"}).json()
    got.pop("mtime")
    assert got == {"path": "clientes.csv", "content": "Código;Observação\n1;São João\n", "encoding": "cp1252"}
    saved = client.put("/api/fs/file", params={"path": "clientes.csv"},
                       json={"content": got["content"] + "2;Ação\n", "encoding": "cp1252"})
    assert saved.status_code == 200
    assert (root / "clientes.csv").read_bytes() == "Código;Observação\r\n1;São João\r\n2;Ação\r\n".encode("cp1252")


def test_a_file_keeps_its_line_breaks_and_a_new_one_gets_lf(ws):
    client, root = ws
    (root / "unix.txt").write_bytes(b"a\nb\n")
    (root / "dos.txt").write_bytes(b"a\r\nb\r\n")
    for name in ("unix.txt", "dos.txt", "novo.txt"):
        client.put("/api/fs/file", params={"path": name}, json={"content": "a\nb\nc\n"})
    assert (root / "unix.txt").read_bytes() == b"a\nb\nc\n"  # Windows' write_text would make it CRLF
    assert (root / "dos.txt").read_bytes() == b"a\r\nb\r\nc\r\n"
    assert (root / "novo.txt").read_bytes() == b"a\nb\nc\n"


def test_utf8_stays_the_default(ws):
    client, root = ws
    (root / "a.md").write_text("Olá ✓\n", encoding="utf-8")
    assert client.get("/api/fs/file", params={"path": "a.md"}).json()["encoding"] == "utf-8"
    client.put("/api/fs/file", params={"path": "a.md"}, json={"content": "Olá ✓ de novo\n"})
    assert (root / "a.md").read_text(encoding="utf-8") == "Olá ✓ de novo\n"


def test_a_character_the_encoding_lacks_is_refused_and_the_file_kept(ws):
    client, root = ws
    (root / "c.csv").write_bytes("Ação\n".encode("cp1252"))
    res = client.put("/api/fs/file", params={"path": "c.csv"}, json={"content": "Ação ✓\n", "encoding": "cp1252"})
    assert res.status_code == 400 and "Windows-1252" in res.json()["detail"] and "✓" in res.json()["detail"]
    assert (root / "c.csv").read_bytes() == "Ação\n".encode("cp1252")


def test_a_binary_file_still_does_not_open(ws):
    client, root = ws
    (root / "x.bin").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\xff\xfe")
    assert client.get("/api/fs/file", params={"path": "x.bin"}).status_code == 415


def test_the_search_reads_what_the_editor_reads(ws):
    client, root = ws
    (root / "clientes.csv").write_bytes("Código;Observação\r\n1;São João\r\n".encode("cp1252"))
    (root / "a.md").write_text("João em UTF-8\n", encoding="utf-8")
    (root / "foto.png").write_bytes(b"\x89PNG" + "João".encode("cp1252") + b"\x00")
    (root / "longo.pdf").write_bytes(b"%PDF-1.7 " + b"\xe3" * 9000 + "João".encode("cp1252") + b"\x00")
    found = client.get("/api/fs/search", params={"q": "João"}).json()["results"]
    assert sorted((r["path"], r["line"], r["text"]) for r in found) == [
        ("a.md", 1, "João em UTF-8"), ("clientes.csv", 2, "1;São João")]
