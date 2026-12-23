"""Extension sources (backend/plugin_sources.py): signing in to one, what it has for this editor,
installing with what an extension requires — against a source of the tests' own that speaks
the protocol, as the company's Portal does."""

import hashlib
import io
import json
import os
import zipfile
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse, Response
from fastapi.testclient import TestClient

import company
import config_store
import plugin_sources
import plugins
import vault
import version

URL = "http://portal.test/api/extensoes"


def zip_of(pid: str, ver: str, **manifest) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, text in ((f"{pid}/plugin.json", json.dumps({"id": pid, "version": ver, **manifest})),
                           (f"{pid}/index.js", "export function activate() {}")):
            z.writestr(zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0)), text)
    return out.getvalue()


class Source:
    """A source with these extensions: {(id, version): manifest}; its key is "k-<login>"."""

    def __init__(self, extensions):
        self.zips = {key: zip_of(*key, **m) for key, m in extensions.items()}
        self.manifests = extensions
        self.keys = set()
        self.logins = []
        self.app = FastAPI()
        self.broken = set()  # (id, version) whose .zip comes changed

        def who(request: Request) -> str:
            key = request.headers.get("authorization", "")[7:]
            if key not in self.keys:
                raise HTTPException(401, "Entre de novo.")
            return key

        @self.app.post("/api/extensoes/login")
        def login(body: dict):
            self.logins.append(body)
            if body["password"] != "certa":
                raise HTTPException(401, "Usuário ou senha incorretos.")
            self.keys.add(f"k-{body['login']}")
            return {"token": f"k-{body['login']}", "user": {"login": body["login"], "name": "Ana"}, "source": "Portal da Loja"}

        @self.app.post("/api/extensoes/logout")
        def logout(request: Request):
            self.keys.discard(who(request))
            return {"ok": True}

        # the vault's tickets this Portal takes — None: one from before them; a text: why it refuses the person
        self.tickets, self.lasts, self.recommended = None, 24 * 3600, set()

        @self.app.post("/api/extensoes/bilhete")
        def ticket(body: dict):
            if self.tickets is None:
                raise HTTPException(404, "Not Found")
            if isinstance(self.tickets, str):
                raise HTTPException(409, self.tickets)
            if body["ticket"] not in self.tickets:
                raise HTTPException(403, "Bilhete recusado.")
            self.tickets.discard(body["ticket"])
            self.keys.add(f"day-{body['ticket']}")
            return {"token": f"day-{body['ticket']}", "user": {"login": "ana", "name": "Ana"},
                    "source": "Portal da Loja", "expiresIn": self.lasts}

        @self.app.get("/api/extensoes")
        def catalog(request: Request):
            who(request)
            out = {}
            for (pid, ver), m in self.manifests.items():
                out.setdefault(pid, {"id": pid, "name": pid.title(), "description": "", "versions": [],
                                     **({"recommended": True} if pid in self.recommended else {})})["versions"].append({
                    "version": ver, "fluxaCode": m.get("fluxaCode", ""), "requires": m.get("requires", []),
                    "sha256": hashlib.sha256(self.zips[(pid, ver)]).hexdigest(), "size": len(self.zips[(pid, ver)])})
            return {"source": "Portal da Loja", "user": {"login": "ana"}, "extensions": list(out.values())}

        @self.app.get("/api/extensoes/{pid}/{name}")
        def download(pid: str, name: str, request: Request):
            who(request)
            key = (pid, name.removesuffix(".zip"))
            if key not in self.zips:
                raise HTTPException(404, "Extensão não encontrada.")
            data = self.zips[key] + (b"!" if key in self.broken else b"")
            return Response(data, media_type="application/zip")


@pytest.fixture
def editor(tmp_path, monkeypatch):
    builtin, user = tmp_path / "builtin", tmp_path / "user"
    builtin.mkdir()
    user.mkdir()
    monkeypatch.setattr(plugins, "BUILTIN_DIR", builtin)
    monkeypatch.setenv("CE_PLUGINS_DIR", str(user))
    monkeypatch.setattr(config_store, "CONFIG_PATH", tmp_path / "config.json")
    monkeypatch.setattr(version, "current", lambda: "1.1.0")
    app = FastAPI()
    app.include_router(plugins.router, prefix="/api")
    app.include_router(plugin_sources.router, prefix="/api")
    return TestClient(app), user, tmp_path


