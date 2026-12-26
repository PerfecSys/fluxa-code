"""The guard (backend/guard.py): only the editor's own window talks to its server — not a site
open in the browser (another Host, Origin or Sec-Fetch-Site), nor, when the run has a secret,
anyone without it."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI, WebSocket
from fastapi.responses import HTMLResponse
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import guard

SECRET = "the-secret-of-this-run"
WINDOW = "http://127.0.0.1:8123"
COOKIE = "fluxa-8123"


def _server() -> FastAPI:
    app = FastAPI()

    @app.get("/api/ping")
    def ping():
        return {"ok": True}

    @app.get("/api/file", response_class=HTMLResponse)
    def file(own: bool = False):
        return HTMLResponse("<p>hi</p>", headers={"Content-Security-Policy": "default-src 'none'"} if own else {})

    @app.get("/page", response_class=HTMLResponse)
    def page():
        return "<p>the editor</p>"

    @app.post("/api/mcp")
    def mcp():
        return {"mcp": True}

    @app.websocket("/api/ws")
    async def ws(socket: WebSocket):
        await socket.accept()
        await socket.send_text("hi")
        await socket.close()

    app.add_middleware(guard.Guard)
    return app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(guard, "TOKEN", None)
    return TestClient(_server(), base_url=WINDOW)


@pytest.fixture
def locked(monkeypatch):
    monkeypatch.setattr(guard, "TOKEN", SECRET)
    return TestClient(_server(), base_url=WINDOW)


def _talks(client: TestClient, **headers) -> bool:
    # TestClient's websockets ignore base_url (Host: testserver): the window's address goes
    # last, as the Host the guard reads
    headers = {"Host": "127.0.0.1:8123", **headers}
    try:
        with client.websocket_connect("/api/ws", headers=headers) as ws:
            return ws.receive_text() == "hi"
    except WebSocketDisconnect:
        return False


# --- where the request comes from ------------------------------------------------------

def test_the_window_gets_in(client):
    assert client.get("/api/ping", headers={"Origin": WINDOW, "Sec-Fetch-Site": "same-origin"}).json() == {"ok": True}
    assert _talks(client, Origin=WINDOW)


@pytest.mark.parametrize("host", ["evil.example:8123", "evil.example", "127.0.0.1.evil.example", ""])
def test_a_site_renamed_to_this_machine_is_refused(client, host):
    """DNS rebinding: the browser sends the site's own name as Host."""
    answer = client.get("/api/ping", headers={"Host": host})
    assert answer.status_code == 403
    assert "Fluxa Code" in answer.json()["detail"]
    assert not _talks(client, Host=host)


@pytest.mark.parametrize("host", ["localhost:8123", "[::1]:8123", "127.0.0.1"])
def test_the_names_of_this_machine_get_in(client, host):
    assert client.get("/api/ping", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize("origin", ["http://evil.example", "null", "http://127.0.0.1:9999", "https://127.0.0.1:8123"])
def test_another_origin_is_refused(client, origin):
    assert client.get("/api/ping", headers={"Origin": origin}).status_code == 403
    assert client.post("/api/mcp", headers={"Origin": origin}).status_code == 403
    assert not _talks(client, Origin=origin)  # a site's page opening the terminal


@pytest.mark.parametrize("site", ["cross-site", "same-site"])
def test_a_request_from_another_site_is_refused(client, site):
    """Sec-Fetch-Site also covers what carries no Origin (an <img>, a <script>)."""
    assert client.get("/api/ping", headers={"Sec-Fetch-Site": site}).status_code == 403


@pytest.mark.parametrize("site", ["same-origin", "none"])
def test_the_window_and_a_typed_address_get_in(client, site):
    assert client.get("/api/ping", headers={"Sec-Fetch-Site": site}).status_code == 200


# --- what is answered ---------------------------------------------------------------------

def test_an_answer_of_the_api_is_data_and_never_a_page_of_the_editor(client):
    for path in ("/api/file", "/api/ping", "/api/none"):
        headers = client.get(path).headers
        assert (headers["content-security-policy"], headers["x-content-type-options"]) == ("sandbox", "nosniff")
        assert "cache-control" not in headers  # the page may not read it to its end: guard.DATA_ONLY
    own = client.get("/api/file", params={"own": True}).headers  # one that says its own
    assert own.get_list("content-security-policy") == ["default-src 'none'"] and own["x-content-type-options"] == "nosniff"


def test_a_page_runs_the_servers_own_scripts_alone_and_in_no_other_sites_frame(client, locked):
    for headers in (client.get("/page").headers, locked.get("/page").headers):  # the second is refused: no less
        rules = dict(rule.strip().split(" ", 1) for rule in headers["content-security-policy"].split(";"))
        assert rules["script-src"] == rules["frame-ancestors"] == rules["default-src"] == "'self'"
        assert (headers["x-frame-options"], headers["x-content-type-options"]) == ("SAMEORIGIN", "nosniff")
        assert "cache-control" not in headers  # the editor's scripts and styles are kept, as before


def test_the_editor_doesnt_publish_its_routes():
    import main  # the whole application

    assert not {"/docs", "/redoc", "/openapi.json"} & {getattr(route, "path", "") for route in main.app.routes}


# --- the run's secret --------------------------------------------------------------------

def test_without_the_secret_nothing_gets_in(locked):
    assert locked.get("/api/ping").status_code == 403
    assert locked.get("/api/ping", headers={"Cookie": f"{COOKIE}=wrong"}).status_code == 403
    assert locked.get("/api/ping", headers={"Cookie": f"fluxa-9999={SECRET}"}).status_code == 403  # another window's
    assert locked.get("/api/ping", headers={"Authorization": "Bearer wrong"}).status_code == 403
    assert not _talks(locked)


def test_the_cookie_or_the_bearer_gets_in(locked):
    assert locked.get("/api/ping", headers={"Cookie": f"other=1; {COOKIE}={SECRET}"}).status_code == 200
    assert locked.get("/api/ping", headers={"Authorization": f"Bearer {SECRET}"}).status_code == 200
    assert _talks(locked, Cookie=f"{COOKIE}={SECRET}")


def test_the_first_page_keeps_the_secret_in_a_cookie(locked):
    answer = locked.get(f"/?open=a%20b.md&token={SECRET}&x=1", follow_redirects=False)
    assert answer.status_code == 303
    assert answer.headers["location"] == "/?open=a%20b.md&x=1"  # the rest of the address as it was
    cookie = answer.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE}={SECRET};")
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie and "Path=/" in cookie
    assert locked.get(f"/api/ping?token={SECRET}", follow_redirects=False).headers["location"] == "/api/ping"


