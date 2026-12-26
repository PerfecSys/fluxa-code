"""The editor in a real browser (Playwright, headless Chromium) against its own server.

Each test module gets a server of its own on a free port, with a throwaway config
(CONFIG_PATH) that points at a throwaway workspace — the user's config and projects are
never touched. The browser is shared by the session; each test gets a fresh page.

    .venv/bin/python -m pytest tests/e2e          # needs: python -m playwright install chromium
"""

import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from fastapi import FastAPI, HTTPException, Request

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # the dev group isn't installed: these tests just don't run
    sync_playwright = None


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_http(url: str, token: str, timeout: float = 20) -> None:
    import urllib.request
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"}),
                                   timeout=1).read()
            return
        except Exception:
            time.sleep(0.2)
    raise RuntimeError(f"the server at {url} did not come up")


@pytest.fixture(scope="session")
def browser():
    if sync_playwright is None:
        pytest.skip("playwright is not installed (uv sync --group dev)")
    with sync_playwright() as p:
        # CE_E2E_BROWSER: another Chromium binary (on WSL the headless shell is the stable one)
        exe = os.environ.get("CE_E2E_BROWSER") or None
        try:
            b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        except Exception as err:  # no browser downloaded
            pytest.skip(f"chromium is not available: {err}")
        yield b
        b.close()


class Server:
    """One editor server with its workspace: `url`, `root` (the workspace folder) and
    `config` (the JSON file the server reads)."""

    def __init__(self, tmp: Path, port: int, proc: subprocess.Popen, token: str):
        self.tmp = tmp
        self.root = tmp / "ws"
        self.config = tmp / "config.json"
        self.port = port
        self.url = f"http://127.0.0.1:{port}"
        self.proc = proc
        self.token = token  # the run's secret (backend/guard.py), as the desktop window has one

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, text=True).stdout


# The editor as main.py makes it, its pages' rules (backend/guard.py: PAGES) loosened by one word:
# Playwright's wait_for_function evaluates a text in the page. test_page_rules.py runs under the real ones.
WITH_EVAL = """import sys, guard, uvicorn
guard.PAGES = tuple((name, value.replace(b"script-src 'self'", b"script-src 'self' 'unsafe-eval'")) for name, value in guard.PAGES)
uvicorn.run("main:app", host="127.0.0.1", port=int(sys.argv[1]))"""


@pytest.fixture(scope="module")
def server(request, tmp_path_factory):
    """A test module may set SERVER_CONFIG (extra config.json keys), SERVER_ENV (extra
    environment), SERVER_STORAGE (what the window keeps, empty by default) and
    REAL_RULES (True: the pages' rules as they are) at module level."""
    tmp = tmp_path_factory.mktemp("editor")
    root = tmp / "ws"
    root.mkdir()
    config = {"workspaceRoot": str(root), "language": "pt-BR", "checkUpdates": False,
              **getattr(request.module, "SERVER_CONFIG", {})}
    (tmp / "config.json").write_text(json.dumps(config), encoding="utf-8")
    storage = getattr(request.module, "SERVER_STORAGE", {})
    (tmp / "ui-storage.json").write_text(json.dumps(storage), encoding="utf-8")
    port = free_port()
    token = secrets.token_urlsafe(16)
    env = {
        **os.environ,
        **getattr(request.module, "SERVER_ENV", {}),
        "CE_TOKEN": token,
        "CONFIG_PATH": str(tmp / "config.json"),
        "CE_PLUGINS_DIR": str(tmp / "no-user-plugins"),
        "CE_MANAGED": str(tmp / "managed.json"),  # what the machine's administrator sets: the test's alone
        # no global/system git config and no hooks: the test's git is the test's alone
        "GIT_CONFIG_GLOBAL": str(tmp / "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1",
    }
    log = (tmp / "server.log").open("w")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port)]
        if getattr(request.module, "REAL_RULES", False) else [sys.executable, "-c", WITH_EVAL, str(port)],
        cwd=BACKEND, env={**env, "PYTHONPATH": str(BACKEND)}, stdout=log, stderr=subprocess.STDOUT,
    )
    try:
        wait_http(f"http://127.0.0.1:{port}/api/config", token)
        yield Server(tmp, port, proc, token)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()


@pytest.fixture
def page(browser, server):
    """A fresh page on the editor, with the sidebar up. Page errors fail the test."""
    context = browser.new_context(viewport={"width": 1400, "height": 900}, base_url=server.url)
    pg = context.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    # what the page's own rules refused (backend/guard.py: PAGES): something of the editor's is broken
    pg.on("console", lambda m: errors.append(m.text) if "Content Security Policy" in m.text else None)
    pg.goto(f"{server.url}/?token={server.token}")  # as desktop.py opens the window: the secret goes to a cookie
    pg.wait_for_selector(".ce-sidebar-tab", timeout=15000)
    assert "token" not in pg.url
    yield pg
    context.close()
    assert errors == [], f"errors in the page: {errors}"