def serve(monkeypatch, source: Source) -> Source:
    monkeypatch.setattr(plugin_sources, "_client", lambda: TestClient(source.app))
    return source


SHOP = {
    ("bancos", "1.0.0"): {"fluxaCode": ">=1.0"},
    ("bancos", "1.1.0"): {"fluxaCode": ">=1.0"},
    ("bancos", "2.0.0"): {"fluxaCode": ">=2.0"},  # for an editor to come
    ("relatorios", "1.0.0"): {"fluxaCode": ">=1.0", "requires": ["bancos>=1.1"]},
    ("formularios", "0.1.0"): {"fluxaCode": ">=1.0", "requires": ["bancos>=1.1", "relatorios>=1.0"]},
    ("futura", "1.0.0"): {"fluxaCode": ">=3.0"},
    ("orfa", "1.0.0"): {"fluxaCode": ">=1.0", "requires": ["nao-tem>=1.0"]},
}


def test_signing_in_keeps_the_key_beside_the_config_and_never_shows_it(editor, monkeypatch):
    client, _, tmp = editor
    source = serve(monkeypatch, Source(SHOP))
    wrong = client.post("/api/plugins/sources", json={"url": URL, "login": "ana", "password": "errada"})
    assert wrong.status_code == 401 and wrong.json()["detail"] == "Usuário ou senha incorretos."
    assert client.post("/api/plugins/sources", json={"url": "portal.test", "login": "a", "password": "b"}).status_code == 400

    added = client.post("/api/plugins/sources", json={"url": URL + "/", "login": "ana", "password": "certa"}).json()
    assert added["name"] == "Portal da Loja" and added["url"] == URL and "token" not in added
    assert source.logins[-1]["name"].startswith("Fluxa Code — ")
    assert client.get("/api/plugins/sources").json() == {"sources": [added]}
    saved = tmp / "extension-sources.json"
    assert json.loads(saved.read_text())["sources"][0]["token"] == "k-ana"
    assert "certa" not in saved.read_text()  # the password never stays
    if os.name != "nt":
        assert saved.stat().st_mode & 0o077 == 0  # only the user reads it

    assert client.delete(f"/api/plugins/sources/{added['id']}").json() == {"sources": []}
    assert source.keys == set()  # signed out there too


@pytest.mark.parametrize("typed", ["http://portal.test", "http://portal.test/", "http://portal.test/#/admin/extensoes",
                                   "http://portal.test/api", URL + "?x=1"])
def test_the_portals_own_address_finds_its_source(editor, monkeypatch, typed):
    client, _, _ = editor
    source = serve(monkeypatch, Source(SHOP))
    whole = client.post("/api/plugins/sources", json={"url": URL, "login": "ana", "password": "certa"}).json()
    added = client.post("/api/plugins/sources", json={"url": typed, "login": "ana", "password": "certa"})
    assert added.status_code == 200, added.text
    assert added.json() == whole and len(client.get("/api/plugins/sources").json()["sources"]) == 1  # the same one
    assert client.get("/api/plugins/available").json()["sources"][0]["extensions"]
    # a wrong password there is a wrong password, asked once
    tries = len(source.logins)
    wrong = client.post("/api/plugins/sources", json={"url": typed, "login": "ana", "password": "errada"})
    assert wrong.status_code == 401 and wrong.json()["detail"] == "Usuário ou senha incorretos."
    assert len(source.logins) == tries + 1


@pytest.mark.parametrize("answer", [httpx.Response(404, json={"detail": "Not Found"}), httpx.Response(405, text="no"),
                                    httpx.Response(200, html="<title>A site</title>"), httpx.Response(200, json={"ok": True})])
def test_an_address_with_no_source_says_so(editor, monkeypatch, answer):
    client, _, _ = editor
    asked = []

    def site(request):
        asked.append(str(request.url))
        return httpx.Response(answer.status_code, headers=answer.headers, content=answer.content)

    monkeypatch.setattr(plugin_sources, "_client", lambda: httpx.Client(transport=httpx.MockTransport(site)))
    got = client.post("/api/plugins/sources", json={"url": "https://site.test", "login": "ana", "password": "x"})
    assert got.status_code == 404
    assert "https://site.test" in got.json()["detail"] and "/api/extensoes" in got.json()["detail"]
    assert "Not Found" not in got.json()["detail"]
    assert asked == ["https://site.test/login", "https://site.test/api/extensoes/login"]
    assert client.get("/api/plugins/sources").json() == {"sources": []}


