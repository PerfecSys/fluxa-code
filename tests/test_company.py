"""The editor linked to the company with one click (backend/company.py): the link that opens it,
and the servers its vault names — against the vault of test_vault.py's, which here also answers
GET /api/editor/setup, as Sear Steel does."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException, Request

import company
import remote
import vault
import windows_shell
from test_vault import ERP, URL, Vault, connect, editor, serve  # noqa: F401 — editor is a fixture

PORTAL, ANA = "https://portal.test", "https://assistentes.test/ana"


@pytest.fixture
def linked(editor, monkeypatch):  # noqa: F811
    """The editor with a vault that names servers: (client, folder, opened, the vault)."""
    client, tmp, opened = editor
    client.app.include_router(company.router, prefix="/api")
    for name in ("_link", "_asked", "_skipped"):
        monkeypatch.setattr(company, name, None)
    monkeypatch.setattr(remote, "_session", None)
    monkeypatch.setattr(remote, "_signing", None)
    # the asking itself, in the test's own time
    monkeypatch.setattr(company, "_ask_beside", lambda data: company._ask(data["token"]))
    served = serve(monkeypatch, Vault({"erp": ERP}))
    served.setup, served.setup_asked = {"portal": PORTAL, "assistants": ANA}, 0

    @served.app.get("/api/editor/setup")
    def setup(request: Request):
        served.setup_asked += 1
        if served.setup is None:
            raise HTTPException(404, "Not Found")
        if isinstance(served.setup, int):
            raise HTTPException(served.setup, "no")
        if request.headers.get("x-vault-token") not in served.keys:
            raise HTTPException(401, "no")
        return served.setup

    return client, tmp, opened, served


def a_minute_later(monkeypatch):
    monkeypatch.setattr(company, "_asked", None)
    company.look()


# --- the link ---------------------------------------------------------------------------------

@pytest.mark.parametrize("link", [
    "fluxa-code://ligar?cofre=https%3A%2F%2Fcofre.test",
    "fluxa-code://ligar/?cofre=https%3A%2F%2Fcofre.test",  # as Windows hands it
    "fluxa-code://ligar?cofre=https://cofre.test/",
    "FLUXA-CODE://LIGAR/?cofre=https%3A%2F%2Fcofre.test",
])
def test_a_link_brings_the_vaults_address(linked, link):
    client, _, opened, served = linked
    assert company.take_link([link])
    assert client.get("/api/company").json()["link"] == {"vault": URL, "connected": "", "managed": "", "refused": None}
    # …and nothing happened yet: no request, no page opened, nothing kept
    assert served.pairings == {} and opened == [] and vault._load() == {}


@pytest.mark.parametrize("link", [
    "fluxa-code:", "fluxa-code://", "fluxa-code://ligar", "fluxa-code://ligar?cofre=", "fluxa-code://outra?cofre=https://cofre.test",
    "fluxa-code://ligar/x?cofre=https://cofre.test", "fluxa-code://ligar?cofre=cofre.test",
    "fluxa-code://ligar?cofre=file:///etc/passwd", "fluxa-code://ligar?cofre=javascript:alert(1)",
    "fluxa-code://ligar?cofre=https://cofre.test@outro.test", "fluxa-code://ligar?cofre=https://cofre.test%5C@outro.test",
    "fluxa-code://ligar?cofre=https://c%D0%BEfre.test",  # a Cyrillic о
    "fluxa-code://ligar?cofre=https://cofre.test%0Ax", "fluxa-code://ligar?cofre=https://cofre.test%3Fx=1",
    "fluxa-code://ligar?cofre=https://a.test&cofre=https://b.test", "fluxa-code://ligar?cofre=https://[", f"fluxa-code://ligar?cofre=https://{'a' * 400}.test",
])
def test_a_link_with_no_address_to_trust_is_refused(linked, link):
    client, _, _, served = linked
    assert company.take_link([link])
    assert client.get("/api/company").json()["link"]["refused"] == "bad"
    assert client.post("/api/company/link").status_code == 409
    assert served.pairings == {}


def test_a_path_is_no_link():
    for args in ([], ["/home/ana/loja"], ["--integrate", "menu"], ["C:\\fluxa-code\\x"], ["x", "fluxa-code://ligar?cofre=https://cofre.test"]):
        assert not company.take_link(args)


def test_the_persons_yes_connects_the_editor_and_then_there_is_nothing_to_ask(linked):
    client, _, opened, served = linked
    company.take_link(["fluxa-code://ligar?cofre=https://cofre.test"])
    asked = client.post("/api/company/link").json()
    assert asked["userCode"] and opened == [f"{URL}/?pair={asked['userCode']}"]
    served.decide("denied")
    assert client.post("/api/vault/pair/poll").json()["status"] == "denied"
    assert client.get("/api/company").json()["link"]["vault"] == URL  # still there, to try again
    assert client.post("/api/company/link").status_code == 200
    served.decide("approved")
    assert client.post("/api/vault/pair/poll").json()["status"] == "approved"
    assert client.get("/api/company").json()["link"] is None
    # the same link once more: connected there already
    company.take_link(["fluxa-code://ligar?cofre=https://cofre.test"])
    assert client.get("/api/company").json()["link"] is None


def test_a_link_let_go_changes_nothing(linked):
    client, _, _, served = linked
    company.take_link(["fluxa-code://ligar?cofre=https://cofre.test"])
    assert client.delete("/api/company/link").json() == {"link": None}
    assert client.get("/api/company").json()["link"] is None and served.pairings == {}


def test_a_link_to_another_vault_shows_the_two(linked):
    client, _, _, served = linked
    connect(client, served)
    before = vault._load()
    company.take_link(["fluxa-code://ligar?cofre=https://outro.test"])
    assert client.get("/api/company").json()["link"] == {
        "vault": "https://outro.test", "connected": URL, "managed": "", "refused": None}
    assert vault._load() == before


@pytest.mark.parametrize("machine", [{"vault": "https://empresa.test"}, {"assistants": ANA}, {"policy": {}}])
def test_a_link_doesnt_move_what_the_machines_file_says(linked, machine):
    client, tmp, _, served = linked
    (tmp / "managed.json").write_text(json.dumps(machine), encoding="utf-8")
    company.take_link(["fluxa-code://ligar?cofre=https://cofre.test"])
    assert client.get("/api/company").json()["link"]["refused"] == "managed"
    assert client.post("/api/company/link").status_code == 409 and served.pairings == {}


def test_a_link_to_the_machines_own_vault_goes_ahead(linked):
    client, tmp, _, _ = linked
    (tmp / "managed.json").write_text(json.dumps({"vault": URL}), encoding="utf-8")
    company.take_link(["fluxa-code://ligar?cofre=https://cofre.test"])
    assert client.get("/api/company").json()["link"]["refused"] is None
    assert client.post("/api/company/link").status_code == 200


def _clean_env(home, **more):
    """Nothing of this machine's settings; on Windows, what Python can't start its network without."""
    system = {name: os.environ[name] for name in ("SYSTEMROOT",) if name in os.environ}
    return {"PATH": "/usr/bin:/bin", "HOME": str(home), "USERPROFILE": str(home), "APPDATA": str(home), **system, **more}


def test_nothing_else_in_a_links_command_line_is_read(tmp_path):
    """The arguments another Windows program got through with a link that has quotes in it."""
    script = ("import sys; sys.argv = ['x', 'fluxa-code://ligar/?cofre=https://cofre.test', '--integrate', '', '', "
              "'--server-only', '/etc']; import desktop, company\n"
              "def stop(): print(sys.argv, company.link()['vault']); raise SystemExit\n"
              "desktop.windows_shell.unregister = desktop.windows_shell.register = lambda: print('INTEGRATED')\n"
              "desktop._start_workspace = stop; desktop.main()")
    done = subprocess.run([sys.executable, "-c", script], cwd=Path(__file__).parent.parent, capture_output=True, text=True,
                          timeout=60, env=_clean_env(tmp_path, CE_MANAGED=str(tmp_path / "m.json")))
    assert done.stdout.strip() == "['x'] https://cofre.test", done.stderr


def test_the_scheme_is_the_builds_own(tmp_path):
    assert windows_shell.SCHEME == "fluxa-code"
    done = subprocess.run([sys.executable, "-c", "import windows_shell; print(windows_shell.SCHEME)"], capture_output=True,
                          text=True, cwd=Path(__file__).parent.parent / "backend", env=_clean_env(tmp_path, CE_APP_NAME="FluxaCodeTeste"))
    assert done.stdout.strip() == "fluxa-code-teste", done.stderr
    assert windows_shell.link_status() == {"supported": False, "enabled": False}


# --- the servers the vault names ----------------------------------------------------------------

def _yes(client):
    offer = client.get("/api/company").json()["offer"]
    return client.post("/api/company/confirm", json={"portal": offer["portal"], "assistants": offer["assistants"]})


def test_the_servers_are_used_only_after_the_persons_yes(linked):
    client, _, _, served = linked
    connect(client, served)
    assert remote.state() == {"served": False, "offer": {"vault": URL, "portal": PORTAL, "assistants": ANA, "before": ""}}
    assert remote.server() is None and company.portal() == "" and company.held()

    said = _yes(client).json()
    assert (said["offer"], said["portal"], said["assistants"]) == (None, PORTAL, ANA)
    assert remote.server() == ANA and not company.held()
    assert served.setup_asked == 1  # once a minute, whoever looks


def test_a_yes_is_to_the_address_that_was_on_the_screen(linked):
    client, _, _, served = linked
    connect(client, served)
    company.look()
    body = {"portal": PORTAL, "assistants": "https://assistentes.test/bruno"}
    assert client.post("/api/company/confirm", json=body).status_code == 409
    assert remote.server() is None


def test_an_address_that_changes_stops_the_assistants_and_asks_again(linked, monkeypatch):
    client, _, _, served = linked
    connect(client, served)
    company.look()
    _yes(client)
    served.setup = {"portal": PORTAL, "assistants": "https://outro.test/ana"}
    a_minute_later(monkeypatch)
    assert remote.server() is None and company.held()  # neither the old one, nor the new, nor here
    offer = company.offer()
    assert (offer["assistants"], offer["before"]) == ("https://outro.test/ana", ANA)
    _yes(client)
    assert remote.server() == "https://outro.test/ana"

    served.setup = {"portal": PORTAL, "assistants": ""}  # taken away: they'd run here from now on, and that is said
    a_minute_later(monkeypatch)
    assert company.held() and company.offer()["assistants"] == ""
    _yes(client)
    assert remote.server() is None and not company.held()


def test_not_now_leaves_it_for_the_next_start(linked, monkeypatch):
    client, _, _, served = linked
    connect(client, served)
    company.look()
    assert client.post("/api/company/skip").json()["offer"] is None
    assert remote.server() is None and not company.held()  # they run here, for now
    monkeypatch.setattr(company, "_skipped", None)  # the next start
    assert company.offer()["assistants"] == ANA
    _yes(client)
    client.post("/api/company/skip")  # a server that is down, already said yes to: this run goes on without it
    assert remote.server() is None and not company.held()


def test_only_a_portal_holds_nothing(linked):
    client, _, _, served = linked
    served.setup = {"portal": PORTAL, "assistants": ""}
    connect(client, served)
    company.look()
    assert company.offer() == {"vault": URL, "portal": PORTAL, "assistants": None, "before": ""} and not company.held()
    _yes(client)
    assert company.portal() == PORTAL and company.offer() is None


@pytest.mark.parametrize("address", ["http://assistentes.test/ana", "https://ana@assistentes.test", "ftp://x.test", "https://x.test?a=1",
                                     "https://x.test\\@y.test", "https://\u0430ssistentes.test", 7, None, ["https://x.test"]])
def test_only_a_plain_https_address_is_taken(linked, address):
    client, _, _, served = linked
    served.setup = {"portal": address, "assistants": address}
    connect(client, served)
    company.look()
    assert company.offer() is None and remote.server() is None


@pytest.mark.parametrize("answer", [None, 503, []])
def test_a_vault_that_names_none_leaves_the_editor_as_it_was(linked, answer):
    client, _, _, served = linked
    served.setup = answer
    connect(client, served)
    assert remote.state() == {"served": False}
    assert client.get("/api/company").json() == {"link": None, "offer": None, "portal": "", "assistants": ""}


def test_a_vault_out_of_reach_leaves_the_last_answer_standing(linked, monkeypatch):
    client, _, _, served = linked
    connect(client, served)
    company.look()
    _yes(client)
    served.setup = 503
    a_minute_later(monkeypatch)
    assert remote.server() == ANA


def test_the_yes_goes_with_the_key(linked, monkeypatch):
    client, _, _, served = linked
    connect(client, served)
    company.look()
    _yes(client)
    served.keys = {"another"}  # the administrator disconnected this editor
    a_minute_later(monkeypatch)
    assert vault._load() == {"url": URL} and remote.server() is None
    connect(client, served)
    company.look()
    assert company.offer()["assistants"] == ANA  # another key: asked again


@pytest.mark.parametrize(("machine", "server", "asks"), [
    ({"vault": URL, "assistants": "https://da-maquina.test"}, "https://da-maquina.test", False),
    ({"vault": URL, "assistants": ""}, None, False),  # the administrator chose: they run here
    ({"vault": URL}, None, True),                     # the file doesn't say: the vault may
])
def test_the_machines_file_wins(linked, machine, server, asks):
    client, tmp, _, served = linked
    (tmp / "managed.json").write_text(json.dumps(machine), encoding="utf-8")
    connect(client, served)
    company.look()
    assert remote.server() == server and company.held() is asks
    assert company.offer()["portal"] == PORTAL
    _yes(client)
    assert remote.server() == (ANA if asks else server)


def test_an_editor_served_by_the_company_never_takes_an_address(linked):
    """It is the server the vault names, connected as the same person: it would go to itself."""
    client, tmp, _, served = linked
    connect(client, served)
    (tmp / "managed.json").write_text(json.dumps({"vault": URL, "server": {"url": ANA, "owner": "ana@example.com"}}), encoding="utf-8")
    company.look()
    assert served.setup_asked == 0 and company.offer() is None and not company.held()
    vault._save({**vault._load(), "setup": served.setup, "confirmed": served.setup})  # not even kept from before
    assert remote.server() is None and company.portal() == ""


def test_the_window_waits_for_the_vault_only_when_something_hangs_on_it(linked, monkeypatch):
    client, _, _, served = linked
    served.setup = {"portal": "", "assistants": ""}
    connect(client, served)
    company.look()
    beside = []
    monkeypatch.setattr(company, "_ask_beside", beside.append)
    a_minute_later(monkeypatch)
    assert len(beside) == 1 and served.setup_asked == 1  # nothing named: the window doesn't wait
    vault._save({**vault._load(), "setup": {"portal": "", "assistants": ANA}, "confirmed": {"portal": "", "assistants": ANA}})
    a_minute_later(monkeypatch)
    assert len(beside) == 1 and served.setup_asked == 2 and company.held()  # the one it was going to is gone
