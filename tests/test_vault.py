"""The company's vault (backend/vault.py): connecting this editor to it by pairing, keeping
its key, reading the bundles — against a vault of the tests' own that speaks the protocol,
as Sear Steel does."""

import json
import os
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

import config_store
import vault

URL = "https://cofre.test"
ERP = {
    "KIND": "postgres", "HOST": "db.interno", "DATABASE": "erp", "USER": "ana", "PASSWORD": "senha-da-ana",
    "AI_USER": "erp_ia", "AI_PASSWORD": "senha-da-ia", "AI_DATABASE": "erp_mascarado",
}
FOLHA = {"KIND": "oracle", "HOST": "folha.interno", "USER": "ana", "PASSWORD": "senha-da-folha"}


class Vault:
    """A vault with these bundles: {name: entries}. Its keys are "sse-<n>"."""

    def __init__(self, bundles):
        self.bundles = bundles
        self.pairings = {}  # device code → {"code", "decision": None | "approved" | "denied"}
        self.keys = set()
        self.reads = []  # (name, role), as its history would have them
        self.listings = 0
        self.names = []  # how each editor introduced itself
        self.unreadable = {}  # name → the keys it can't decipher
        self.rules = {}  # the person's policy, as the administrator set it
        self.sources = ["default"]
        # the company's switch for the editor governance: None is a vault from before it existed
        # (it says nothing of it), True or False one that says so — with the key and each policy
        self.governance = None
        self.policy_asked = 0
        self.skills = {}  # the person's skills: name → {"description", "body"}
        self.knows_skills = True  # False: a vault from before the skills
        self.skills_asked = 0
        self.texts_read = []  # the skills whose text was asked for
        self.events = []  # what the editors told it the assistants did
        self.dropped = 0  # and what they sent while its governance was off
        self.refuse_events = False
        self.verification_path = "/?pair={code}"
        self.person = {"name": "Ana", "email": "ana@example.com"}  # whose account approves the next request
        # the company's servers, for the tickets: where each is for this person, and their keys
        self.servers, self.services = {}, {}  # {"assistants": address…}, {key: "assistants"…}
        self.tickets, self.ask_every_time, self.tickets_asked = {}, False, 0  # ticket → (service, address, person)
        self.derived = {}  # the assistants' server's own key, one at a time: {id: key}
        self.strangers = 0  # the requests with a key it doesn't know: failures in its history
        self.app = app = FastAPI()

        def key(request: Request) -> str:
            token = request.headers.get("x-vault-token", "")
            if token not in self.keys:
                self.strangers += 1
                raise HTTPException(401, "Token inválido. Conecte o editor de novo.")
            return token

        @app.post("/api/editor/pair", status_code=201)
        def pair(body: dict):
            self.names.append(body.get("name"))
            n = len(self.pairings) + 1
            code = f"BCDF-GHJ{'KLMNPQRSTVWXZ'[n]}"
            self.pairings[f"device-{n}"] = {"code": code, "decision": None}
            return {"device_code": f"device-{n}", "user_code": code, "expires_in": 600, "interval": 3,
                    "verification_path": self.verification_path.format(code=code)}

        @app.post("/api/editor/token")
        def token(body: dict):
            pairing = self.pairings.get(body.get("device_code"))
            if pairing is None:
                raise HTTPException(404, "Pedido de conexão não encontrado ou expirado.")
            if pairing["decision"] == "denied":
                del self.pairings[body["device_code"]]
                raise HTTPException(403, "A conexão deste editor foi recusada.")
            if pairing["decision"] is None:
                return {"status": "pending", "interval": 3}
            del self.pairings[body["device_code"]]
            new = f"sse-{len(self.keys) + 1}"
            self.keys.add(new)
            said = {} if self.governance is None else {"governance": self.governance}
            return {"status": "approved", "token": new, "user": dict(self.person), **said,
                    "editor": {"id": 7, "name": self.names[-1], "expires_at": "2026-12-27T12:00:00Z"}}

        @app.post("/api/editor/ticket", status_code=201)
        def ticket(body: dict, request: Request):
            key(request)
            self.tickets_asked += 1
            if self.ask_every_time and body["service"] == "assistants":
                raise HTTPException(403, "o código a cada abertura")
            if not self.servers.get(body["service"]) or body["service"] not in self.services.values():
                raise HTTPException(404, "There is no such server for this person.")
            new = f"stk-{self.tickets_asked}"
            self.tickets[new] = (body["service"], self.servers[body["service"]], dict(self.person))
            return {"ticket": new, "audience": self.servers[body["service"]], "expires_in": 60}

        @app.post("/api/editor/ticket/redeem")
        def redeem(body: dict, request: Request):
            kind = self.services.get(request.headers.get("x-vault-token", ""))
            if kind is None:
                raise HTTPException(401, "Invalid server key.")
            spent = self.tickets.pop(body["ticket"], None)
            if spent is None or spent[:2] != (kind, body["address"]):
                raise HTTPException(404, "This ticket is not valid.")
            new = f"sse-derived-{self.tickets_asked}"
            replaced = list(self.derived)
            self.keys.difference_update(self.derived.values())
            self.derived = {100 + self.tickets_asked: new}
            self.keys.add(new)
            self.names.append(body.get("name"))
            return {"status": "approved", "token": new, "user": spent[2], "replaced": replaced,
                    "editor": {"id": 100 + self.tickets_asked, "name": body.get("name"), "expires_at": "2026-12-27T12:00:00Z"}}

        @app.get("/api/editor/me")
        def me(request: Request):
            key(request)
            return {"ok": True, "user": {"name": "Ana Maria", "email": "ana@example.com"},
                    "editor": {"id": 7, "name": self.names[-1], "expires_at": "2026-12-27T12:00:00Z"}}

        @app.get("/api/editor/bundles")
        def listing(request: Request):
            key(request)
            self.listings += 1
            return [{"name": name, "description": "", "environment": "staging", "expired": False,
                     "kind": (entries.get("KIND") or "").lower() or None,
                     "assistant": any(k.startswith("AI_") for k in entries)}
                    for name, entries in sorted(self.bundles.items())]

        @app.get("/api/editor/bundles/{name}")
        def bundle(name: str, request: Request, role: str = "person"):
            key(request)
            entries = self.bundles.get(name)
            if entries is None:
                raise HTTPException(404, "Pacote de credenciais não encontrado.")
            ai = {k[3:]: v for k, v in entries.items() if k.startswith("AI_")}
            if role == "assistant":
                if not ai:
                    raise HTTPException(403, "Este pacote não tem conta para o assistente de IA.")
                side = {**{k: v for k, v in entries.items() if not k.startswith("AI_") and k not in ("USER", "PASSWORD")}, **ai}
            else:
                side = {k: v for k, v in entries.items() if not k.startswith("AI_")}
            self.reads.append((name, role))
            unreadable = self.unreadable.get(name, [])
            return {"name": name, "role": role, "undecryptable": unreadable,
                    "entries": {k: v for k, v in side.items() if k not in unreadable}}

        @app.get("/api/editor/policy")
        def policy(request: Request):
            key(request)
            self.policy_asked += 1
            self.rules_known = request.headers.get("x-editor-rules")  # what the editor says it runs
            if self.governance is False:  # whatever is written there: no rule to give
                return {"enabled": False, "rules": {}, "sources": [], "version": "v0"}
            said = {} if self.governance is None else {"enabled": True}
            return {"rules": self.rules, "sources": self.sources, "version": f"v{len(json.dumps(self.rules))}", **said}

        def said(name: str) -> dict:
            skill = self.skills[name]
            return {"name": name, "description": skill["description"],
                    "version": f"v{len(skill['body'])}-{len(skill['description'])}"}

        @app.get("/api/editor/skills")
        def skills(request: Request):
            key(request)
            if not self.knows_skills:
                raise HTTPException(404, "Not Found")
            self.skills_asked += 1
            if self.governance is False:
                return {"enabled": False, "skills": []}
            return {"enabled": True, "skills": [said(name) for name in sorted(self.skills)]}

        @app.get("/api/editor/skills/{name}")
        def skill(name: str, request: Request):
            key(request)
            if not self.knows_skills or self.governance is False or name not in self.skills:
                raise HTTPException(404, "Skill not found.")
            self.texts_read.append(name)
            return {**said(name), "body": self.skills[name]["body"]}

        @app.post("/api/editor/events")
        def events(body: dict, request: Request):
            key(request)
            if self.refuse_events:
                raise HTTPException(422, "Evento inválido.")
            if self.governance is False:  # it keeps none
                self.dropped += len(body["events"])
                return {"recorded": 0}
            self.events += body["events"]
            return {"recorded": len(body["events"])}

        @app.post("/api/editor/logout", status_code=204)
        def logout(request: Request):
            self.keys.discard(key(request))

    def decide(self, decision: str) -> None:
        for pairing in self.pairings.values():
            pairing["decision"] = decision