def test_a_wrong_secret_in_the_address_is_refused(locked):
    assert locked.get("/?token=wrong", follow_redirects=False).status_code == 403
    # a websocket never takes it in the address, right or not
    with pytest.raises(WebSocketDisconnect), locked.websocket_connect(
            f"/api/ws?token={SECRET}", headers={"Host": "127.0.0.1:8123"}):
        pass


@pytest.mark.parametrize(("host", "name"), [("127.0.0.1:8123", "fluxa-8123"), ("[::1]:51000", "fluxa-51000"),
                                            ("localhost", "fluxa-"), ("[::1]", "fluxa-")])
def test_each_window_has_its_own_cookie(host, name):
    """Cookies don't tell ports apart: two windows open, each keeps its own secret."""
    assert guard.cookie_name(host) == name


def test_the_assistants_mcp_checks_its_own_token(locked):
    """An assistant doesn't have the window's secret: the route checks the assistants' token."""
    assert locked.post("/api/mcp").json() == {"mcp": True}
    assert locked.post("/api/mcp", headers={"Host": "evil.example"}).status_code == 403


def test_without_a_secret_signed_leaves_the_address_alone(monkeypatch):
    monkeypatch.setattr(guard, "TOKEN", None)
    assert guard.signed("http://127.0.0.1:1/book.html?print=1") == "http://127.0.0.1:1/book.html?print=1"


def test_a_signed_address_gets_in_once(locked):
    """The window's address can be read (a browser's command line, in Linux's process list):
    it carries a ticket, not the secret, and the ticket is spent on the first page."""
    url = guard.signed(f"{WINDOW}/plugins/livro/book.html?print=1")
    ticket = url.rpartition("token=")[2]
    assert url.startswith(f"{WINDOW}/plugins/livro/book.html?print=1&token=") and SECRET not in url
    first = locked.get(url, follow_redirects=False)
    assert first.status_code == 303 and first.headers["location"] == "/plugins/livro/book.html?print=1"
    assert first.headers["set-cookie"].startswith(f"{COOKIE}={SECRET};")
    assert locked.get(url, follow_redirects=False).status_code == 403  # read afterwards: spent
    assert ticket not in guard._tickets
    assert guard.signed(f"{WINDOW}/") != guard.signed(f"{WINDOW}/")  # a ticket for each


def test_the_secret_from_the_environment_isnt_passed_on():
    """CE_TOKEN is taken out of the environment: the terminal and Claude Code never see it."""
    backend = Path(guard.__file__).parent
    code = "import os, guard; print(guard.TOKEN, os.environ.get('CE_TOKEN'))"
    out = subprocess.run([sys.executable, "-c", code], cwd=backend, capture_output=True, text=True,
                         env={**os.environ, "CE_TOKEN": "abc"}, check=True).stdout
    assert out.split() == ["abc", "None"]


def test_the_editor_has_the_guard():
    from main import app
    with TestClient(app) as client:
        assert client.get("/api/config").status_code == 200
        assert client.get("/api/config", headers={"Host": "evil.example"}).status_code == 403
        assert client.post("/api/exec", json={"command": "echo hi"}, headers={"Origin": "http://evil.example"}).status_code == 403
