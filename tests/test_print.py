"""A PDF, Word or Excel file to the printer by its own program (backend/routers/fs.py): Windows'
"print" verb, lp elsewhere — and when neither prints, it says so."""

import os
import subprocess

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import config_store
from routers import fs

# lp: Windows prints by the file's own program (os.startfile)
posix = pytest.mark.skipif(os.name == "nt", reason="lp is how Linux and macOS print")


@pytest.fixture
def ws(tmp_path, monkeypatch):
    monkeypatch.setattr(config_store, "CONFIG_PATH", tmp_path / "config.json")
    monkeypatch.setattr(config_store, "_pinned_root", None)
    root = tmp_path / "ws"
    root.mkdir()
    config_store.save_config({"workspaceRoot": str(root)})
    (root / "relatorio.pdf").write_bytes(b"%PDF-1.7 fake")
    app = FastAPI()
    app.include_router(fs.router, prefix="/api")
    return TestClient(app), root


@posix
def test_lp_prints_the_file(ws, monkeypatch):
    client, root = ws
    sent = []
    monkeypatch.setattr(fs.shutil, "which", lambda name: "/usr/bin/lp" if name == "lp" else None)
    monkeypatch.setattr(fs.subprocess, "run", lambda args, **kw: sent.append(args) or subprocess.CompletedProcess(args, 0, "", ""))
    assert client.post("/api/fs/print-file", json={"path": "relatorio.pdf"}).json() == {"printed": True}
    assert sent == [["/usr/bin/lp", str(root / "relatorio.pdf")]]


@posix
def test_without_a_way_to_print_it_says_so(ws, monkeypatch):
    client, _ = ws
    monkeypatch.setattr(fs.shutil, "which", lambda name: None)
    res = client.post("/api/fs/print-file", json={"path": "relatorio.pdf"})
    assert res.status_code == 501 and "lp" in res.json()["detail"]


@posix
def test_a_printer_that_refuses_is_reported(ws, monkeypatch):
    client, _ = ws
    monkeypatch.setattr(fs.shutil, "which", lambda name: "/usr/bin/lp")
    monkeypatch.setattr(fs.subprocess, "run", lambda args, **kw: subprocess.CompletedProcess(args, 1, "", "lp: no default destination"))
    res = client.post("/api/fs/print-file", json={"path": "relatorio.pdf"})
    assert res.status_code == 400 and "no default destination" in res.json()["detail"]


def test_only_files_in_the_folder(ws):
    client, _ = ws
    assert client.post("/api/fs/print-file", json={"path": "nao-existe.pdf"}).status_code == 404
    assert client.post("/api/fs/print-file", json={"path": "../fora.pdf"}).status_code == 400