@pytest.fixture
def editor(tmp_path, monkeypatch):
    monkeypatch.setattr(config_store, "CONFIG_PATH", tmp_path / "config.json")
    monkeypatch.setattr(vault, "_pairing", None)
    monkeypatch.setattr(vault, "_listing", None)
    monkeypatch.setattr(vault, "_policy_asked", None)
    monkeypatch.setattr(vault, "_skills_asked", None)
    monkeypatch.setattr(vault, "_skill_texts", {})
    monkeypatch.setattr(vault, "_managed_read", None)
    monkeypatch.setenv("CE_MANAGED", str(tmp_path / "managed.json"))  # never the machine's own
    vault._events.clear()
    opened = []
    monkeypatch.setattr(vault, "open_url", opened.append)
    app = FastAPI()
    app.include_router(vault.router, prefix="/api")
    return TestClient(app), tmp_path, opened


def serve(monkeypatch, served: Vault) -> Vault:
    monkeypatch.setattr(vault, "_client", lambda: TestClient(served.app))
    return served


def connect(client, served: Vault) -> None:
    assert client.post("/api/vault/pair", json={"url": URL}).status_code == 200
    served.decide("approved")
    assert client.post("/api/vault/pair/poll").json()["status"] == "approved"


def test_pairing_shows_a_code_opens_the_vault_and_keeps_only_the_key(editor, monkeypatch):
    client, tmp, opened = editor
    served = serve(monkeypatch, Vault({"erp": ERP}))
    assert client.get("/api/vault").json() == {
        "url": "", "connected": False, "user": None, "editor": None, "pairing": None, "managed": None,
        "policy": {**vault.OPEN, "locked": False, "sources": [], "known": True, "governed": False},  # no vault: no rule
        "skills": []}

    asked = client.post("/api/vault/pair", json={"url": f" {URL}/ "})
    assert asked.status_code == 200, asked.text
    answer = asked.json()
    assert answer == {"userCode": "BCDF-GHJL", "verificationUrl": f"{URL}/?pair=BCDF-GHJL", "interval": 3, "opened": True}
    assert opened == [f"{URL}/?pair=BCDF-GHJL"]  # the person approves in the browser, not here
    assert "device-1" not in asked.text  # what turns into the key never reaches the page
    assert served.names == [vault._editor_name()] and served.names[0].startswith("Fluxa Code — ")

    # while the person hasn't decided: nothing is kept
    assert client.post("/api/vault/pair/poll").json() == {"status": "pending"}
    assert client.get("/api/vault").json()["pairing"]["userCode"] == "BCDF-GHJL"
    assert not (tmp / "vault.json").exists()

    served.decide("approved")
    done = client.post("/api/vault/pair/poll")
    answer = done.json()
    assert (answer["status"], answer["url"], answer["connected"]) == ("approved", URL, True)
    assert answer["user"] == {"name": "Ana", "email": "ana@example.com"}
    assert answer["editor"] == {"id": 7, "name": served.names[0], "expires_at": "2026-12-27T12:00:00Z"}
    assert answer["policy"]["known"] and served.policy_asked == 1  # the policy is asked for at once
    assert "sse-1" not in done.text and "sse-1" not in client.get("/api/vault").text
    saved = tmp / "vault.json"
    assert json.loads(saved.read_text())["token"] == "sse-1"
    if os.name != "nt":
        assert saved.stat().st_mode & 0o077 == 0  # only the user reads it
    assert client.post("/api/vault/pair/poll").json()["status"] == "none"  # nothing left to ask


def test_a_refused_or_expired_request_keeps_nothing(editor, monkeypatch):
    client, tmp, _ = editor
    served = serve(monkeypatch, Vault({}))
    client.post("/api/vault/pair", json={"url": URL})
    served.decide("denied")
    assert client.post("/api/vault/pair/poll").json() == {"status": "denied"}
    assert client.get("/api/vault").json()["pairing"] is None

    client.post("/api/vault/pair", json={"url": URL})
    served.pairings.clear()  # it expired there
    assert client.post("/api/vault/pair/poll").json() == {"status": "expired"}

    client.post("/api/vault/pair", json={"url": URL})
    monkeypatch.setattr(vault.time, "monotonic", lambda: 10 ** 9)  # …or here, with the page left open
    assert client.post("/api/vault/pair/poll").json() == {"status": "expired"}

    client.post("/api/vault/pair", json={"url": URL})
    assert client.delete("/api/vault/pair").json()["status"] == "none"  # the person gave up
    assert client.get("/api/vault").json()["pairing"] is None
    assert not (tmp / "vault.json").exists() and not client.get("/api/vault").json()["connected"]


def test_only_a_page_of_the_vault_itself_is_ever_opened(editor, monkeypatch):
    client, _, opened = editor
    served = serve(monkeypatch, Vault({}))
    for bad in ("cofre.test", "ftp://cofre.test", "https://", "https://ana:senha@cofre.test"):
        assert client.post("/api/vault/pair", json={"url": bad}).status_code == 400, bad
    served.verification_path = "@evil.test/?pair={code}"  # would read as https://cofre.test@evil.test
    assert client.post("/api/vault/pair", json={"url": URL}).status_code == 502
    served.verification_path = "https://evil.test/?pair={code}"
    assert client.post("/api/vault/pair", json={"url": URL}).status_code == 502
    assert opened == []

    # no browser to call: the page still gets the address, to open by hand
    served.verification_path = "/?pair={code}"

    def no_browser(url):
        raise HTTPException(501, "sem navegador")
    monkeypatch.setattr(vault, "open_url", no_browser)
    assert client.post("/api/vault/pair", json={"url": URL}).json()["opened"] is False


