"""An editor served to browsers from a company's server (backend/access.py, guard.py): it answers
at its public address, and each browser signs in through the vault — a pairing the editor's
owner approves there — before anything but the page itself is answered. Against the vault of
test_vault.py."""

import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import access
import config_store
import guard
import vault
from test_vault import URL, Vault, serve

ADDRESS = "https://code.empresa.test"
HOST = "code.empresa.test"
ANA = "ana@example.com"


def _editor() -> FastAPI:
    app = FastAPI()

    @app.get("/")
    def page():  # the editor's own page: open code, no data
        return {"page": True}

    @app.get("/plugins/relatorios/index.js")
    def plugin_page():  # a plugin's: may be a company's own
        return {"plugin": True}

    @app.get("/api/ping")
    def ping():
        return {"ok": True}

    @app.post("/api/mcp")
    def mcp():
        return {"mcp": True}

    @app.websocket("/api/ws")
    async def ws(socket: WebSocket):
        await socket.accept()
        await socket.send_text("hi")
        await socket.close()

    app.include_router(vault.router, prefix="/api")
    app.include_router(access.router, prefix="/api")
    app.add_middleware(guard.Guard)
    return app


@pytest.fixture
def served(tmp_path, monkeypatch):
    monkeypatch.setattr(config_store, "CONFIG_PATH", tmp_path / "config.json")
    for name in ("_pairing", "_listing", "_policy_asked", "_managed_read"):
        monkeypatch.setattr(vault, name, None)
    monkeypatch.setattr(vault, "open_url", lambda url: None)
    monkeypatch.setattr(guard, "TOKEN", None)
    monkeypatch.setattr(access, "_sessions", {})
    monkeypatch.setattr(access, "_signins", {})
    monkeypatch.setattr(access, "_watcher", SimpleNamespace(is_alive=lambda: True))  # no thread in the tests
    monkeypatch.setenv("CE_MANAGED", str(tmp_path / "managed.json"))
    vault._events.clear()

    def machine(**server) -> None:
        (tmp_path / "managed.json").write_text(json.dumps(
            {"vault": URL, "required": True, "server": {"url": ADDRESS, **server}}))
        monkeypatch.setattr(vault, "_managed_read", None)

    machine(owner=ANA)
    app = _editor()
    return SimpleNamespace(tmp=tmp_path, machine=machine, vault=serve(monkeypatch, Vault({})),
                           browser=lambda: TestClient(app, base_url=ADDRESS))


def sign_in(browser: TestClient, vault_: Vault) -> str:
    assert browser.post("/api/access/start").status_code == 200
    vault_.decide("approved")
    return browser.post("/api/access/poll").json()["status"]


def _talks(browser: TestClient, host: str = HOST, **headers) -> bool:
    try:
        with browser.websocket_connect("/api/ws", headers={"Host": host, **headers}) as ws:
            return ws.receive_text() == "hi"
    except WebSocketDisconnect:
        return False


def _key(tmp) -> str | None:
    try:
        return json.loads((tmp / "vault.json").read_text()).get("token")
    except OSError:
        return None


# --- with no session ---------------------------------------------------------------------------

def test_with_no_session_a_browser_gets_the_page_and_the_sign_in_alone(served):
    browser = served.browser()
    assert browser.get("/").json() == {"page": True}
    assert browser.get("/api/access").json() == {"served": True, "signedIn": False, "vault": URL, "method": "vault",
                                                 "user": None, "pending": None, "language": "auto"}
    refused = browser.get("/api/ping")
    assert refused.status_code == 401 and "cofre" in refused.json()["detail"]
    assert browser.get("/plugins/relatorios/index.js").status_code == 401  # not the editor's own code
    assert browser.get("/api/vault").status_code == 401
    assert not _talks(browser)
    assert browser.post("/api/mcp").json() == {"mcp": True}  # the assistants': it checks a token of its own