def api(page, method: str, path: str, **kwargs):
    """A request to the server from the page's context (same base URL)."""
    res = getattr(page.request, method)(path, **kwargs)
    return res.json()


def reload(page) -> None:
    """The page again (the tree lists files created after it opened)."""
    page.reload()
    page.wait_for_selector(".ce-sidebar-tab", timeout=15000)


def wait_for(condition, timeout: float = 15) -> None:
    """Until `condition()` is true (something the server knows, not the page)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if condition():
            return
        time.sleep(0.2)
    raise AssertionError("timed out waiting for the condition")


# --- a vault of the tests' own (as Sear Steel speaks it): test_vault.py, test_served.py -----------

class Vault:
    """A vault that pairs editors: the test plays the person deciding in its page."""

    def __init__(self):
        self.pairings = {}  # device code → {"code", "decision"}
        self.keys = set()
        self.issued = 0
        self.rules = {}  # the policy its administrator set for this person
        self.skills = []  # the company's skills this person has: [{"name", "description"}]
        self.sources = ["default"]
        self.setup = {"portal": "", "assistants": ""}  # the servers it names for this person
        self.person = {"name": "Ana Souza", "email": "ana@example.com"}  # whose account approves
        self.registered = set()  # the servers with a key here ("portal", "assistants"): they trade tickets
        self.tickets = {}  # a ticket not used yet → the address it is for
        self.ask_every_time = False
        self.app = app = FastAPI()

        @app.post("/api/editor/pair", status_code=201)
        def pair(body: dict):
            n = len(self.pairings) + 1
            code = f"WDJB-MJH{'TVXZ'[n % 4]}"
            self.pairings[f"device-{n}"] = {"code": code, "decision": None, "name": body.get("name")}
            return {"device_code": f"device-{n}", "user_code": code, "verification_path": f"/?pair={code}",
                    "expires_in": 600, "interval": 1}

        @app.post("/api/editor/token")
        def token(body: dict):
            pairing = self.pairings.get(body.get("device_code"))
            if pairing is None:
                raise HTTPException(404, "Pedido de conexão não encontrado ou expirado.")
            if pairing["decision"] == "denied":
                raise HTTPException(403, "A conexão deste editor foi recusada.")
            if pairing["decision"] is None:
                return {"status": "pending", "interval": 1}
            self.issued += 1
            key = f"sse_chave-do-editor-{self.issued}"
            self.keys.add(key)
            return {"status": "approved", "token": key, "user": dict(self.person),
                    "editor": {"id": 1, "name": pairing["name"], "expires_at": "2026-12-27T12:00:00Z"}}

        @app.get("/api/editor/me")
        def me(request: Request):
            if request.headers.get("x-vault-token") not in self.keys:
                raise HTTPException(401, "Token inválido. Conecte o editor de novo.")
            return {"ok": True, "user": dict(self.person),
                    "editor": {"id": 1, "name": "Fluxa Code", "expires_at": "2026-12-27T12:00:00Z"}}

        @app.get("/api/editor/policy")
        def policy(request: Request):
            if request.headers.get("x-vault-token") not in self.keys:
                raise HTTPException(401, "Token inválido. Conecte o editor de novo.")
            return {"rules": self.rules, "sources": self.sources, "version": str(len(json.dumps(self.rules)))}

        @app.get("/api/editor/skills")
        def skills(request: Request):
            if request.headers.get("x-vault-token") not in self.keys:
                raise HTTPException(401, "Token inválido. Conecte o editor de novo.")
            return {"enabled": True, "skills": [{**skill, "version": "v1"} for skill in self.skills]}

        @app.get("/api/editor/setup")
        def setup(request: Request):
            if request.headers.get("x-vault-token") not in self.keys:
                raise HTTPException(401, "Token inválido. Conecte o editor de novo.")
            return dict(self.setup)

        @app.post("/api/editor/ticket", status_code=201)
        def ticket(body: dict, request: Request):
            if request.headers.get("x-vault-token") not in self.keys:
                raise HTTPException(401, "Token inválido. Conecte o editor de novo.")
            address = self.setup[body["service"]]
            if not address or body["service"] not in self.registered:
                raise HTTPException(404, "There is no such server for this person.")
            if self.ask_every_time and body["service"] == "assistants":
                raise HTTPException(403, "Your company asks for the code each time the editor opens.")
            new = f"stk_{secrets.token_hex(4)}"
            self.tickets[new] = address
            return {"ticket": new, "audience": address, "expires_in": 60}

        @app.post("/api/editor/logout", status_code=204)
        def logout(request: Request):
            self.keys.discard(request.headers.get("x-vault-token"))

    def decide(self, decision: str) -> None:
        for pairing in self.pairings.values():
            pairing["decision"] = pairing["decision"] or decision


@pytest.fixture(scope="module")
def vault():
    served = Vault()
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(served.app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    served.url = f"http://127.0.0.1:{port}"
    yield served
    server.should_exit = True
    thread.join(timeout=5)