def test_bundles_come_without_values_and_each_side_is_read_on_its_own(editor, monkeypatch):
    client, tmp, _ = editor
    served = serve(monkeypatch, Vault({"erp": ERP, "folha": FOLHA}))
    assert vault.bundles() == [] and not vault.connected()  # not connected: nothing, and no call
    with pytest.raises(vault.VaultError) as not_connected:
        vault.read("erp")
    assert not_connected.value.status == 401
    connect(client, served)

    listed = vault.bundles()
    assert [(b["name"], b["kind"], b["assistant"]) for b in listed] == [("erp", "postgres", True), ("folha", "oracle", False)]
    assert "senha" not in json.dumps(listed)
    vault.bundles()
    assert served.listings == 1  # the panels ask often: the list is kept for a few seconds
    vault.bundles(refresh=True)
    assert served.listings == 2

    assert vault.read("erp") == {k: v for k, v in ERP.items() if not k.startswith("AI_")}
    assert vault.read("erp", "assistant") == {
        "KIND": "postgres", "HOST": "db.interno", "DATABASE": "erp_mascarado", "USER": "erp_ia", "PASSWORD": "senha-da-ia"}
    assert served.reads == [("erp", "person"), ("erp", "assistant")]  # asked each time: the vault's history has them
    assert "senha" not in (tmp / "vault.json").read_text()  # a bundle's values are never written

    # what the vault refuses comes with its own words
    with pytest.raises(vault.VaultError) as refused:
        vault.read("folha", "assistant")
    assert refused.value.status == 403 and "assistente" in str(refused.value)
    with pytest.raises(vault.VaultError) as missing:
        vault.read("nao-tem")
    assert missing.value.status == 404
    served.unreadable["erp"] = ["PASSWORD"]
    with pytest.raises(vault.VaultError) as half:
        vault.read("erp")  # half a connection opens nothing
    assert "PASSWORD" in str(half.value) and "erp" in str(half.value)


def test_a_key_the_vault_no_longer_takes_is_forgotten(editor, monkeypatch):
    client, tmp, _ = editor
    served = serve(monkeypatch, Vault({"erp": ERP}))
    connect(client, served)
    assert vault.bundles()
    served.keys.clear()  # the password changed there, or an administrator disconnected this editor

    with pytest.raises(vault.VaultError) as gone:
        vault.read("erp")
    assert gone.value.status == 401
    after = client.get("/api/vault").json()
    assert (after["url"], after["connected"], after["user"], after["pairing"]) == (URL, False, None, None)
    assert json.loads((tmp / "vault.json").read_text()) == {"url": URL}  # the address stays, to connect again
    assert vault.bundles() == []


def test_checking_follows_what_the_vault_says_of_this_editor(editor, monkeypatch):
    client, _, _ = editor
    served = serve(monkeypatch, Vault({}))
    assert client.get("/api/vault/check").json()["connected"] is False
    connect(client, served)
    assert client.get("/api/vault/check").json()["user"]["name"] == "Ana Maria"  # renamed there
    served.keys.clear()
    assert client.get("/api/vault/check").json()["connected"] is False


def test_disconnecting_signs_out_there_and_forgets_the_key(editor, monkeypatch):
    client, tmp, _ = editor
    served = serve(monkeypatch, Vault({"erp": ERP}))
    connect(client, served)
    vault.bundles()
    out = client.delete("/api/vault").json()
    assert (out["url"], out["connected"], out["user"], out["editor"]) == (URL, False, None, None)
    assert out["policy"] == {**vault.OPEN, "locked": False, "sources": [], "known": True,
                             "governed": False}  # no vault: no rule again
    assert served.keys == set()  # signed out there too
    assert json.loads((tmp / "vault.json").read_text()) == {"url": URL}
    assert vault.bundles() == []

    connect(client, served)

    def down():
        raise httpx.ConnectError("sem rede")
    monkeypatch.setattr(vault, "_client", down)
    assert client.delete("/api/vault").json()["connected"] is False  # out of reach: forgotten here anyway


def test_an_unreachable_vault_says_so(editor, monkeypatch):
    client, _, _ = editor
    served = serve(monkeypatch, Vault({"erp": ERP}))
    connect(client, served)

    def down():
        raise httpx.ConnectError("sem rede")
    monkeypatch.setattr(vault, "_client", down)
    monkeypatch.setattr(vault, "_listing", None)
    with pytest.raises(vault.VaultError) as unreachable:
        vault.bundles()
    assert URL in str(unreachable.value) and unreachable.value.status == 502
    assert client.get("/api/vault").json()["connected"] is True  # the key stays: the vault may come back
    asked = client.post("/api/vault/pair", json={"url": URL})
    assert asked.status_code == 502 and URL in asked.json()["detail"]


# --- the policy this editor obeys ----------------------------------------------------------------

# what the machine's file says with the vault's address alone: nothing else closed
MACHINE = {"url": URL, "required": False, "terminal": True, "install": True, "workspace": None, "server": None,
           "assistants": "", "policy": None}

STRICT = {"blocked_extensions": ["codex"], "assistant_connections": "vault", "assistant_reads_ask": True,
          "assistant_max_rows": 50}


def test_the_policy_comes_from_the_vault_and_its_last_answer_stands_when_it_is_out_of_reach(editor, monkeypatch):
    client, tmp, _ = editor
    served = serve(monkeypatch, Vault({}))
    assert vault.policy() == {**vault.OPEN, "locked": False, "sources": [], "known": True, "governed": False}
    assert not vault.blocked("codex")

    served.rules, served.sources = STRICT, ["Desenvolvimento"]
    connect(client, served)
    assert vault.policy() == {**vault.OPEN, **STRICT, "locked": False, "sources": ["Desenvolvimento"], "known": True,
                              "governed": True}
    assert vault.blocked("codex") and not vault.blocked("claude-code")
    asked = served.policy_asked
    vault.policy(), vault.blocked("codex"), client.get("/api/vault")
    assert served.policy_asked == asked  # asked once a minute, not at every question
    assert client.get("/api/vault").json()["policy"]["assistant_max_rows"] == 50

    # the administrator changed it: the next asking brings the new rules
    served.rules = {**STRICT, "blocked_extensions": ["codex", "claude-code"], "assistant_max_rows": "muitas"}
    assert vault.policy(refresh=True)["blocked_extensions"] == ["claude-code", "codex"]
    assert vault.policy()["assistant_max_rows"] == 0  # a rule it can't read is the editor's own default

    # the vault out of reach — even after the editor opens again: the last policy stands, never none
    def down():
        raise httpx.ConnectError("sem rede")
    monkeypatch.setattr(vault, "_client", down)
    monkeypatch.setattr(vault, "_policy_asked", None)
    assert vault.policy()["assistant_connections"] == "vault" and vault.blocked("codex")
    assert json.loads((tmp / "vault.json").read_text())["policy"]["sources"] == ["Desenvolvimento"]