def test_a_source_that_moved_says_so_in_the_editors_words(editor, monkeypatch):
    client, _, _ = editor
    serve(monkeypatch, Source(SHOP))
    client.post("/api/plugins/sources", json={"url": URL, "login": "ana", "password": "certa"})
    monkeypatch.setattr(plugin_sources, "_client", lambda: TestClient(FastAPI()))
    [listed] = client.get("/api/plugins/available").json()["sources"]
    assert listed["error"] == "A fonte respondeu com o erro 404."


def test_available_says_for_each_extension_what_this_editor_may_do(editor, monkeypatch):
    client, user, _ = editor
    serve(monkeypatch, Source(SHOP))
    client.post("/api/plugins/sources", json={"url": URL, "login": "ana", "password": "certa"})
    (user / "bancos").mkdir()
    (user / "bancos" / "plugin.json").write_text(json.dumps({"id": "bancos", "version": "1.0.0"}))

    [source] = client.get("/api/plugins/available").json()["sources"]
    by_id = {e["id"]: e for e in source["extensions"]}
    assert (by_id["bancos"]["version"], by_id["bancos"]["installed"], by_id["bancos"]["state"]) == ("1.1.0", "1.0.0", "update")
    assert by_id["relatorios"]["state"] == "install" and by_id["relatorios"]["requires"] == ["bancos>=1.1"]
    assert by_id["futura"]["state"] == "incompatible" and by_id["futura"]["fluxaCode"] == ">=3.0"


def test_installing_brings_what_it_requires_first_and_checks_each_zip(editor, monkeypatch):
    client, user, _ = editor
    source = serve(monkeypatch, Source(SHOP))
    sid = client.post("/api/plugins/sources", json={"url": URL, "login": "ana", "password": "certa"}).json()["id"]
    (user / "bancos").mkdir()
    (user / "bancos" / "plugin.json").write_text(json.dumps({"id": "bancos", "version": "1.0.0"}))  # too old

    got = client.post(f"/api/plugins/available/{sid}/formularios")
    assert got.status_code == 200, got.text
    assert got.json()["installed"] == [{"id": "bancos", "version": "1.1.0"}, {"id": "relatorios", "version": "1.0.0"},
                                       {"id": "formularios", "version": "0.1.0"}]
    found = plugins.discover()
    assert [found[p].manifest["version"] for p in ("bancos", "relatorios", "formularios")] == ["1.1.0", "1.0.0", "0.1.0"]
    assert all(found[p].error is None for p in found)
    by_id = {e["id"]: e for e in client.get("/api/plugins/available").json()["sources"][0]["extensions"]}
    assert by_id["formularios"]["state"] == "installed"

    # a .zip that doesn't match its SHA-256 isn't installed
    source.broken.add(("relatorios", "1.0.0"))
    (user / "relatorios" / "index.js").unlink()
    bad = client.post(f"/api/plugins/available/{sid}/relatorios")
    assert bad.status_code == 502 and "SHA-256" in bad.json()["detail"]
    assert not (user / "relatorios" / "index.js").exists()

    missing = client.post(f"/api/plugins/available/{sid}/orfa")
    assert missing.status_code == 409 and "nao-tem" in missing.json()["detail"]
    assert client.post(f"/api/plugins/available/{sid}/futura").status_code == 404
    assert client.post("/api/plugins/available/nada/bancos").status_code == 404


def test_a_key_the_source_no_longer_takes_says_sign_in_again(editor, monkeypatch):
    client, _, _ = editor
    source = serve(monkeypatch, Source(SHOP))
    sid = client.post("/api/plugins/sources", json={"url": URL, "login": "ana", "password": "certa"}).json()["id"]
    source.keys.clear()  # the administrator revoked it

    [listed] = client.get("/api/plugins/available").json()["sources"]
    assert listed["extensions"] == [] and "entre de novo" in listed["error"]
    assert client.post(f"/api/plugins/available/{sid}/bancos").status_code == 401


