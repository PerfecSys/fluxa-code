"""The config (backend/config_store.py) and the page's storage kept beside it."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import config_store
from routers import config as config_router


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config_store, "CONFIG_PATH", tmp_path / "config.json")
    monkeypatch.setattr(config_store, "_pinned_root", None)
    app = FastAPI()
    app.include_router(config_router.router, prefix="/api")
    return TestClient(app)


def test_the_look_has_defaults_and_is_saved(client, tmp_path):
    config = client.get("/api/config").json()
    assert (config["theme"], config["editorFontSize"], config["editorTabSize"]) == ("system", 14, 4)
    assert config["editorWordWrap"] is True and config["terminalShell"] == ""
    saved = client.put("/api/config", json={"theme": "dark", "editorFontSize": 16, "terminalShell": "pwsh"}).json()
    assert (saved["theme"], saved["editorFontSize"], saved["terminalShell"]) == ("dark", 16, "pwsh")
    assert json.loads((tmp_path / "config.json").read_text())["theme"] == "dark"


def test_the_codes_look_is_saved(client):
    config = client.get("/api/config").json()
    assert (config["editorActiveLine"], config["editorTrailingSpace"], config["editorRulers"]) == (True, True, "")
    saved = client.put("/api/config", json={"editorActiveLine": False, "editorRulers": "80, 120"}).json()
    assert (saved["editorActiveLine"], saved["editorRulers"]) == (False, "80, 120")
    assert client.put("/api/config", json={"editorRulers": "80; drop"}).status_code == 422


def test_fluxaways_looks_are_saved(client):
    config = client.get("/api/config").json()
    assert (config["palette"], config["design"], config["metalFinish"]) == ("default", "fluxaway", "aurum")
    saved = client.put("/api/config", json={"palette": "custom", "paletteColor": "#7c3aed", "design": "metallic",
                                            "metalFinish": "cobalt"}).json()
    assert (saved["palette"], saved["paletteColor"], saved["design"], saved["metalFinish"]) == \
        ("custom", "#7c3aed", "metallic", "cobalt")


@pytest.mark.parametrize("body", [{"theme": "pink"}, {"editorFontSize": 2}, {"editorTabSize": 0},
                                  {"palette": "teal"}, {"paletteColor": "red"}, {"paletteColor": "#12345"},
                                  {"design": "material"}, {"metalFinish": "gold"}])
def test_a_value_out_of_range_is_refused(client, body):
    assert client.put("/api/config", json=body).status_code == 422


def test_the_storage_merges_each_windows_changes(client, tmp_path):
    assert client.get("/api/config/storage").json() == {}
    client.post("/api/config/storage", json={"changes": {"ce-a": "1", "ce-b": "2"}})
    client.post("/api/config/storage", json={"changes": {"ce-b": None, "ce-c": "três"}})
    assert client.get("/api/config/storage").json() == {"ce-a": "1", "ce-c": "três"}
    assert not list(tmp_path.glob("*.tmp"))  # written whole, then swapped in
    client.post("/api/config/storage", json={"clear": True, "changes": {"ce-d": "4"}})
    assert client.get("/api/config/storage").json() == {"ce-d": "4"}


def test_a_broken_storage_file_reads_as_empty(client, tmp_path):
    (tmp_path / "ui-storage.json").write_text("{not json")
    assert client.get("/api/config/storage").json() == {}
    (tmp_path / "ui-storage.json").write_text(json.dumps({"ok": "1", "bad": 2}))
    assert client.get("/api/config/storage").json() == {"ok": "1"}


def test_the_version_is_known_and_a_newer_release_is_noticed(client, monkeypatch):
    import version
    assert version.parse("v1.2.3-beta") == (1, 2, 3) and version.parse("") == (0,)
    assert version.is_newer("0.2.0", "0.1.9") and not version.is_newer("0.1.0", "0.1.0")
    data = client.get("/api/config/version").json()
    assert data["version"] == version.current() != "0.0.0" and data["newer"] is False
    monkeypatch.setattr(version, "fetch_latest", lambda: ("99.0.0", "https://example.com/r/99"))
    data = client.get("/api/config/version", params={"check": True, "force": True}).json()
    assert data["newer"] is True and data["latest"] == "99.0.0" and data["url"] == "https://example.com/r/99"
    # offline: no news, no error
    import httpx
    def down(): raise httpx.ConnectError("offline")
    monkeypatch.setattr(version, "fetch_latest", down)
    data = client.get("/api/config/version", params={"check": True, "force": True}).json()
    assert data["newer"] is False and data["latest"] is None
    assert client.get("/api/config").json()["checkUpdates"] is True
    assert client.put("/api/config", json={"checkUpdates": False}).json()["checkUpdates"] is False


def test_only_web_addresses_open_in_the_browser(client, monkeypatch):
    from routers import config as config_router
    opened = []
    monkeypatch.setattr(config_router, "open_url", opened.append)
    assert client.post("/api/config/open-url", json={"url": "https://example.com"}).status_code == 200
    assert client.post("/api/config/open-url", json={"url": "file:///etc/passwd"}).status_code == 400
    assert client.post("/api/config/open-url", json={"url": "javascript:alert(1)"}).status_code == 400
    assert opened == ["https://example.com"]


def test_the_shortcuts_the_user_changed_are_kept(client):
    assert client.get("/api/config").json()["keybindings"] == {}
    saved = client.put("/api/config", json={"keybindings": {"save": "Ctrl+Alt+K", "run-file": ""}}).json()
    assert saved["keybindings"] == {"save": "Ctrl+Alt+K", "run-file": ""}