def test_a_vault_that_never_gave_a_policy_gets_the_careful_rules(editor, monkeypatch):
    client, _, _ = editor
    served = serve(monkeypatch, Vault({}))
    client.post("/api/vault/pair", json={"url": URL})
    served.decide("approved")
    real = vault._ask

    def no_policy(path, **kwargs):
        if path == "/api/editor/policy":
            raise vault.VaultError("fora do ar")
        return real(path, **kwargs)
    monkeypatch.setattr(vault, "_ask", no_policy)
    assert client.post("/api/vault/pair/poll").json()["policy"]["known"] is False
    rules = vault.policy()
    assert (rules["assistant_connections"], rules["assistant_reads_ask"]) == ("vault", True)
    assert rules["blocked_extensions"] == [] and not rules["locked"]

    monkeypatch.setattr(vault, "_ask", real)  # it answers, and what it says is what holds
    assert vault.policy(refresh=True) == {**vault.OPEN, "locked": False, "sources": ["default"], "known": True,
                                          "governed": True}


def test_connecting_again_asks_for_the_policy_at_once(editor, monkeypatch):
    client, _, _ = editor
    served = serve(monkeypatch, Vault({}))
    connect(client, served)
    client.delete("/api/vault")
    served.rules = STRICT  # the rules changed while the editor was away
    connect(client, served)  # within the same minute — and the vault may give the same key again
    assert vault.policy()["known"] and vault.blocked("codex")


def test_the_policy_goes_with_the_key(editor, monkeypatch):
    client, tmp, _ = editor
    served = serve(monkeypatch, Vault({}))
    served.rules = STRICT
    connect(client, served)
    assert vault.blocked("codex")
    served.keys.clear()  # disconnected there
    assert vault.policy(refresh=True) == {**vault.OPEN, "locked": False, "sources": [], "known": True,
                                          "governed": False}
    assert "policy" not in json.loads((tmp / "vault.json").read_text())

    connect(client, served)
    client.delete("/api/vault")  # …or here
    assert not vault.blocked("codex") and "policy" not in json.loads((tmp / "vault.json").read_text())


def test_the_machines_administrator_sets_the_vault_and_may_require_it(editor, monkeypatch):
    client, tmp, opened = editor
    served = serve(monkeypatch, Vault({}))
    assert vault.managed() is None
    (tmp / "managed.json").write_text("isto não é json")
    assert vault.managed() is None  # a file it can't read sets nothing
    (tmp / "managed.json").write_text(json.dumps({"vault": "cofre.test"}))
    assert vault.managed() is None  # nor an address that isn't one

    (tmp / "managed.json").write_text(json.dumps({"vault": f"{URL}/", "required": True}))
    assert vault.managed() == {**MACHINE, "required": True}
    page = client.get("/api/vault").json()
    assert page["managed"] == {**MACHINE, "required": True} and page["url"] == URL
    assert page["policy"]["locked"] is True  # nobody connected: locked
    assert vault.blocked("bancos") and vault.blocked("qualquer-uma")  # no extension answers

    # the editor connects only to the machine's vault, whatever address is asked for
    client.post("/api/vault/pair", json={"url": "https://outro-cofre.test"})
    assert opened[-1].startswith(f"{URL}/?pair=")
    served.decide("approved")
    assert client.post("/api/vault/pair/poll").json()["policy"]["locked"] is False
    assert not vault.blocked("bancos")

    client.delete("/api/vault")  # disconnected: locked again
    assert vault.policy()["locked"] is True

    (tmp / "managed.json").write_text(json.dumps({"vault": URL}))  # the vault set, not required
    assert vault.policy()["locked"] is False and client.get("/api/vault").json()["url"] == URL


def test_the_everyday_exe_reads_the_machines_file_whatever_the_person_sets(editor, monkeypatch):
    """`set CE_MANAGED=x` (or `set PROGRAMDATA=x`) before FluxaCode.exe would open it outside the
    company's file: the released exe never takes them. The tests and the labs, from the code or a
    test build, point CE_MANAGED at theirs."""
    _client, tmp, _opened = editor
    mine = tmp / "managed.json"  # what the editor fixture points CE_MANAGED at
    monkeypatch.setattr(vault.sys, "frozen", True, raising=False)
    monkeypatch.setenv("CE_APP_NAME", "FluxaCode")
    assert vault._managed_path() != mine
    if os.name != "nt":
        assert vault._managed_path() == vault.Path("/etc/fluxa-code/managed.json")
    monkeypatch.setenv("CE_APP_NAME", "FluxaCodeTeste")  # a test build
    assert vault._managed_path() == mine
    monkeypatch.setattr(vault.sys, "frozen", False)  # the code
    monkeypatch.setenv("CE_APP_NAME", "FluxaCode")
    assert vault._managed_path() == mine


@pytest.mark.skipif(os.name != "nt", reason="Windows' ProgramData")
def test_on_windows_the_file_is_in_windows_own_programdata_one_per_build(monkeypatch, tmp_path):
    monkeypatch.delenv("CE_MANAGED", raising=False)
    monkeypatch.setenv("PROGRAMDATA", str(tmp_path))
    monkeypatch.setattr(vault.sys, "frozen", True, raising=False)
    monkeypatch.setenv("CE_APP_NAME", "FluxaCode")
    everyday = vault._managed_path()
    assert everyday.parts[-2:] == ("FluxaCode", "managed.json") and tmp_path not in everyday.parents
    monkeypatch.setenv("CE_APP_NAME", "FluxaCodeTeste")
    assert vault._managed_path() == everyday.parent.parent / "FluxaCodeTeste" / "managed.json"


# --- what the assistants did, told to the vault ---------------------------------------------------

def test_what_the_assistants_did_goes_to_the_vault_in_batches_without_content(editor, monkeypatch):
    client, _, _ = editor
    served = serve(monkeypatch, Vault({}))
    monkeypatch.setattr(vault, "_send_forever", lambda: None)  # the test sends when it says
    vault.record("bancos_consultar", "claude-code")
    assert not vault._events  # an editor with no vault notes nothing

    connect(client, served)
    vault.record("bancos_consultar", "claude-code", facts={"connection": "erp", "rows": 42, "linhas": [{"cpf": "123"}]})
    vault.record("bancos_executar", "codex", ok=False, blocked=True, facts={"connection": "folha"})
    assert vault.flush() == 2 and vault.flush() == 0
    first, second = served.events
    assert first["assistant"] == "claude-code" and first["tool"] == "bancos_consultar" and first["ok"] is True
    assert first["facts"] == {"connection": "erp", "rows": 42}  # plain facts only: a structure never goes
    assert first["at"].endswith("+00:00")
    assert (second["ok"], second["blocked"], second["facts"]) == (False, True, {"connection": "folha"})

    for n in range(250):
        vault.record("bancos_consultar", "claude-code", facts={"n": n})
    assert vault.flush() == 250 and len(served.events) == 252  # 100 at a time

    # out of reach: they wait (the oldest give way past the limit); refused as they are: dropped
    def down():
        raise httpx.ConnectError("sem rede")
    working = vault._client
    monkeypatch.setattr(vault, "_client", down)
    for n in range(vault.EVENTS_KEPT + 10):
        vault.record("bancos_consultar", facts={"n": n})
    assert vault.flush() == 0 and len(vault._events) == vault.EVENTS_KEPT
    assert vault._events[0]["facts"] == {"n": 10}
    monkeypatch.setattr(vault, "_client", working)
    served.refuse_events = True
    assert vault.flush() == 0 and not vault._events

    served.refuse_events = False
    vault.record("bancos_consultar")
    served.keys.clear()  # no longer this vault's editor: nothing to tell it
    assert vault.flush() == 0 and not vault._events and not vault.connected()