def test_the_sign_in_is_told_the_language_chosen_in_the_editor(served):
    """The sign-in page comes before the page reads the settings: it showed the system's language
    (English on a Windows in English), beside the server's messages in the one chosen."""
    config_store.save_config({"language": "en"})
    assert served.browser().get("/api/access").json()["language"] == "en"


def test_on_a_persons_own_machine_nothing_of_this_applies(served):
    (served.tmp / "managed.json").write_text(json.dumps({"vault": URL}))
    vault._managed_read = None
    window = TestClient(_editor(), base_url="http://127.0.0.1:8123")
    assert window.get("/api/access").json() == {"served": False}
    assert window.get("/api/ping").json() == {"ok": True}
    assert window.post("/api/access/start").status_code == 404
    assert TestClient(_editor(), base_url=ADDRESS).get("/").status_code == 403  # another name: not this editor's


# --- signing in ----------------------------------------------------------------------------------

def test_signing_in_through_the_vault_gets_this_browser_in(served):
    browser = served.browser()
    shown = browser.post("/api/access/start").json()
    assert shown["userCode"].startswith("BCDF-") and shown["verificationUrl"] == f"{URL}/?pair={shown['userCode']}"
    assert browser.get("/api/access").json()["pending"] == shown  # a page opened again still shows it
    assert browser.post("/api/access/poll").json() == {"status": "pending"}
    assert _key(served.tmp) is None and browser.get("/api/ping").status_code == 401

    served.vault.decide("approved")  # …the person approved at the vault, as themselves
    answer = browser.post("/api/access/poll")
    assert answer.json() == {"status": "approved"}
    cookie = next(c for c in answer.headers.get_list("set-cookie") if c.startswith("fluxa-session="))
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=lax" in cookie
    assert browser.get("/api/ping").json() == {"ok": True}
    assert _talks(browser, Cookie=f"fluxa-session={browser.cookies['fluxa-session']}")
    state = browser.get("/api/access").json()
    assert state["signedIn"] is True and state["user"] == {"name": "Ana", "email": ANA}

    # the key the vault gave is the editor's own, as in a pairing — and no other browser is in
    assert _key(served.tmp) in served.vault.keys and browser.get("/api/vault").json()["user"]["email"] == ANA
    assert served.browser().get("/api/ping").status_code == 401


def test_a_request_refused_or_expired_at_the_vault_gets_nobody_in(served):
    browser = served.browser()
    browser.post("/api/access/start")
    served.vault.decide("denied")
    assert browser.post("/api/access/poll").json() == {"status": "denied"}
    assert browser.post("/api/access/poll").json() == {"status": "none"}  # nothing under way any more
    assert browser.get("/api/ping").status_code == 401

    browser.post("/api/access/start")
    assert browser.post("/api/access/cancel").json() == {"status": "none"}
    served.vault.decide("approved")  # approved after the browser gave up: nobody is waiting for it
    assert browser.post("/api/access/poll").json() == {"status": "none"} and _key(served.tmp) is None


def test_only_the_owners_account_gets_in(served):
    served.vault.person = {"name": "Bruno", "email": "bruno@example.com"}
    browser = served.browser()
    assert sign_in(browser, served.vault) == "refused"
    assert browser.get("/api/ping").status_code == 401
    assert _key(served.tmp) is None and served.vault.keys == set()  # the key given was signed out there

    served.vault.person = {"name": "Ana", "email": "ANA@example.com"}  # the vault's spelling of it
    assert sign_in(browser, served.vault) == "approved"


def test_with_no_owner_named_the_first_account_to_sign_in_is_it(served):
    served.machine()
    ana = served.browser()
    assert sign_in(ana, served.vault) == "approved"
    hers = _key(served.tmp)

    served.vault.person = {"name": "Bruno", "email": "bruno@example.com"}
    assert sign_in(served.browser(), served.vault) == "refused"
    assert _key(served.tmp) == hers and served.vault.keys == {hers}  # hers stands, his is gone
    assert ana.get("/api/ping").json() == {"ok": True}


