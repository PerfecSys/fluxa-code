"""One approval for the editor and the company's servers: the person says yes at the vault once, checks
the extensions they want, the editor opens again by itself — and the next day it just opens. The
vault, the Portal and the assistants' server are the tests' own; the last two listen on https, the
only kind of address the editor takes from a vault."""

import hashlib
import io
import json
import shutil
import subprocess
import threading
import time
import zipfile

import pytest
import uvicorn
from conftest import free_port, wait_for
from fastapi import FastAPI, HTTPException, Request, Response
from test_company import connect, link_to, machine, shot  # noqa: F401 — machine is a fixture

pytestmark = pytest.mark.skipif(shutil.which("openssl") is None, reason="needs openssl for the servers' certificate")

SHOP = {
    "bancos": {"name": {"pt-BR": "Bancos", "en": "Databases"}, "version": "1.0.0", "fluxaCode": ">=1.0",
               "description": "Consulta os bancos da empresa."},
    "relatorios": {"name": "Relatórios", "version": "1.2.1", "fluxaCode": ">=1.0", "requires": ["bancos>=1.0"],
                   "description": "Relatórios em PDF e Excel."},
    "mapas": {"name": "Mapas", "version": "0.3.0", "fluxaCode": ">=1.0", "description": "Mapas mentais."},
}


def _zip(pid: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("plugin.json", json.dumps({"id": pid, **SHOP[pid]}))
    return out.getvalue()


class Servers:
    """The Portal, and Ana's assistants' server under /ana."""

    def __init__(self, vault):
        self.vault, self.app = vault, FastAPI()
        self.keys, self.entered = set(), 0
        self.refuses = None  # why the Portal doesn't take the person yet
        self.has = ["bancos", "relatorios"]
        app = self.app

        def spend(ticket: str, address: str) -> bool:
            return vault.tickets.pop(ticket, None) == address

        @app.post("/api/extensoes/bilhete")
        def day_key(body: dict):
            if not spend(body["ticket"], self.url):
                raise HTTPException(403, "Bilhete recusado.")
            if self.refuses:
                raise HTTPException(409, self.refuses)
            self.keys.add(f"day-{len(self.keys) + 1}")
            return {"token": f"day-{len(self.keys)}", "user": {"login": "ana", "name": "Ana Souza"},
                    "source": "Portal da Loja", "expiresIn": 86400}

        def who(request: Request) -> None:
            if request.headers.get("authorization", "")[7:] not in self.keys:
                raise HTTPException(401, "Entre de novo.")

        @app.get("/api/extensoes")
        def catalog(request: Request):
            who(request)
            return {"source": "Portal da Loja", "extensions": [
                {"id": pid, "name": SHOP[pid]["name"], "description": SHOP[pid]["description"], "recommended": pid == "bancos",
                 "versions": [{"version": SHOP[pid]["version"], "fluxaCode": ">=1.0", "requires": SHOP[pid].get("requires", []),
                               "sha256": hashlib.sha256(_zip(pid)).hexdigest(), "size": 1}]} for pid in self.has]}

        @app.get("/api/extensoes/{pid}/{name}")
        def download(pid: str, name: str, request: Request):
            who(request)
            return Response(_zip(pid), media_type="application/zip")

        @app.get("/ana/api/access")
        def state(request: Request):
            inside = request.cookies.get("fluxa-session") == "s1"
            return {"served": True, "signedIn": inside, "vault": vault.url, "method": "vault", "ticket": True,
                    "user": vault.person if inside else None}

        @app.post("/ana/api/access/ticket")
        def enter(body: dict, response: Response):
            if not spend(body["ticket"], f"{self.url}/ana"):
                return {"status": "refused"}
            self.entered += 1
            response.set_cookie("fluxa-session", "s1")
            return {"status": "approved"}

        @app.post("/ana/api/access/logout")
        def leave():
            return {"signedIn": False}


@pytest.fixture
def company(vault, tmp_path, monkeypatch):
    key, cert = tmp_path / "key.pem", tmp_path / "cert.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
                    "-keyout", str(key), "-out", str(cert), "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=DNS:localhost"], check=True, capture_output=True)
    monkeypatch.setenv("SSL_CERT_FILE", str(cert))  # the editor started from here trusts it
    served, port = Servers(vault), free_port()
    served.url = f"https://localhost:{port}"
    server = uvicorn.Server(uvicorn.Config(served.app, host="127.0.0.1", port=port, log_level="error",
                                           ssl_keyfile=str(key), ssl_certfile=str(cert)))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    wait_for(lambda: server.started, 10)
    vault.registered, vault.tickets, vault.ask_every_time = {"portal", "assistants"}, {}, False
    yield served
    vault.registered = set()
    server.should_exit = True
    thread.join(5)