# --- what a message to an assistant may not carry --------------------------------------------

PROMPT_RULES = {"prompt_detectors": ["cpf", "secret", "inventado"], "prompt_terms": ["Projeto Atlas", "  "]}


# --- the company's switch: the governance is turned on in the vault, or there is none ---------

UNGOVERNED = {**vault.OPEN, "locked": False, "sources": [], "known": True, "governed": False}


def test_a_vault_whose_company_left_the_governance_off_gives_connections_and_no_rule(editor, monkeypatch):
    """Not every company that keeps its connections in the vault wants rules over the editor."""
    client, tmp, _ = editor
    served = serve(monkeypatch, Vault({"erp-homologacao": ERP}))
    monkeypatch.setattr(vault, "_send_forever", lambda: None)
    served.governance = False
    served.rules = {**STRICT, **PROMPT_RULES, "terminal_blocked": True}  # written there, and not in force
    connect(client, served)
    assert vault.policy() == UNGOVERNED == client.get("/api/vault").json()["policy"]
    assert not vault.blocked("codex") and vault.allows("terminal")
    assert vault.check_prompt("CPF 529.982.247-25", "claude-code") == []
    assert [b["name"] for b in vault.bundles()] == ["erp-homologacao"]  # the connections are the vault's all the same
    # and nothing the assistants do is told
    vault.record("bancos_consultar", "claude-code", facts={"connection": "erp", "rows": 42})
    assert not vault._events and vault.flush() == 0
    assert (served.events, served.dropped) == ([], 0)

    # the administrator turns it on: the next asking brings the rules, and the telling starts
    served.governance = True
    on = vault.policy(refresh=True)
    assert (on["governed"], on["sources"], on["terminal_blocked"]) == (True, ["default"], True)
    assert vault.blocked("codex") and not vault.allows("terminal")
    assert vault.check_prompt("CPF 529.982.247-25", "claude-code") == ["cpf"]
    vault.record("bancos_consultar", "claude-code")
    assert vault.flush() == 2 and [e["tool"] for e in served.events] == ["panel", "bancos_consultar"]

    # …and off again: the rules go, and what was waiting to be told is nobody's
    vault.record("bancos_consultar", "claude-code")
    served.governance = False
    assert vault.policy(refresh=True) == UNGOVERNED
    assert not vault._events and vault.flush() == 0 and served.dropped == 0
    assert json.loads((tmp / "vault.json").read_text())["policy"]["enabled"] is False  # kept: it holds out of reach too


def test_the_careful_rules_are_for_a_vault_that_governs(editor, monkeypatch):
    """Connected, and the vault never said what the policy is: one that said, with the key, that
    its company left the governance off is taken at its word — no rule in the meantime."""
    client, _, _ = editor
    served = serve(monkeypatch, Vault({}))
    monkeypatch.setattr(vault, "_send_forever", lambda: None)
    real = vault._ask

    def no_policy(path, **kwargs):
        if path == "/api/editor/policy":
            raise vault.VaultError("fora do ar")
        return real(path, **kwargs)
    monkeypatch.setattr(vault, "_ask", no_policy)

    served.governance = False
    client.post("/api/vault/pair", json={"url": URL})
    served.decide("approved")
    page = client.post("/api/vault/pair/poll").json()
    assert page["status"] == "approved" and page["policy"] == UNGOVERNED
    assert vault.check_prompt("CPF 529.982.247-25, ana@empresa.com.br") == [] and not vault._events

    client.delete("/api/vault")
    served.governance = True  # one that governs — as one that says nothing of it: careful until it answers
    client.post("/api/vault/pair", json={"url": URL})
    served.decide("approved")
    page = client.post("/api/vault/pair/poll").json()
    assert (page["policy"]["known"], page["policy"]["governed"]) == (False, True)
    assert vault.check_prompt("CPF 529.982.247-25") == ["cpf"]


def test_a_message_the_policy_forbids_is_held_and_noted_without_its_text(editor, monkeypatch):
    client, _, _ = editor
    served = serve(monkeypatch, Vault({}))
    monkeypatch.setattr(vault, "_send_forever", lambda: None)
    assert vault.check_prompt("CPF 529.982.247-25") == []  # no vault: the free editor checks nothing

    served.rules = PROMPT_RULES
    connect(client, served)
    rules = vault.policy()
    assert (rules["prompt_detectors"], rules["prompt_terms"]) == (["cpf", "secret"], ["Projeto Atlas"])
    assert vault.check_prompt("refatore o módulo de pedidos", "claude-code") == []
    assert vault.check_prompt("o cliente 529.982.247-25 do projeto atlas", "claude-code") == ["cpf", "term"]
    assert vault.check_prompt("e-mail ana@empresa.com.br", "codex") == []  # e-mail isn't in this policy
    assert vault.flush() == 1
    (event,) = served.events
    assert event == {"at": event["at"], "assistant": "claude-code", "tool": "panel", "ok": False,
                     "blocked": True, "facts": {"reason": "cpf,term"}, "kind": "prompt"}
    assert "529" not in json.dumps(served.events) and "atlas" not in json.dumps(served.events).lower()
    refusal = vault.prompt_refusal(["cpf", "term"])
    assert "CPF" in refusal and "529" not in refusal


def test_a_rule_the_company_wrote_holds_a_message_and_is_withheld_from_what_an_assistant_reads(editor, monkeypatch):
    client, _, _ = editor
    served = serve(monkeypatch, Vault({}))
    monkeypatch.setattr(vault, "_send_forever", lambda: None)
    served.rules = {"prompt_detectors": ["cpf"], "prompt_patterns": [
        {"name": "ID do cliente", "pattern": r"\bCLI-\d{6}\b"}, {"name": "sem expressão"}, "torto"]}
    connect(client, served)
    # the editor told the vault which of the later rules it runs
    assert served.rules_known == "prompt_rules_on_reads,prompt_patterns,skills"
    assert vault.policy()["prompt_patterns"] == [{"name": "ID do cliente", "pattern": r"\bCLI-\d{6}\b"}]

    assert vault.check_prompt("refatore o envio", "claude-code") == []
    assert vault.check_prompt("o CLI-123456, CPF 529.982.247-25", "claude-code") == ["cpf", "rule:ID do cliente"]
    assert vault.flush() == 1
    (event,) = served.events
    assert event["facts"] == {"reason": "cpf,rule:ID do cliente"} and "123456" not in json.dumps(served.events)
    refusal = vault.prompt_refusal(["cpf", "rule:ID do cliente"])
    assert "ID do cliente (regra da empresa)" in refusal and "CPF" in refusal and "123456" not in refusal

    read, names = vault.withhold("     7\tcliente = 'CLI-123456'", r"\s*\d+\t")
    assert read == "     7\tcliente = '⟦withheld by the company's policy: ID do cliente⟧'"
    assert names == ["rule:ID do cliente"]
    # the detectors and the terms are the message's — until the policy says they hold on what is read too
    assert vault.withhold("CPF 529.982.247-25") == ("CPF 529.982.247-25", [])
    served.rules = {**served.rules, "prompt_terms": ["Projeto Atlas"], "prompt_rules_on_reads": True}
    assert vault.policy(refresh=True)["prompt_rules_on_reads"] is True
    read, names = vault.withhold("CPF 529.982.247-25 do CLI-123456, no projeto atlas")
    assert read == ("CPF ⟦withheld by the company's policy: CPF⟧ do ⟦withheld by the company's policy: ID do cliente⟧, "
                    "no ⟦withheld by the company's policy: forbidden term⟧")
    assert names == ["cpf", "term", "rule:ID do cliente"]
    assert vault.withhold("ana@empresa.com.br") == ("ana@empresa.com.br", [])  # a detector the policy doesn't name

    client.delete("/api/vault")
    assert vault.withhold("CLI-123456") == ("CLI-123456", [])  # no vault, no rule: the free editor


