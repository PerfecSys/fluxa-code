"""What a company closes in the editor (backend/vault.py): the terminal and the commands run at
the person's request, installing extensions, and the one folder the editor opens — by the
vault's policy or by the machine's file, the strictest of the two. Each is refused by the
server itself: hiding a button is not what stops it."""

import io
import json
import zipfile
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import config_store
import main
import plugin_sources
import vault
from test_vault import URL, Vault, connect, serve


@pytest.fixture
def editor(tmp_path, monkeypatch):
    monkeypatch.setattr(config_store, "CONFIG_PATH", tmp_path / "config.json")
    for name in ("_pairing", "_listing", "_policy_asked", "_managed_read"):
        monkeypatch.setattr(vault, name, None)
    monkeypatch.setattr(vault, "open_url", lambda url: None)
    monkeypatch.setenv("CE_MANAGED", str(tmp_path / "managed.json"))
    monkeypatch.setenv("CE_PLUGINS_DIR", str(tmp_path / "plugins"))
    monkeypatch.setattr(plugin_sources, "_path", lambda: tmp_path / "plugin-sources.json")
    vault._events.clear()
    work = tmp_path / "work"
    work.mkdir()
    (work / "a.txt").write_text("a")
    config_store.save_config({"workspaceRoot": str(work)})

    def machine(**more) -> None:
        (tmp_path / "managed.json").write_text(json.dumps({"vault": URL, **more}))
        monkeypatch.setattr(vault, "_managed_read", None)

    return SimpleNamespace(client=TestClient(main.app), tmp=tmp_path, work=work, machine=machine,
                           vault=serve(monkeypatch, Vault({})))


def _terminal_opens(client: TestClient) -> bool:
    try:
        with client.websocket_connect("/api/terminal/ws", headers={"Host": "127.0.0.1"}) as ws:
            ws.close()
        return True
    except WebSocketDisconnect:
        return False


def _zip() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("plugin.json", json.dumps({"id": "exemplo", "name": "Exemplo", "version": "1.0.0"}))
    return out.getvalue()


def test_by_itself_the_editor_closes_nothing(editor):
    assert vault.allows("terminal") and vault.allows("install") and vault.fixed_workspace() is None
    assert editor.client.post("/api/exec", json={"command": "echo oi"}).json()["output"].strip() == "oi"
    assert _terminal_opens(editor.client)
    assert editor.client.post("/api/plugins/install", content=_zip()).status_code == 200
    assert editor.client.get("/api/fs/browse").status_code == 200


def test_the_vaults_policy_closes_the_terminal_and_the_commands(editor):
    editor.vault.rules = {"terminal_blocked": True}
    connect(editor.client, editor.vault)
    assert vault.policy()["terminal_blocked"] is True and not vault.allows("terminal")
    refused = editor.client.post("/api/exec", json={"command": "echo oi"})
    assert refused.status_code == 403 and "política da empresa" in refused.json()["detail"]
    assert not _terminal_opens(editor.client)
    assert vault.allows("install")  # each rule on its own
    assert editor.client.get("/api/vault").json()["policy"]["terminal_blocked"] is True  # the page knows


def test_the_vaults_policy_closes_installing_extensions(editor):
    editor.vault.rules = {"install_blocked": True}
    connect(editor.client, editor.vault)
    assert editor.client.post("/api/plugins/install", content=_zip()).status_code == 403
    assert not (editor.tmp / "plugins" / "exemplo").exists()
    source = {"url": "https://extensoes.test", "login": "ana", "password": "x"}
    assert editor.client.post("/api/plugins/sources", json=source).status_code == 403
    assert editor.client.post("/api/plugins/available/abc/exemplo").status_code == 403
    assert editor.client.get("/api/plugins").status_code == 200  # what is installed still lists
    assert vault.allows("terminal")


def test_the_machines_file_closes_them_whatever_the_policy_says(editor):
    editor.machine(terminal=False, installExtensions=False)
    assert vault.managed()["terminal"] is False and vault.managed()["install"] is False
    assert not vault.allows("terminal") and not vault.allows("install")  # with no vault connected, even
    connect(editor.client, editor.vault)  # …and the vault's policy closes nothing
    assert vault.policy()["terminal_blocked"] is True and vault.policy()["install_blocked"] is True
    assert editor.client.post("/api/exec", json={"command": "echo oi"}).status_code == 403
    assert editor.client.post("/api/plugins/install", content=_zip()).status_code == 403

    editor.machine(terminal="não")  # only an explicit false closes: a typo closes nothing by accident
    assert vault.allows("terminal") and vault.allows("install")


def test_a_locked_editor_opens_no_terminal(editor):
    editor.machine(required=True)  # the machine asks for the vault and nobody connected
    assert vault.policy()["locked"] is True
    assert editor.client.post("/api/exec", json={"command": "echo oi"}).status_code == 403
    assert not _terminal_opens(editor.client)
    assert editor.client.post("/api/plugins/install", content=_zip()).status_code == 403


def test_the_machines_file_fixes_the_one_folder_the_editor_opens(editor):
    other = editor.tmp / "outra"
    other.mkdir()
    editor.machine(workspace=str(editor.work))
    assert vault.fixed_workspace() == str(editor.work)
    assert editor.client.get("/api/config").json()["workspaceRoot"] == str(editor.work)
    assert editor.client.get("/api/vault").json()["managed"]["workspace"] == str(editor.work)

    refused = editor.client.put("/api/config", json={"workspaceRoot": str(other)})
    assert refused.status_code == 403 and str(editor.work) in refused.json()["detail"]
    assert editor.client.put("/api/config", json={"workspaceRoot": ""}).status_code == 403  # nor closing it
    assert editor.client.get("/api/fs/browse").status_code == 403  # the rest of the machine isn't shown
    clone = {"url": "https://git.test/repo.git", "parent": str(editor.tmp)}
    assert editor.client.post("/api/git/clone", json=clone).status_code == 403

    # what the config file says doesn't matter, nor a setting saved meanwhile
    (editor.tmp / "config.json").write_text(json.dumps({"workspaceRoot": str(other), "recentFolders": [str(other)]}))
    assert config_store.load_config()["workspaceRoot"] == str(editor.work)
    assert config_store.load_config()["recentFolders"] == []
    assert editor.client.put("/api/config", json={"autoSave": True, "workspaceRoot": str(editor.work)}).status_code == 200
    assert config_store.load_config()["autoSave"] is True
    assert editor.client.get("/api/fs/tree").json()["tree"]["children"][0]["id"] == "a.txt"  # its files, as ever


def test_the_machines_file_says_where_the_editor_is_served(editor):
    editor.machine(server={"url": "https://Code.Empresa.test/", "owner": " Ana@Example.com ", "sessionHours": 8})
    assert vault.managed()["server"] == {"url": "https://code.empresa.test", "host": "code.empresa.test",
                                         "address": "https://Code.Empresa.test", "key": None,
                                         "secure": True, "owner": "ana@example.com", "hours": 8, "password": None}
    editor.machine(server={"url": "http://10.0.0.5:8123"})
    assert vault.managed()["server"] == {"url": "http://10.0.0.5:8123", "host": "10.0.0.5:8123", "secure": False,
                                         "address": "http://10.0.0.5:8123", "key": None,
                                         "owner": None, "hours": 12, "password": None}
    for wrong in ({"url": "code.empresa.test"}, {}, "https://code.empresa.test", {"url": "https://x", "sessionHours": "muitas"}):
        editor.machine(server=wrong)
        assert vault.managed()["server"] is None, wrong