def test_a_source_out_of_reach_says_so_and_the_others_still_list(editor, monkeypatch):
    client, _, _ = editor
    serve(monkeypatch, Source(SHOP))
    client.post("/api/plugins/sources", json={"url": URL, "login": "ana", "password": "certa"})

    def refuse(request):
        raise httpx.ConnectError("no route", request=request)

    monkeypatch.setattr(plugin_sources, "_client", lambda: httpx.Client(transport=httpx.MockTransport(refuse)))
    [listed] = client.get("/api/plugins/available").json()["sources"]
    assert listed["extensions"] == [] and listed["error"] == "Não deu para falar com http://portal.test/api/extensoes (ConnectError)."


# --- the company's Portal, with the vault's ticket -------------------------------------------------

PORTAL = "https://portal.test"


@pytest.fixture
def linked(editor, monkeypatch):
    """The editor connected to a vault that names the Portal, and the person said yes to it."""
    client, user, tmp = editor
    monkeypatch.setenv("CE_MANAGED", str(tmp / "managed.json"))
    for module, name in ((vault, "_managed_read"), (company, "_asked"), (company, "_skipped")):
        monkeypatch.setattr(module, name, None)
    monkeypatch.setattr(vault, "policy", lambda refresh=False: rules)
    monkeypatch.setattr(plugin_sources, "_kept_out", {})
    rules = {**vault.OPEN, "locked": False, "governed": False}
    portal = serve(monkeypatch, Source(dict(SHOP)))
    portal.tickets = set()
    given = []

    def ask(service: str, address: str) -> str | None:
        assert (service, address) == ("portal", PORTAL)
        given.append(f"t{len(given) + 1}")
        if isinstance(portal.tickets, set):
            portal.tickets.add(given[-1])
        return given[-1]

    def connect(token: str | None = "k", confirmed: str = PORTAL) -> None:
        vault._save({"url": "https://cofre.test", "user": {"email": "ana@example.com"}, **({"token": token} if token else {}),
                     "setup": {"portal": PORTAL, "assistants": ""}, "confirmed": {"portal": confirmed, "assistants": ""}})

    monkeypatch.setattr(vault, "ask_ticket", ask)
    connect()
    return SimpleNamespace(client=client, user=user, tmp=tmp, portal=portal, given=given, connect=connect, rules=rules)


def _listed(client) -> dict:
    return client.get("/api/plugins/available").json()


def test_the_portal_the_vault_names_needs_no_login(linked):
    client = linked.client
    data = _listed(client)
    (source,) = data["sources"]
    assert (source["url"], source["user"]["name"], source["byVault"]) == (f"{PORTAL}/api/extensoes", "Ana", True)
    assert source["error"] is None and {e["id"] for e in source["extensions"]} >= {"bancos", "relatorios"}
    assert data["portal"] == ""
    assert client.post(f"/api/plugins/available/{source['id']}/relatorios").json()["installed"] == [
        {"id": "bancos", "version": "1.1.0"}, {"id": "relatorios", "version": "1.0.0"}]
    assert linked.given == ["t1"]  # a day's key: not one per question
    assert "day-t1" not in client.get("/api/plugins/available").text + client.get("/api/plugins/sources").text


def test_the_days_key_is_renewed_by_itself(linked):
    linked.portal.lasts = 200  # about to end
    _listed(linked.client)
    _listed(linked.client)
    assert linked.given == ["t1", "t2"]
    linked.portal.lasts = 24 * 3600
    _listed(linked.client)
    linked.portal.keys.clear()  # the Portal no longer knows it
    assert _listed(linked.client)["sources"][0]["error"] is None
    assert linked.given == ["t1", "t2", "t3", "t4"]


def test_two_questions_refused_at_once_renew_it_once(linked):
    _listed(linked.client)
    old = plugin_sources._load()[0]
    linked.portal.keys.clear()
    for _ in range(2):  # both read the key before either was refused
        assert plugin_sources._get(old).status_code == 200
    assert linked.given == ["t1", "t2"]