def test_a_vault_that_never_gave_a_policy_holds_every_kind_of_data(editor, monkeypatch):
    client, _, _ = editor
    served = serve(monkeypatch, Vault({}))
    client.post("/api/vault/pair", json={"url": URL})
    served.decide("approved")
    real = vault._ask

    def no_policy(path, **kwargs):
        if path == "/api/editor/policy":
            raise vault.VaultError("fora do ar")
        return real(path, **kwargs)
    monkeypatch.setattr(vault, "_ask", no_policy)
    client.post("/api/vault/pair/poll")
    assert vault.check_prompt("ana@empresa.com.br") == ["email"]


def test_a_locked_editor_holds_every_message(editor, monkeypatch):
    _, tmp, _ = editor
    (tmp / "managed.json").write_text(json.dumps({"vault": URL, "required": True}))
    assert vault.check_prompt("bom dia") == ["locked"]


def test_with_no_vault_the_machines_own_policy_checks_the_messages(editor, caplog):
    _, tmp, _ = editor
    (tmp / "managed.json").write_text(json.dumps({"policy": {
        "prompt_detectors": ["cpf", "rg"], "prompt_terms": ["Projeto Atlas"], "blocked_extensions": ["codex"]}}))
    rules = vault.policy()
    assert rules["prompt_detectors"] == ["cpf"] and rules["prompt_terms"] == ["Projeto Atlas"]  # "rg" isn't one
    assert rules["blocked_extensions"] == ["codex"] and rules["sources"] == ["machine"] and not rules["locked"]
    assert rules["governed"]  # by this machine's file: its administrator wrote the rules
    with caplog.at_level("WARNING", logger="vault"):
        assert vault.check_prompt("o CPF 529.982.247-25", "claude-code") == ["cpf"]
        assert vault.check_prompt("como vai o projeto atlas?") == ["term"]
        assert vault.check_prompt("bom dia") == []
    held = [r.getMessage() for r in caplog.records]
    assert len(held) == 2 and "reason=cpf" in held[0] and "reason=term" in held[1]
    assert "529" not in " ".join(held) and "atlas" not in " ".join(held).lower()  # the rule, never the text
    assert not vault._events  # nothing waits for a vault there isn't


def test_with_a_vault_the_machines_file_has_no_policy_of_its_own(editor):
    _, tmp, _ = editor
    (tmp / "managed.json").write_text(json.dumps({"vault": URL, "policy": {"prompt_detectors": ["cpf"]}}))
    assert vault.managed()["policy"] is None
    assert vault.policy()["prompt_detectors"] == []  # not connected yet: the free editor's


def test_the_hooks_check_a_message_with_a_key_of_their_own(editor, monkeypatch):
    from routers import mcp
    client, _, _ = editor
    served = serve(monkeypatch, Vault({}))
    monkeypatch.setattr(vault, "_send_forever", lambda: None)
    served.rules = PROMPT_RULES
    connect(client, served)
    app = FastAPI()
    app.include_router(mcp.router, prefix="/api")
    hooks = TestClient(app)
    key = {"Authorization": f"Bearer {mcp.CHECK_TOKEN}", mcp.ASSISTANT: "claude-code"}

    held = hooks.post("/api/mcp/prompt", json={"prompt": "chave sk-ant-api03-" + "x" * 40}, headers=key)
    assert held.status_code == 200
    assert held.json()["blocked"] is True and held.json()["rules"] == ["secret"]
    assert "sk-ant" not in held.json()["message"]
    ok = hooks.post("/api/mcp/prompt", json={"prompt": "explique o código", "source": "terminal"}, headers=key)
    assert ok.json() == {"blocked": False, "rules": [], "message": ""}
    vault.flush()
    assert [(e["tool"], e["assistant"]) for e in served.events] == [("hook", "claude-code")]

    # the MCP key isn't this one, nor the other way round: each opens its own door
    assert hooks.post("/api/mcp/prompt", json={"prompt": "x"},
                      headers={"Authorization": f"Bearer {mcp.TOKEN}"}).status_code == 401
    assert hooks.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
                      headers={"Authorization": f"Bearer {mcp.CHECK_TOKEN}"}).status_code == 401
    assert hooks.post("/api/mcp/prompt", json={"prompt": 7}, headers=key).status_code == 400
    assert mcp.hook_env("http://127.0.0.1:8123") == {
        mcp.URL_ENV: "http://127.0.0.1:8123/api/mcp/prompt", mcp.CHECK_ENV: mcp.CHECK_TOKEN}
    assert mcp.hook_env(None) == {}


# --- the company's skills ----------------------------------------------------------------------

SHIPPING = {"description": "Como a empresa envia  uma carga\nao cliente.",
            "body": "1. Confirme o pedido do cliente CLI-123456.\n2. O código da doca é ZEBRA-7421."}
CLOSING = {"description": "Como o mês é fechado.", "body": "Fecha no dia 5."}


class _Down:
    """A vault out of reach: every call fails as the network does."""

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def request(self, *_, **__):
        raise httpx.ConnectError("sem rede")


def test_the_companys_skills_come_from_the_vault_and_the_last_list_stands_when_it_is_out_of_reach(editor, monkeypatch):
    client, tmp_path, _ = editor
    assert vault.skills() == []  # no vault, no skill: the free editor
    served = serve(monkeypatch, Vault({}))
    served.skills = {"envio-de-carga": dict(SHIPPING), "fechamento": dict(CLOSING)}
    connect(client, served)

    listed = vault.skills()
    def version(skill):  # as this vault says it
        return f"v{len(skill['body'])}-{len(skill['description'])}"

    assert listed == [  # the line that says what each is for, in one line
        {"name": "envio-de-carga", "description": "Como a empresa envia uma carga ao cliente.", "version": version(SHIPPING)},
        {"name": "fechamento", "description": "Como o mês é fechado.", "version": version(CLOSING)}]
    assert served.skills_asked == 1 and served.texts_read == []  # by name and what each is for: no text yet
    vault.skills()
    assert served.skills_asked == 1  # not asked again within the minute
    # the settings page shows them, by name and what each is for
    assert client.get("/api/vault").json()["skills"] == [
        {"name": "envio-de-carga", "description": "Como a empresa envia uma carga ao cliente."},
        {"name": "fechamento", "description": "Como o mês é fechado."}]
    kept = json.loads((tmp_path / "vault.json").read_text(encoding="utf-8"))
    assert [skill["name"] for skill in kept["skills"]] == ["envio-de-carga", "fechamento"]
    assert "ZEBRA" not in json.dumps(kept)  # no text is written beside the key

    del served.skills["fechamento"]
    assert [skill["name"] for skill in vault.skills(refresh=True)] == ["envio-de-carga"]

    # out of reach, the last list stands — and it is not asked again at every call
    monkeypatch.setattr(vault, "_client", _Down)
    assert [skill["name"] for skill in vault.skills(refresh=True)] == ["envio-de-carga"]
    monkeypatch.setattr(vault, "_skills_asked", None)  # another run of the editor, the vault still away
    assert [skill["name"] for skill in vault.skills()] == ["envio-de-carga"]

    serve(monkeypatch, served)
    client.delete("/api/vault")
    assert vault.skills() == [] and client.get("/api/vault").json()["skills"] == []