def test_signing_in_again_replaces_the_editors_key_and_keeps_the_sessions(served):
    first, second = served.browser(), served.browser()
    assert sign_in(first, served.vault) == "approved"
    old = _key(served.tmp)
    assert sign_in(second, served.vault) == "approved"
    assert _key(served.tmp) != old and served.vault.keys == {_key(served.tmp)}  # one editor, one key there
    assert first.get("/api/ping").status_code == second.get("/api/ping").status_code == 200


def test_sign_ins_under_way_are_bounded(served, monkeypatch):
    monkeypatch.setattr(access, "PENDING_MOST", 2)
    assert [served.browser().post("/api/access/start").status_code for _ in range(3)] == [200, 200, 429]
    again = served.browser()
    again.post("/api/access/start")  # (refused above: the two others still wait)
    assert again.post("/api/access/poll").json() == {"status": "none"}


# --- what ends a session -------------------------------------------------------------------------

def test_what_ends_the_editors_key_at_the_vault_ends_every_session(served):
    browser = served.browser()
    assert sign_in(browser, served.vault) == "approved"
    access._check()  # every minute while someone is in (access._watch): the key stands
    assert browser.get("/api/ping").status_code == 200

    served.vault.keys.clear()  # the vault's administrator disconnected this editor
    assert browser.get("/api/ping").status_code == 200  # …which the editor doesn't know yet
    access._check()
    assert _key(served.tmp) is None
    assert browser.get("/api/ping").status_code == 401 and browser.get("/api/access").json()["signedIn"] is False


def test_with_nobody_signed_in_the_vault_isnt_asked(served):
    browser = served.browser()
    assert sign_in(browser, served.vault) == "approved"
    browser.post("/api/access/logout")
    asked = served.vault.policy_asked
    access._check()
    assert served.vault.policy_asked == asked


def test_disconnecting_the_editor_ends_the_sessions_too(served):
    browser = served.browser()
    assert sign_in(browser, served.vault) == "approved"
    assert browser.delete("/api/vault").status_code == 200
    assert browser.get("/api/ping").status_code == 401 and served.vault.keys == set()


def test_a_session_runs_out(served):
    served.machine(owner=ANA, sessionHours=2)
    browser = served.browser()
    assert sign_in(browser, served.vault) == "approved"
    (session,) = access._sessions.values()
    assert 7100 < session["until"] - __import__("time").time() <= 7200
    session["until"] = 0
    assert browser.get("/api/ping").status_code == 401 and access._sessions == {}


def test_logging_out_ends_this_browsers_session_alone(served):
    first, second = served.browser(), served.browser()
    assert sign_in(first, served.vault) == sign_in(second, served.vault) == "approved"
    assert first.post("/api/access/logout").json() == {"signedIn": False}
    assert first.get("/api/ping").status_code == 401 and second.get("/api/ping").status_code == 200
    assert _key(served.tmp) in served.vault.keys  # the editor stays connected: it is still the person's


def test_the_pairing_of_a_persons_machine_is_not_for_a_served_editor(served):
    browser = served.browser()
    assert sign_in(browser, served.vault) == "approved"
    assert browser.post("/api/vault/pair", json={"url": URL}).status_code == 409
    assert browser.post("/api/vault/pair/poll").status_code == 409


# --- where the request comes from ----------------------------------------------------------------

def test_the_public_address_comes_over_https(served):
    browser = served.browser()
    assert sign_in(browser, served.vault) == "approved"
    assert browser.get("/api/ping", headers={"Origin": ADDRESS, "Sec-Fetch-Site": "same-origin"}).status_code == 200
    assert browser.get("/api/ping", headers={"Origin": f"http://{HOST}"}).status_code == 403  # not the page's
    assert browser.get("/api/ping", headers={"Origin": "https://outro.empresa.test"}).status_code == 403
    assert browser.get("/api/ping", headers={"Host": "outro.empresa.test"}).status_code == 403