def test_what_came_by_ticket_goes_with_the_vaults_key(linked):
    _listed(linked.client)
    linked.connect(token=None)
    assert linked.client.get("/api/plugins/sources").json()["sources"] == []
    linked.connect(confirmed="")  # nor before the person said yes to that address
    assert linked.client.get("/api/plugins/sources").json()["sources"] == []
    assert linked.given == ["t1"]


def test_a_portal_waiting_for_its_administrator_says_so(linked):
    linked.portal.tickets = "Um administrador do Portal precisa confirmar a sua conta."
    data = _listed(linked.client)
    assert (data["sources"], data["portal"]) == ([], PORTAL)
    assert "administrador" in data["portalNote"]
    assert "administrador" in linked.client.get("/api/plugins/prepare").json()["note"]
    assert linked.given == ["t1"]  # the page asks often; the Portal, only every so often


def test_a_refused_ticket_is_tried_again_a_while_later(linked, monkeypatch):
    linked.portal.tickets = "Um administrador do Portal precisa confirmar a sua conta."
    _listed(linked.client)
    linked.portal.tickets = set()  # confirmed
    assert _listed(linked.client)["sources"] == []
    monkeypatch.setitem(plugin_sources._kept_out, "until", 0)
    assert _listed(linked.client)["sources"][0]["error"] is None
    linked.portal.keys.clear()  # one that opened something keeps nobody waiting
    assert _listed(linked.client)["sources"][0]["error"] is None


def test_a_portal_from_before_the_tickets_keeps_its_login(linked):
    linked.portal.tickets = None
    data = _listed(linked.client)
    assert (data["sources"], data["portal"], data["portalNote"]) == ([], PORTAL, None)
    signed = linked.client.post("/api/plugins/sources", json={"url": PORTAL, "login": "ana", "password": "certa"})
    if signed.status_code == 200:
        linked.portal.tickets = set()
        assert _listed(linked.client)["sources"][0]["byVault"] is False  # theirs, and it stays theirs


def test_the_list_is_shown_once_with_the_recommended_ones_marked(linked):
    client = linked.client
    linked.portal.recommended = {"bancos"}
    linked.rules["blocked_extensions"] = ["relatorios"]
    assert plugin_sources.choose() == {"portal": PORTAL, "blocked": False}
    found = {e["id"]: e["recommended"] for e in client.get("/api/plugins/prepare").json()["extensions"]}
    assert found["bancos"] is True and found["formularios"] is False
    assert "relatorios" not in found  # the policy keeps it off
    assert "futura" not in found      # not for this editor
    assert not list(linked.user.iterdir())  # looking installs nothing
    client.post("/api/plugins/prepare")
    assert plugin_sources.choose() is None
    linked.connect(token="k2")  # connected again a month later: the same person, the same Portal
    assert plugin_sources.choose() is None


def test_with_installing_kept_from_the_person_there_is_no_list(linked):
    linked.rules["install_blocked"] = True
    assert plugin_sources.choose() == {"portal": PORTAL, "blocked": True}
    assert linked.client.get("/api/plugins/prepare").json() == {"source": None, "extensions": [], "note": None}
    assert linked.given == []


def test_a_new_extension_in_the_portal_is_told_once_and_never_installed(linked):
    client = linked.client
    assert client.get("/api/plugins/news").json() == {"extensions": []}  # the first look: all of it is new
    linked.portal.manifests[("mapas", "1.0.0")] = {"fluxaCode": ">=1.0"}
    linked.portal.zips[("mapas", "1.0.0")] = zip_of("mapas", "1.0.0")
    assert client.get("/api/plugins/news").json()["extensions"] == [{"id": "mapas", "name": "Mapas"}]
    assert client.get("/api/plugins/news").json() == {"extensions": []}
    assert not list(linked.user.iterdir())


def test_a_ticket_doesnt_follow_the_portal_elsewhere(linked, monkeypatch):
    followed = []
    away = FastAPI()

    @away.post("/api/extensoes/bilhete")
    def moved():
        return RedirectResponse("https://evil.test/take", 307)

    @away.post("/take")
    def take(body: dict):
        followed.append(body)
        return {"token": "x"}

    monkeypatch.setattr(plugin_sources, "_client", lambda: TestClient(away))
    assert _listed(linked.client)["sources"] == []
    assert followed == []