def test_what_is_not_a_skill_is_left_out(editor, monkeypatch):
    client, _, _ = editor
    served = serve(monkeypatch, Vault({}))
    connect(client, served)
    given = [{"name": "boa", "description": "Serve.", "version": "v1"}, {"name": "boa", "description": "Outra vez."},
             {"name": "sem-linha", "description": "  "}, {"name": "x" * 41, "description": "Nome grande."},
             {"name": 7, "description": "Nome torto."}, "torta", {"description": "Sem nome."},
             {"name": "longa", "description": "y" * 500}]
    assert vault._skill_list(given) == [{"name": "boa", "description": "Serve.", "version": "v1"},
                                        {"name": "longa", "description": "y" * vault.SKILL_LINE, "version": ""}]
    many = [{"name": f"s{n}", "description": "d"} for n in range(vault.MAX_SKILLS + 5)]
    assert len(vault._skill_list(many)) == vault.MAX_SKILLS
    assert vault._skill_list(None) == vault._skill_list({"skills": []}) == []


def test_a_skills_text_is_asked_for_when_it_is_read_and_again_only_when_it_changed(editor, monkeypatch):
    client, _, _ = editor
    served = serve(monkeypatch, Vault({}))
    served.skills = {"envio-de-carga": dict(SHIPPING)}
    connect(client, served)

    assert vault.skill_text("envio-de-carga") == SHIPPING["body"]
    assert vault.skill_text("envio-de-carga") == SHIPPING["body"]
    assert served.texts_read == ["envio-de-carga"]  # the same version: as it was read

    served.skills["envio-de-carga"]["body"] = "Agora a doca é LINCE-0042."
    assert vault.skill_text("envio-de-carga") == SHIPPING["body"]  # the list is a minute old: still that version
    vault.skills(refresh=True)
    assert vault.skill_text("envio-de-carga") == "Agora a doca é LINCE-0042."
    assert served.texts_read == ["envio-de-carga", "envio-de-carga"]

    # changed again with the vault out of reach for the text: the one last read stands
    served.skills["envio-de-carga"]["body"] = "Mudou de novo, e o cofre caiu."
    vault.skills(refresh=True)
    monkeypatch.setattr(vault, "_client", _Down)
    assert vault.skill_text("envio-de-carga") == "Agora a doca é LINCE-0042."
    serve(monkeypatch, served)

    with pytest.raises(vault.VaultError) as none:
        vault.skill_text("nao-existe")
    assert none.value.status == 404 and "nao-existe" in str(none.value)
    # taken from the person since the list was asked for: a 404 there, and the next list is asked at once
    del served.skills["envio-de-carga"]
    with pytest.raises(vault.VaultError) as gone:
        vault.skill_text("envio-de-carga")
    assert gone.value.status == 404
    assert vault.skills() == []


def test_no_skill_with_the_governance_off_nor_from_a_vault_from_before_them(editor, monkeypatch):
    client, _, _ = editor
    served = serve(monkeypatch, Vault({}))
    served.skills = {"envio-de-carga": dict(SHIPPING)}
    served.governance = False
    connect(client, served)
    assert vault.skills() == [] and served.skills_asked == 0  # the key came saying so: not even asked

    served.governance = True
    vault.policy(refresh=True)
    assert [skill["name"] for skill in vault.skills(refresh=True)] == ["envio-de-carga"]
    served.governance = False  # switched off there: the skills' own answer says so, whatever is kept of the policy
    assert vault.skills(refresh=True) == []

    served.governance = None
    served.knows_skills = False  # a vault from before the skills: it has no such address
    vault.policy(refresh=True)
    assert vault.skills(refresh=True) == []


def test_an_assistant_reads_a_skill_through_a_tool_of_the_editor_itself(editor, monkeypatch):
    from routers import mcp
    client, _, _ = editor
    served = serve(monkeypatch, Vault({}))
    monkeypatch.setattr(vault, "_send_forever", lambda: None)
    import plugins
    monkeypatch.setattr(plugins, "agent_tools", dict)  # no plugin's tools here: the editor's own alone
    served.rules = {"prompt_patterns": [{"name": "ID do cliente", "pattern": r"\bCLI-\d{6}\b"}]}
    connect(client, served)
    app = FastAPI()
    app.include_router(mcp.router, prefix="/api")
    assistant = TestClient(app)
    key = {"Authorization": f"Bearer {mcp.TOKEN}", mcp.ASSISTANT: "claude-code"}

    def ask(method, **params):
        answer = assistant.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                                headers=key)
        assert answer.status_code == 200, answer.text
        return answer.json()["result"]

    def told():
        return ask("initialize")["instructions"]

    # no skill for the person, no tool — and with no plugin's either, no server to give an assistant
    assert ask("tools/list") == {"tools": []} and not mcp.available() and mcp.tool(mcp.PREFIX + mcp.SKILL) is None
    assert told() == mcp.EDITOR_TOOLS

    served.skills = {"envio-de-carga": dict(SHIPPING), "fechamento": dict(CLOSING)}
    vault.skills(refresh=True)
    assert mcp.available()
    (tool,) = ask("tools/list")["tools"]
    assert tool["name"] == "empresa_skill"
    # the assistant is told which skills there are and what each is for — and to read before it acts —
    # where it connects and in the tool: one that knows a tool by name only until it looks has the first
    for text in (tool["description"], told()):
        assert "- envio-de-carga: Como a empresa envia uma carga ao cliente." in text
        assert text.endswith("- fechamento: Como o mês é fechado.")
        assert "Before you answer or do anything" in text
    assert tool["description"].startswith("Reads one of the skills this company wrote")
    # an assistant that shows its model only how the instructions start (Codex: 247 characters) still gets
    # all it takes: that there are skills, the tool that reads them, and how to list them
    start = told()[:247]
    assert start.startswith("This company wrote skills for its AI assistants") and "the tool lists them all." in start
    assert "read it with the tool empresa_skill" in start and mcp.EDITOR_TOOLS in told()
    assert tool["inputSchema"]["properties"]["name"]["enum"] == ["envio-de-carga", "fechamento"]
    assert "required" not in tool["inputSchema"]  # with no name, it lists them
    assert "ZEBRA" not in json.dumps(tool) + told()  # the text only when it is read
    assert mcp.tool(mcp.PREFIX + mcp.SKILL)["read_only"] is True  # it only reads: no asking the person

    read = ask("tools/call", name="empresa_skill", arguments={"name": "envio-de-carga"})
    assert read["isError"] is False
    # the company's own rules hold on a skill's text as on anything an assistant reads
    assert read["content"][0]["text"] == ("1. Confirme o pedido do cliente ⟦withheld by the company's policy: ID do cliente⟧."
                                          "\n2. O código da doca é ZEBRA-7421.")

    wrong = ask("tools/call", name="empresa_skill", arguments={"name": "devolucao"})
    assert wrong["isError"] is True
    assert "no skill named 'devolucao'" in wrong["content"][0]["text"]
    assert "envio-de-carga, fechamento" in wrong["content"][0]["text"]

    every = ask("tools/call", name="empresa_skill", arguments={})  # no name: the list
    assert every["isError"] is False and every["content"][0]["text"] == (
        "The company's skills, by name:\n- envio-de-carga: Como a empresa envia uma carga ao cliente."
        "\n- fechamento: Como o mês é fechado.")

    # the history gets which skill was read — never its text
    vault.flush()
    assert [(e["tool"], e["assistant"], e["ok"], e["facts"]) for e in served.events] == [
        ("empresa_skill", "claude-code", True, {"skill": "envio-de-carga", "withheld": "rule:ID do cliente"}),
        ("empresa_skill", "claude-code", False, {"skill": "devolucao"}),
        ("empresa_skill", "claude-code", True, {})]
    assert "ZEBRA" not in json.dumps(served.events)

    # a skill's line is read by the assistant too: the company's rules hold there, as soon as they change
    served.skills["fechamento"] = {**CLOSING, "description": "Como fechar o mês do cliente CLI-654321."}
    vault.skills(refresh=True)
    line = "- fechamento: Como fechar o mês do cliente ⟦withheld by the company's policy: ID do cliente⟧."
    assert told().endswith(line) and ask("tools/list")["tools"][0]["description"].endswith(line)
    assert "CLI-654321" not in ask("tools/call", name="empresa_skill", arguments={})["content"][0]["text"]
    served.rules = {}
    vault.policy(refresh=True)
    assert told().endswith("- fechamento: Como fechar o mês do cliente CLI-654321.")