@pytest.mark.parametrize("site", ["cross-site", "same-site"])
def test_a_link_from_another_site_opens_the_page_and_nothing_of_the_api(served, site):
    browser = served.browser()
    assert sign_in(browser, served.vault) == "approved"
    link = {"Sec-Fetch-Site": site, "Sec-Fetch-Mode": "navigate"}
    assert browser.get("/", headers=link).json() == {"page": True}
    assert browser.get("/api/ping", headers=link).status_code == 403
    assert browser.get("/plugins/relatorios/index.js", headers=link).status_code == 403
    assert browser.get("/", headers={"Sec-Fetch-Site": site, "Sec-Fetch-Mode": "no-cors"}).status_code == 403
    assert browser.post("/api/access/start", headers={"Sec-Fetch-Site": site}).status_code == 403


def test_inside_the_server_the_editor_still_asks_for_a_session(served):
    local = TestClient(_editor(), base_url="http://127.0.0.1:8123")  # a process of the same machine
    assert local.get("/api/ping").status_code == 401
    assert local.get("/api/access").json()["served"] is True


def test_a_services_key_gets_in_by_bearer(served, monkeypatch):
    monkeypatch.setattr(guard, "TOKEN", "the-orchestrators-key")
    browser = served.browser()
    assert browser.get("/api/ping").status_code == 401
    assert browser.get("/api/ping", headers={"Authorization": "Bearer the-orchestrators-key"}).status_code == 200
    assert browser.get("/api/ping?token=the-orchestrators-key").status_code == 401  # never in an address here


# --- with no vault: a password of the machine's -----------------------------------------------

def _no_vault(served, monkeypatch, password="senha-da-ana"):
    monkeypatch.setattr(access.time, "sleep", lambda seconds: None)  # a wrong guess waits a second
    monkeypatch.setattr(access, "_fails", [])
    (served.tmp / "managed.json").write_text(json.dumps({"server": {
        "url": ADDRESS, "owner": "ana", "password": access.hash_password(password, iterations=1000)}}))
    vault._managed_read = None


def test_with_no_vault_the_owner_signs_in_with_the_machines_password(served, monkeypatch):
    _no_vault(served, monkeypatch)
    browser = served.browser()
    assert browser.get("/api/access").json()["method"] == "password"
    assert browser.get("/api/ping").status_code == 401
    assert browser.post("/api/access/start").status_code == 404  # no vault to ask
    for user, password in (("ana", "senha-errada"), ("bia", "senha-da-ana"), ("", "")):
        assert browser.post("/api/access/login", json={"user": user, "password": password}).json() == {"status": "refused"}
    assert browser.get("/api/ping").status_code == 401
    assert browser.post("/api/access/login", json={"user": " Ana ", "password": "senha-da-ana"}).json() == {"status": "approved"}
    assert browser.get("/api/ping").json() == {"ok": True}
    assert browser.get("/api/access").json()["user"] == {"name": "ana", "email": "ana"}
    assert served.browser().get("/api/ping").status_code == 401  # another browser: still out


def test_guessing_the_password_is_bounded(served, monkeypatch):
    _no_vault(served, monkeypatch)
    browser = served.browser()
    for _ in range(10):
        assert browser.post("/api/access/login", json={"user": "ana", "password": "chute"}).json()["status"] == "refused"
    assert browser.post("/api/access/login", json={"user": "ana", "password": "senha-da-ana"}).status_code == 429


def test_a_served_editor_of_a_vault_takes_no_password(served):
    browser = served.browser()
    assert browser.get("/api/access").json()["method"] == "vault"
    assert browser.post("/api/access/login", json={"user": ANA, "password": "qualquer"}).status_code == 404


def test_the_machines_file_keeps_a_salted_hash_not_the_password():
    kept = access.hash_password("senha-da-ana", iterations=1000)
    assert "senha-da-ana" not in kept and kept.startswith("pbkdf2_sha256$1000$")
    assert access.password_matches("senha-da-ana", kept)
    assert not access.password_matches("senha-da-anA", kept)
    assert not access.password_matches("senha-da-ana", "md5$1$x$y")
    assert kept != access.hash_password("senha-da-ana", iterations=1000)