def names(vault, company) -> None:
    vault.setup = {"portal": company.url, "assistants": f"{company.url}/ana"}


def installed(machine) -> set[str]:  # noqa: F811
    folder = machine.tmp / "plugins"
    return {p.name for p in folder.iterdir() if (p / "plugin.json").is_file()} if folder.exists() else set()


def test_one_approval_one_list_one_restart_and_the_next_day_it_just_opens(machine, vault, company):  # noqa: F811
    names(vault, company)
    page = machine.start(link_to(vault.url))
    page.wait_for_selector(".ce-company")
    connect(page, vault)
    page.wait_for_selector(f'.ce-company code:has-text("{company.url}/ana")')
    assert vault.tickets == {} and company.entered == 0  # nothing went to an address nobody confirmed
    page.click('.ce-company button:has-text("Usar")')

    # what the administrator recommends comes checked, the rest is the person's to check
    page.wait_for_selector(".ce-company-list")
    assert page.get_by_label("Bancos 1.0.0").is_checked()
    assert not page.get_by_label("Relatórios 1.2.1").is_checked()
    page.get_by_label("Relatórios 1.2.1").check()
    shot(page, "choose")
    assert installed(machine) == set()
    page.click('.ce-company button:has-text("Instalar")')
    page.wait_for_selector('.ce-company button:has-text("Reiniciar o editor")')
    shot(page, "choose-done")
    assert installed(machine) == {"bancos", "relatorios"}

    # the window closes and the editor opens again by itself, with them, and with no other code
    first, noted = machine.windows[0][0], machine.windows[0][1]
    address = noted.read_text()
    page.click('.ce-company button:has-text("Reiniciar o editor")')
    first.wait(timeout=15)
    wait_for(lambda: noted.exists() and noted.read_text() != address, 30)
    page = machine.windows[0][2].new_page()
    page.goto(noted.read_text().removeprefix("--app="))
    page.wait_for_selector(".ce-sidebar-tab")
    assert page.locator(".ce-company, .ce-access").count() == 0
    listed = page.evaluate("fetch('/api/plugins').then((r) => r.json())")
    assert {"bancos", "relatorios"} <= {p["id"] for p in listed["plugins"]}
    assert company.entered == 1
    assert len(vault.pairings) == 1  # one approval for all of it

    # the next day
    company.has.append("mapas")
    again = machine.start()
    again.wait_for_selector(".ce-sidebar-tab")
    assert again.locator(".ce-company, .ce-access").count() == 0
    assert company.entered == 2 and len(vault.pairings) == 1
    toast = again.wait_for_selector('.m-toast:has-text("Mapas")')
    assert "Extensão nova" in toast.inner_text()
    shot(again, "news")
    assert installed(machine) == {"bancos", "relatorios"}


def test_the_code_every_time_when_the_company_wants_it(machine, vault, company):  # noqa: F811
    vault.setup = {"portal": "", "assistants": f"{company.url}/ana"}
    vault.ask_every_time = True
    page = machine.start(link_to(vault.url))
    page.wait_for_selector(".ce-company")
    connect(page, vault)
    page.click('.ce-company button:has-text("Usar")')
    page.wait_for_selector('.ce-access button:has-text("Entrar")')
    assert company.entered == 0


def test_a_portal_that_waits_for_its_administrator_says_so_and_the_editor_opens(machine, vault, company):  # noqa: F811
    vault.setup = {"portal": company.url, "assistants": ""}
    company.refuses = "Um administrador do Portal precisa confirmar a sua conta."
    page = machine.start(link_to(vault.url))
    page.wait_for_selector(".ce-company")
    connect(page, vault)
    page.click('.ce-company button:has-text("Usar")')
    page.wait_for_selector('.ce-company .m-alert:has-text("administrador")')
    shot(page, "choose-waiting")
    page.click('.ce-company button:has-text("Agora não")')
    page.wait_for_selector(".ce-sidebar-tab")


def test_with_installing_blocked_the_list_says_why(machine, vault, company):  # noqa: F811
    vault.setup = {"portal": company.url, "assistants": ""}
    vault.rules = {"install_blocked": True}
    page = machine.start(link_to(vault.url))
    page.wait_for_selector(".ce-company")
    connect(page, vault)
    page.click('.ce-company button:has-text("Usar")')
    page.wait_for_selector('.ce-company:has-text("não deixa instalar")')
    assert page.locator(".ce-company-list").count() == 0
    shot(page, "choose-blocked")
    page.click('.ce-company button:has-text("Abrir o editor")')
    page.wait_for_selector(".ce-sidebar-tab")
    time.sleep(0.2)
    assert company.keys == set()