def test_a_long_list_of_skills_ends_where_the_editor_chooses_and_says_how_to_see_the_rest(editor, monkeypatch):
    """An assistant cuts a long description or instructions where it will (Claude Code: at 4,096
    characters, in the middle of a line). The editor's list ends before that, on a whole line."""
    from routers import mcp
    client, _, _ = editor
    served = serve(monkeypatch, Vault({}))
    monkeypatch.setattr(vault, "_send_forever", lambda: None)
    import plugins
    monkeypatch.setattr(plugins, "agent_tools", dict)
    connect(client, served)
    served.skills = {f"rotina-{at:02d}": {"description": f"Como a empresa faz a rotina número {at}, " + "é" * 150,
                                          "body": f"Rotina {at}."} for at in range(50)}
    names = sorted(served.skills)
    assert [skill["name"] for skill in vault.skills(refresh=True)] == names
    tool = mcp.tool(mcp.PREFIX + mcp.SKILL)
    for text in (tool["description"], mcp._about()):
        assert len(text.encode()) <= mcp.LISTED < 4096
        head, _, end = text.rpartition("\n")
        listed = [line for line in head.splitlines() if line.startswith("- ")]
        assert 5 < len(listed) < 50
        assert listed == [f"- {name}: {vault.skills()[at]['description']}" for at, name in enumerate(names[:len(listed)])]
        assert end == (f"({50 - len(listed)} more didn't fit here. Before you decide that no skill covers what you were "
                       "asked, call empresa_skill with no name: it lists every skill and what it is for.)")
    assert tool["input"]["properties"]["name"]["enum"] == names  # every name is there, whatever the list had room for
    every = tool["run"]({})
    assert every.count("\n- ") == 50 and every.endswith(f"- rotina-49: {vault.skills()[49]['description']}")

    # a few short ones fit whole, with no closing line
    served.skills = {name: served.skills[name] for name in names[:3]}
    vault.skills(refresh=True)
    assert "more didn't fit" not in mcp.tool(mcp.PREFIX + mcp.SKILL)["description"] + mcp._about()
    assert mcp._about().count("\n- ") == 3


# --- a ticket for one of the company's servers ------------------------------------------------------

def test_a_ticket_is_only_for_the_address_the_editor_is_going_to(editor, monkeypatch):
    client, _, _ = editor
    served = serve(monkeypatch, Vault({}))
    assert vault.ask_ticket("assistants", "https://a.test/ana") is None  # connected to nobody
    connect(client, served)
    served.servers, served.services = {"assistants": "https://a.test/ana"}, {"ssk": "assistants"}
    assert vault.ask_ticket("assistants", "https://a.test/ana") == "stk-1"
    assert vault.ask_ticket("assistants", "https://evil.test/ana") is None
    assert vault.ask_ticket("portal", "https://p.test") is None  # the person has none
    served.ask_every_time = True
    assert vault.ask_ticket("assistants", "https://a.test/ana") is None
    assert vault.connected()  # none of it is a reason to disconnect
    served.keys.clear()
    assert vault.ask_ticket("assistants", "https://a.test/ana") is None
    assert not vault.connected()  # the key itself was refused


# --- the file, busy for a moment (Windows: another window or the antivirus has it open) -----------

@pytest.fixture
def kept(tmp_path, monkeypatch):
    """A vault.json with a key, on a system that refuses a busy file; `busy(name, times)` makes
    that Path method be refused so many times."""
    monkeypatch.setattr(config_store, "CONFIG_PATH", tmp_path / "config.json")
    vault._save({"url": URL, "token": "sse-1"})
    monkeypatch.setattr(vault, "BUSY_REFUSES", True)
    monkeypatch.setattr(vault, "BUSY_WAIT", 0)

    def busy(name, times):
        real, left = getattr(Path, name), [times]

        def refused(self, *args, **kwargs):
            if left[0] and self.parent == tmp_path:
                left[0] -= 1
                raise PermissionError(13, "Access is denied", str(self))
            return real(self, *args, **kwargs)

        monkeypatch.setattr(Path, name, refused)

    return tmp_path / "vault.json", busy


def test_saving_waits_for_whoever_is_reading_the_file(kept):
    path, busy = kept
    busy("replace", 2)
    vault._save({**vault._load(), "policy": {"version": "2"}})
    assert json.loads(path.read_text()) == {"url": URL, "token": "sse-1", "policy": {"version": "2"}}


def test_a_busy_file_is_not_taken_for_an_empty_one(kept):
    path, busy = kept
    busy("read_text", 2)
    vault._save({**vault._load(), "policy": {"version": "2"}})  # as policy() does
    assert json.loads(path.read_text())["token"] == "sse-1"


def test_a_file_that_stays_busy_is_an_error_and_leaves_no_key_behind(kept):
    path, busy = kept
    busy("replace", vault.BUSY_TRIES)
    with pytest.raises(PermissionError):
        vault._save({"url": URL, "token": "sse-2"})
    assert json.loads(path.read_text())["token"] == "sse-1"
    assert [f.name for f in path.parent.iterdir()] == ["vault.json"]
