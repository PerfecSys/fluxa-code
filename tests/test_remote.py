"""A person's own editor whose assistants run on the company's server (backend/remote.py): it
signs in there, its assistants' panel is answered from there, and it lends the server its hands.
Against a server of the test's own, listening for real: a stream and a WebSocket cross it."""

import asyncio
import json
import os
import queue
import socket
import threading
import time
from types import SimpleNamespace

import pytest
import uvicorn
from fastapi import FastAPI, HTTPException, Request, Response, WebSocket
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import access
import company as servers  # the fixture `company` is the company's server
import config_store
import guard
import plugins
import remote
import vault

LOCAL = "http://127.0.0.1:8123"  # the editor's own window


class Company:
    """The server: its sign-in, an assistant's plugin, and the plugin the hands connect to."""

    def __init__(self):
        self.app, self.seen, self.hello = FastAPI(), [], None
        self.connected, self.answers, self.socket, self.loop = threading.Event(), queue.Queue(), None, None
        self.vault = ""                  # its vault's address: then one signs in through it, not by a password
        self.decision = "pending"        # what the person did at the vault with the code
        self.events: list[dict] = []     # what the conversation a1's stream says
        self.waiting: set[str] = set()   # its requests still waiting for an answer
        self.calls = 0
        self.tickets: set[str] | None = None  # the vault's it takes; None: a server from before them
        self.says: Response | None = None  # GET /api/access answers this instead: what stands before the server does
        app = self.app

        def inside(request: Request) -> None:
            if "fluxa-session=s1" not in request.headers.get("cookie", ""):
                raise HTTPException(401, "sign in")

        @app.post("/api/access/login")
        def login(body: dict, response: Response):
            if self.vault:  # one signs in through it: there is no password here to be right or wrong
                raise HTTPException(404, "not this way")
            if body["password"] == "caiu":
                raise HTTPException(503, "starting")
            if body["password"] == "demais":
                raise HTTPException(429, "too many")
            if (body["user"], body["password"]) != ("ana", "certa"):
                return {"status": "refused"}
            response.set_cookie("fluxa-session", "s1")
            return {"status": "approved"}

        @app.get("/api/access")
        def state(request: Request):
            if self.says is not None:
                return self.says
            inside_ = "fluxa-session=s1" in request.headers.get("cookie", "")
            return {"served": True, "signedIn": inside_, "vault": self.vault,
                    "method": "vault" if self.vault else "password",
                    **({"ticket": True} if self.tickets is not None else {}),
                    "user": {"name": "Ana", "email": "ana"} if inside_ else None}

        @app.post("/api/access/ticket")
        def ticket(body: dict, response: Response):
            self.seen.append(("ticket", body["ticket"]))
            if self.tickets is None:
                raise HTTPException(404, "Not Found")
            if body["ticket"] not in self.tickets:
                return {"status": "refused"}
            self.tickets.discard(body["ticket"])
            response.set_cookie("fluxa-session", "s1")
            return {"status": "approved"}

        @app.post("/api/access/start")
        def start(response: Response):
            if not self.vault:
                raise HTTPException(404, "not this way")
            self.decision = "pending"
            response.set_cookie("fluxa-signin", "p1")
            return {"userCode": "BCDF-GHJL", "verificationUrl": f"{self.vault}/?pair=BCDF-GHJL", "interval": 3}

        @app.post("/api/access/poll")
        def poll(request: Request, response: Response):
            if "fluxa-signin=p1" not in request.headers.get("cookie", ""):
                return {"status": "none"}
            if self.decision == "pending":
                return {"status": "pending"}
            response.delete_cookie("fluxa-signin")
            if self.decision == "approved":
                response.set_cookie("fluxa-session", "s1")
            return {"status": self.decision}

        @app.post("/api/access/cancel")
        def cancel(request: Request, response: Response):
            self.seen.append(("cancel", request.headers.get("cookie")))
            response.delete_cookie("fluxa-signin")
            return {"status": "none"}

        @app.post("/api/access/logout")
        def logout(request: Request):
            self.seen.append(("logout", request.headers.get("cookie")))
            return {"signedIn": False}

        @app.get("/api/plugins/claude-code/available")
        def available(request: Request):
            inside(request)
            self.seen.append(dict(request.headers))
            return {"where": "there", "asked": request.url.query}

        @app.post("/api/plugins/claude-code/a1/send")
        def send(request: Request, body: dict):
            inside(request)
            if "cpf" in body["text"]:
                raise HTTPException(403, "a política da empresa não deixa mandar CPF")
            return {"ok": True, "got": body["text"]}

        @app.get("/api/plugins/claude-code/a1/events")
        def events(request: Request):
            inside(request)

            def stream():
                for event in self.events or [{"i": 0}, {"i": 1}, {"i": 2}]:
                    yield f"data: {json.dumps(event)}\n\n"
                    time.sleep(0.02)
            return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

        @app.post("/api/plugins/claude-code/a1/approve")
        def approve(request: Request, body: dict):
            inside(request)
            if body["id"] not in self.waiting:
                raise HTTPException(404, "nothing waiting")
            self.waiting.discard(body["id"])
            return {"ok": True}

        @app.post("/api/plugins/claude-code/a1/settings")
        def settings(request: Request, body: dict):
            inside(request)
            return {"ok": True}

        @app.post("/api/plugins/claude-code/start")
        def start(request: Request, body: dict):
            inside(request)
            self.seen.append(("start", body))
            return {"id": "a2"}

        # Codex, the other assistant: the same calls (a server may not have it: self.codex)
        self.codex = True

        @app.post("/api/plugins/codex/start")
        def start_codex(request: Request, body: dict):
            inside(request)
            return {"id": "c1"}

        @app.get("/api/plugins/codex/available")
        def available_codex(request: Request):
            inside(request)
            if not self.codex:
                raise HTTPException(404, "Not Found")
            return {"codex": True}

        app.get("/api/plugins/codex/c1/events")(events)
        app.post("/api/plugins/codex/c1/approve")(approve)
        app.post("/api/plugins/codex/c1/settings")(settings)

        @app.get("/api/plugins")
        def listed(request: Request):
            inside(request)
            return {"plugins": [{"id": "claude-code", "enabled": True}, {"id": "maquina", "enabled": True},
                                *([{"id": "codex", "enabled": True}] if self.codex else [])]}

        @app.put("/api/plugins/claude-code")
        def switch(body: dict):  # the server's own editor switching its extension: never this machine's to ask
            self.seen.append(("switch", body))
            return {"plugins": []}

        @app.websocket("/api/plugins/maquina/ws")
        async def hands(socket: WebSocket):
            if "fluxa-session=s1" not in socket.headers.get("cookie", ""):
                return await socket.close(1008)
            await socket.accept()
            try:
                self.hello = await socket.receive_json()
                self.socket, self.loop = socket, asyncio.get_running_loop()
                self.connected.set()
                while True:
                    self.answers.put(await socket.receive_json())
            except WebSocketDisconnect:
                pass

    def call(self, _tool: str, **args) -> dict:
        """A call to the machine's hands, and its answer — as the server's plugin makes one."""
        self.calls += 1
        asked = {"id": str(self.calls), "tool": _tool, "args": args}
        asyncio.run_coroutine_threadsafe(self.socket.send_json(asked), self.loop).result(5)
        answer = self.answers.get(timeout=10)
        assert answer["id"] == asked["id"]
        return answer

    def asks(self, rid: str, name: str, asked: dict) -> None:
        """The assistant wants to do `asked` on the machine: the request the panel shows."""
        self.waiting.add(rid)
        self.events.append({"kind": "approval", "id": rid, "name": name, "input": {},
                            "via": "mcp__editor__maquina_x", "asked": asked})


@pytest.fixture
def company():
    served = Company()
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(served.app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(200):
        if server.started:
            break
        time.sleep(0.02)
    served.url = f"http://127.0.0.1:{port}"
    yield served
    server.should_exit = True
    thread.join(5)


@pytest.fixture
def editor(tmp_path, monkeypatch, company):
    """The person's editor, with a project open and a machine's file that names the server."""
    project = tmp_path / "loja"
    project.mkdir()
    (project / "a.txt").write_text("um\ndois\n", encoding="utf-8", newline="\n")
    (tmp_path / "fora.txt").write_text("segredo", encoding="utf-8")
    monkeypatch.setattr(config_store, "CONFIG_PATH", tmp_path / "config.json")
    config_store.save_config({"workspaceRoot": str(project)})
    monkeypatch.setattr(vault, "_managed_read", None)
    monkeypatch.setattr(guard, "TOKEN", None)
    monkeypatch.setattr(remote, "_session", None)
    monkeypatch.setattr(remote, "_signing", None)
    monkeypatch.setattr(remote, "_how", {})
    monkeypatch.setattr(remote, "_tried", None)
    monkeypatch.setattr(remote, "_left", False)
    monkeypatch.setattr(remote, "LOOK", 0.05)
    installed = tmp_path / "extensoes"  # this machine's Claude Code extension: its panel, the server's assistant
    (installed / "claude-code").mkdir(parents=True)
    (installed / "claude-code" / "plugin.json").write_text(
        json.dumps({"id": "claude-code", "name": "Claude Code", "version": "1.0.0"}), encoding="utf-8")
    monkeypatch.setattr(plugins, "BUILTIN_DIR", tmp_path / "nenhuma")
    monkeypatch.setenv("CE_PLUGINS_DIR", str(installed))
    monkeypatch.setattr(plugins, "_loaded", {})
    machine = tmp_path / "managed.json"
    machine.write_text(json.dumps({"assistants": company.url + "/"}), encoding="utf-8")
    monkeypatch.setenv("CE_MANAGED", str(machine))

    app = FastAPI()
    app.add_middleware(remote.Proxy)
    app.add_middleware(guard.Guard)
    app.include_router(access.router, prefix="/api")
    app.include_router(plugins.router, prefix="/api")  # Extensions: the switches

    @app.get("/api/plugins/claude-code/available")
    def own():  # this machine's own plugin: what answers with no server named
        return {"where": "here"}

    @app.get("/api/fs/tree")
    def tree():
        return {"where": "here"}

    @app.get("/api/plugins/claude-code/settings")
    def settings():  # the plugin's own settings
        return {"where": "here"}

    yield TestClient(app, base_url=LOCAL), machine, project
    remote.sign_out()  # the hands' thread ends with the session


def _in(client) -> None:
    assert client.post("/api/access/login", json={"user": "ana", "password": "certa"}).json() == {"status": "approved"}


def test_with_no_server_named_the_editor_is_its_own(editor, monkeypatch):
    client, machine, _ = editor
    machine.write_text(json.dumps({"policy": {}}), encoding="utf-8")
    monkeypatch.setattr(vault, "_managed_read", None)
    assert vault.managed()["assistants"] == "" and remote.server() is None
    assert client.get("/api/access").json() == {"served": False}
    assert client.get("/api/plugins/claude-code/available").json() == {"where": "here"}


def test_the_machines_file_names_the_server_and_the_editor_signs_in_there(editor, company):
    client, _, _ = editor
    out = {"served": False, "remote": company.url, "method": "password", "vault": "", "signedIn": False, "user": None,
           "hands": False, "pending": None, "language": "auto"}
    assert client.get("/api/access").json() == out
    waiting = client.get("/api/plugins/claude-code/available")
    assert waiting.status_code == 401 and waiting.json()["detail"]  # the page shows the sign-in
    assert client.get("/api/fs/tree").json() == {"where": "here"}   # what is this machine's needs no server

    assert client.post("/api/access/login", json={"user": "ana", "password": "errada"}).json() == {"status": "refused"}
    assert client.post("/api/access/login", json={"user": "ana", "password": "demais"}).status_code == 429
    assert client.get("/api/access").json() == out
    _in(client)
    state = client.get("/api/access").json()
    assert state["signedIn"] and state["user"] == {"name": "Ana", "email": "ana"}

    assert client.post("/api/access/logout").json() == {"signedIn": False}
    assert ("logout", "fluxa-session=s1") in company.seen  # out of the server too
    assert client.get("/api/access").json()["signedIn"] is False
    assert client.get("/api/plugins/claude-code/available").status_code == 401


def test_a_server_with_a_vault_signs_the_editor_in_through_it(editor, company):
    """The server says how one signs in to it. With the company's vault: the page shows a code,
    the person approves it at the vault with their own account, and the editor is in — no
    password is typed in the editor."""
    client, _, project = editor
    company.vault = "https://cofre.empresa.test"
    state = client.get("/api/access").json()
    assert (state["method"], state["vault"], state["signedIn"], state["pending"]) == ("vault", company.vault, False, None)
    assert client.post("/api/access/poll").json() == {"status": "none"}  # nothing under way

    shown = client.post("/api/access/start").json()
    assert shown == {"userCode": "BCDF-GHJL", "verificationUrl": f"{company.vault}/?pair=BCDF-GHJL", "interval": 3}
    assert client.get("/api/access").json()["pending"] == shown  # the page opened again shows the same code
    assert client.post("/api/access/poll").json() == {"status": "pending"}
    assert client.get("/api/plugins/claude-code/available").status_code == 401  # not in yet

    company.decision = "approved"  # the person, at the vault
    assert client.post("/api/access/poll").json() == {"status": "approved"}
    state = client.get("/api/access").json()
    assert state["signedIn"] and state["user"] == {"name": "Ana", "email": "ana"} and state["pending"] is None
    assert client.get("/api/plugins/claude-code/available").json()["where"] == "there"
    assert company.connected.wait(10) and company.hello["pasta"] == str(project)  # and the hands went to it


@pytest.mark.parametrize("decision", ["denied", "expired", "refused"])
def test_a_code_nobody_approved_gets_nobody_in(editor, company, decision):
    client, _, _ = editor
    company.vault = "https://cofre.empresa.test"
    client.post("/api/access/start")
    company.decision = decision  # refused: approved, but by an account that isn't this server's person
    assert client.post("/api/access/poll").json() == {"status": decision}
    state = client.get("/api/access").json()
    assert state["signedIn"] is False and state["pending"] is None
    assert client.post("/api/access/poll").json() == {"status": "none"}


def test_a_sign_in_given_up_is_told_to_the_server(editor, company):
    client, _, _ = editor
    company.vault = "https://cofre.empresa.test"
    client.post("/api/access/start")
    assert client.post("/api/access/cancel").json() == {"status": "none"}
    assert ("cancel", "fluxa-signin=p1") in company.seen
    assert client.get("/api/access").json()["pending"] is None
    company.decision = "approved"  # too late: this editor no longer waits for it
    assert client.post("/api/access/poll").json() == {"status": "none"}
    assert client.get("/api/access").json()["signedIn"] is False


def test_a_server_that_signs_in_by_password_has_no_code_to_give(editor):
    client, _, _ = editor
    assert client.post("/api/access/start").status_code == 404


def test_a_server_that_doesnt_answer_is_said_so(editor, monkeypatch):
    client, machine, _ = editor
    machine.write_text(json.dumps({"assistants": "http://127.0.0.1:9"}), encoding="utf-8")
    monkeypatch.setattr(vault, "_managed_read", None)
    answer = client.post("/api/access/login", json={"user": "ana", "password": "certa"})
    assert answer.status_code == 502 and "127.0.0.1:9" in answer.json()["detail"]
    state = client.get("/api/access").json()
    assert (state["remote"], state["method"], state["signedIn"]) == ("http://127.0.0.1:9", None, False)


@pytest.mark.parametrize("said", [
    Response("Bad Gateway", status_code=502),                                      # the proxy, with the server down
    Response("404 page not found", status_code=404),                               # …or with no route to it yet
    Response('{"detail": "starting"}', status_code=503, media_type="application/json"),
    Response("<html>entre na rede</html>", media_type="text/html"),                # a network's own page
    Response('{"served": false}', media_type="application/json"),                  # an editor, but not a server
])
def test_how_one_signs_in_isnt_guessed_when_the_server_doesnt_say(editor, company, said):
    """The form of a password, at a server that signs in through the vault, made a right password
    look wrong: the question at the start hadn't reached the server."""
    client, _, _ = editor
    company.vault = "https://cofre.empresa.test"
    company.says = said
    assert client.get("/api/access").json()["method"] is None
    company.says = None  # it answers now: asked again, at once
    state = client.get("/api/access").json()
    assert (state["method"], state["vault"]) == ("vault", company.vault)


def test_only_the_servers_own_word_makes_a_password_wrong(editor, company):
    client, _, _ = editor
    down = client.post("/api/access/login", json={"user": "ana", "password": "caiu"})
    assert down.status_code == 502 and company.url in down.json()["detail"]

    assert client.get("/api/access").json()["method"] == "password"
    company.vault = "https://cofre.empresa.test"  # since then, the server signs in through a vault
    other = client.post("/api/access/login", json={"user": "ana", "password": "certa"})
    assert other.status_code == 404 and "mudou" in other.json()["detail"]
    assert client.get("/api/access").json()["method"] == "vault"  # asked again: what it said before is forgotten

    company.vault = ""  # and back
    other = client.post("/api/access/start")
    assert other.status_code == 404 and "mudou" in other.json()["detail"]
    assert client.get("/api/access").json()["method"] == "password"


def test_the_assistants_panel_is_answered_by_the_server(editor, company):
    client, _, _ = editor
    _in(client)
    there = client.get("/api/plugins/claude-code/available?x=1", headers={"Origin": LOCAL, "Authorization": "Bearer t"})
    assert there.json() == {"where": "there", "asked": "x=1"}
    sent = company.seen[-1]
    assert sent["cookie"] == "fluxa-session=s1"  # the editor's session there — and nothing of the page's own
    assert "origin" not in sent and "authorization" not in sent
    assert sent["x-fluxa-window"] == remote.WINDOW  # which window: this one's — never what the page says
    client.get("/api/plugins/claude-code/available", headers={"X-Fluxa-Window": "outra"})
    assert company.seen[-1]["x-fluxa-window"] == remote.WINDOW

    assert client.post("/api/plugins/claude-code/a1/send", json={"text": "oi"}).json() == {"ok": True, "got": "oi"}
    held = client.post("/api/plugins/claude-code/a1/send", json={"text": "o cpf do cliente"})
    assert held.status_code == 403 and "CPF" in held.json()["detail"]  # the company's check, there

    with client.stream("GET", "/api/plugins/claude-code/a1/events") as stream:
        assert stream.headers["content-type"].startswith("text/event-stream")
        assert [json.loads(line[6:]) for line in stream.iter_lines() if line.startswith("data: ")] == [
            {"i": 0}, {"i": 1}, {"i": 2}]


def test_a_session_the_server_no_longer_takes_asks_to_sign_in_again(editor):
    client, _, _ = editor
    _in(client)
    remote._session["cookie"] = "fluxa-session=vencida"
    assert client.get("/api/plugins/claude-code/available").status_code == 401
    assert client.get("/api/access").json()["signedIn"] is False


def _panel(client) -> None:
    """The page listens to the conversation, as the panel does: the requests reach it — across this machine."""
    with client.stream("GET", "/api/plugins/claude-code/a1/events") as stream:
        list(stream.iter_lines())


def _yes(client, rid: str, **more) -> int:
    return client.post("/api/plugins/claude-code/a1/approve", json={"id": rid, "allow": True, **more}).status_code


EDIT = {"arquivo": "a.txt", "de": "um", "para": "1"}
MAKE = "echo feito > feito.txt"  # in bash and in PowerShell (Windows has no touch)


def test_the_editor_lends_the_server_its_hands_on_the_folder_open(editor, company):
    client, _, project = editor
    _in(client)
    assert company.connected.wait(10)
    assert company.hello["pasta"] == str(project) and set(company.hello) == {"maquina", "sistema", "pasta", "terminal", "janela"}
    assert company.hello["janela"] == remote.WINDOW  # this window, among the person's (several processes)
    assert client.get("/api/access").json()["hands"] is True
    # reading goes ahead — inside the project
    assert company.call("ler", arquivo="a.txt") == {"id": "1", "ok": True, "text": "     1\tum\n     2\tdois"}
    outside = company.call("ler", arquivo="../fora.txt")
    assert outside["ok"] is False and "outside the project's folder" in outside["text"]
    assert company.call("achar")["text"] == "a.txt" and company.call("cru", arquivo="a.txt")["text"] == "um\ndois\n"


def test_nothing_changes_or_runs_here_on_the_servers_word(editor, company):
    """A server at fault, or taken over, sends the hands a call nobody allowed: refused."""
    client, _, project = editor
    _in(client)
    assert company.connected.wait(10)
    for tool, args in (("editar", EDIT), ("escrever", {"arquivo": "novo.txt", "conteudo": "x"}),
                       ("rodar", {"comando": "touch feito.txt"})):
        refused = company.call(tool, **args)
        assert refused["ok"] is False and "saw no yes" in refused["text"], refused
    assert (project / "a.txt").read_text(encoding="utf-8") == "um\ndois\n"
    assert not (project / "novo.txt").exists() and not (project / "feito.txt").exists()


def test_the_persons_yes_lets_that_very_call_through_once(editor, company):
    client, _, project = editor
    _in(client)
    assert company.connected.wait(10)
    company.asks("r1", "Edit", EDIT)
    company.asks("r2", "Bash", {"comando": MAKE})
    _panel(client)
    assert company.call("editar", **EDIT)["ok"] is False  # shown, not yet answered

    assert _yes(client, "r1") == 200
    assert company.call("editar", **{**EDIT, "para": "outra coisa"})["ok"] is False  # not the call that was shown
    assert company.call("rodar", comando=MAKE)["ok"] is False  # nor the one still waiting
    assert company.call("editar", **EDIT) == {"id": "4", "ok": True, "text": "edited: a.txt (1 replacement(s))"}
    assert (project / "a.txt").read_text(encoding="utf-8") == "1\ndois\n"
    assert company.call("editar", arquivo="a.txt", de="1", para="um")["ok"] is False
    (project / "a.txt").write_text("um\ndois\n", encoding="utf-8")
    assert company.call("editar", **EDIT)["ok"] is False  # the yes was for one call

    assert _yes(client, "r2") == 200
    assert company.call("rodar", comando=MAKE)["ok"] is True and (project / "feito.txt").exists()


def test_a_no_or_an_answer_the_server_didnt_take_lets_nothing_through(editor, company):
    client, _, _ = editor
    _in(client)
    assert company.connected.wait(10)
    company.asks("r1", "Edit", EDIT)
    company.asks("r2", "Edit", EDIT)
    _panel(client)
    assert client.post("/api/plugins/claude-code/a1/approve", json={"id": "r1", "allow": False}).status_code == 200
    assert company.call("editar", **EDIT)["ok"] is False
    company.waiting.discard("r2")  # answered elsewhere, or the conversation stopped: nothing waiting there
    assert _yes(client, "r2") == 404
    assert company.call("editar", **EDIT)["ok"] is False


def test_edit_automatically_set_here_lets_edits_through_and_never_a_command(editor, company):
    client, _, project = editor
    _in(client)
    assert company.connected.wait(10)
    assert client.post("/api/plugins/claude-code/a1/settings", json={"mode": "edits"}).json() == {"ok": True}
    assert company.call("editar", **EDIT)["ok"] is True
    assert company.call("escrever", arquivo="novo.txt", conteudo="x")["ok"] is True
    assert company.call("rodar", comando="touch feito.txt")["ok"] is False
    client.post("/api/plugins/claude-code/a1/settings", json={"mode": "ask"})
    assert company.call("escrever", arquivo="novo.txt", conteudo="y")["ok"] is False

    # the same from a yes "and every edit after it", and from a conversation started on that mode
    company.asks("r1", "Edit", {"arquivo": "a.txt", "de": "1", "para": "um"})
    _panel(client)
    assert _yes(client, "r1", all_edits=True) == 200
    assert company.call("escrever", arquivo="novo.txt", conteudo="y")["ok"] is True
    assert client.post("/api/plugins/claude-code/start", json={"mode": "ask"}).json() == {"id": "a2"}
    assert company.call("escrever", arquivo="novo.txt", conteudo="z")["ok"] is False  # a new conversation, asking
    client.post("/api/plugins/claude-code/start", json={"mode": "edits"})
    assert company.call("escrever", arquivo="novo.txt", conteudo="z")["ok"] is True
    assert (project / "novo.txt").read_text(encoding="utf-8") == "z"


class _Reader:
    """Whoever reads commands on this machine (the Claude Code plugin does): `ls` only reads,
    and what the person allowed for good is kept — here, by this machine."""

    def __init__(self):
        self.kept, self.read = [], []

    def free(self, command, root):
        self.read.append((command, root))
        return command.startswith("ls") or any(command.startswith(prefix) for prefix in self.kept)

    def prefix(self, command):
        return None if "|" in command else " ".join(command.split()[:2])

    def always(self, command):
        self.kept.append(self.prefix(command))


in_bash = pytest.mark.skipif(os.name == "nt", reason="a Windows folder's terminal is PowerShell: its commands aren't read")


@in_bash
def test_a_command_that_only_reads_needs_no_yes_by_this_machines_own_reading(editor, company, monkeypatch):
    client, _, project = editor
    _in(client)
    assert company.connected.wait(10)
    monkeypatch.setattr(remote, "commands", None)  # nobody here to read a command: every one asks
    assert company.call("livre", tool="rodar", args={"comando": "ls"})["text"] == "não"
    assert company.call("rodar", comando="ls")["ok"] is False

    reader = _Reader()
    monkeypatch.setattr(remote, "commands", reader)
    # the server asks first, so it doesn't show a request for what would go ahead anyway
    assert company.call("livre", tool="rodar", args={"comando": "ls"})["text"] == "sim"
    assert company.call("livre", tool="rodar", args={"comando": "touch x"})["text"] == "não"
    assert company.call("livre", tool="editar", args=EDIT)["text"] == "não"  # a command alone: never an edit
    ran = company.call("rodar", comando="ls")
    assert ran["ok"] is True and "a.txt" in ran["text"] and reader.read[-1] == ("ls", project)
    # and whatever the server says, the hands read the command themselves when it comes
    assert company.call("rodar", comando="touch x")["ok"] is False and not (project / "x").exists()

    company.asks("r1", "Bash", {"comando": "ls"})
    _panel(client)
    assert _yes(client, "r1") == 200
    assert company.call("rodar", comando="ls")["ok"] is True
    assert len(remote._yes.given) == 1  # a yes isn't spent on a command that needs none

    def broken(command, root):
        raise ValueError(command)
    monkeypatch.setattr(reader, "free", broken)  # a command it can't read is one that asks
    assert company.call("livre", tool="rodar", args={"comando": "pwd"})["text"] == "não"
    assert company.call("rodar", comando="pwd")["ok"] is False


@in_bash
def test_always_allow_is_kept_by_this_machine_from_what_it_saw_allowed(editor, company, monkeypatch):
    client, _, project = editor
    reader = _Reader()
    monkeypatch.setattr(remote, "commands", reader)
    _in(client)
    assert company.connected.wait(10)
    # what the panel's "always allow" would keep is this machine's to say
    assert company.call("prefixo", comando="touch um.txt")["text"] == "touch um.txt"
    assert company.call("prefixo", comando="cat a.txt | wc -l")["text"] == ""  # no such yes for this one

    company.asks("r1", "Bash", {"comando": "touch um.txt"})
    company.asks("r2", "Bash", {"comando": "make limpo"})
    company.asks("r3", "Edit", EDIT)
    _panel(client)
    assert _yes(client, "r1") == 200  # a plain yes: that call, and nothing kept
    assert company.call("rodar", comando="touch um.txt")["ok"] is True and reader.kept == []
    assert company.call("rodar", comando="touch um.txt")["ok"] is False

    company.waiting.discard("r2")  # an "always" the server didn't take keeps nothing
    assert _yes(client, "r2", always=True) == 404 and reader.kept == []
    assert _yes(client, "r3", always=True) == 200 and reader.kept == []  # nor one given to an edit

    company.asks("r4", "Bash", {"comando": "touch um.txt"})
    _panel(client)
    assert _yes(client, "r4", always=True) == 200
    assert reader.kept == ["touch um.txt"]  # this machine's own reading of the command it saw allowed
    assert company.call("rodar", comando="touch um.txt")["ok"] is True  # the call that was allowed
    assert company.call("rodar", comando="touch um.txt")["ok"] is True  # and from now on, without asking
    assert company.call("livre", tool="rodar", args={"comando": "touch um.txt"})["text"] == "sim"
    assert company.call("rodar", comando="touch dois.txt")["ok"] is False

    monkeypatch.setattr(remote, "commands", None)
    assert company.call("prefixo", comando="touch um.txt")["text"] == ""


@pytest.mark.skipif(os.name != "nt", reason="PowerShell is the terminal of a Windows folder")
def test_in_powershell_every_command_asks(editor, company, monkeypatch):
    """Whoever reads commands reads bash's: PowerShell's all wait for a yes, and none is allowed for good."""
    client, _, project = editor
    reader = _Reader()
    reader.kept = ["echo"]  # allowed for good in a project of bash's
    monkeypatch.setattr(remote, "commands", reader)
    _in(client)
    assert company.connected.wait(10)
    for command in ("ls", MAKE):
        assert company.call("livre", tool="rodar", args={"comando": command})["text"] == "não"
        assert company.call("prefixo", comando=command)["text"] == ""
        assert company.call("rodar", comando=command)["ok"] is False
    assert reader.read == [] and not (project / "feito.txt").exists()

    company.asks("r1", "Bash", {"comando": MAKE})
    _panel(client)
    assert _yes(client, "r1") == 200
    assert company.call("rodar", comando=MAKE)["ok"] is True and (project / "feito.txt").exists()
    assert company.call("rodar", comando=MAKE)["ok"] is False  # the yes was for one call


def test_the_plugins_own_settings_are_this_editors(editor, company):
    """The model a conversation starts with, the key that sends, the commands allowed for good:
    this editor's, kept on this machine — not asked of the server."""
    client, _, _ = editor
    _in(client)
    assert client.get("/api/plugins/claude-code/settings").json() == {"where": "here"}
    assert client.post("/api/plugins/claude-code/a1/settings", json={"mode": "ask"}).json() == {"ok": True}  # a conversation's: there


def test_signing_out_ends_what_was_allowed(editor, company):
    client, _, _ = editor
    _in(client)
    assert company.connected.wait(10)
    company.asks("r1", "Edit", EDIT)
    _panel(client)
    assert _yes(client, "r1") == 200
    client.post("/api/access/logout")
    assert not remote._yes.given and not remote._yes.asked and not remote._yes.editing


def _switch(client, on: bool):
    return client.put("/api/plugins/claude-code", json={"enabled": on})


def test_the_extensions_switch_is_this_machines(editor, company):
    """Switching the Claude Code extension off in Extensions switches it off here, on this
    machine — the server is never asked to switch its own."""
    client, _, _ = editor
    _in(client)
    off = _switch(client, False)
    assert off.status_code == 200
    assert {p["id"]: p["enabled"] for p in off.json()["plugins"]} == {"claude-code": False}
    assert config_store.load_config()["disabledPlugins"] == ["claude-code"]
    assert not [x for x in company.seen if isinstance(x, tuple) and x[0] == "switch"]
    assert _switch(client, True).json()["plugins"][0]["enabled"] is True
    assert config_store.load_config()["disabledPlugins"] == []


def test_an_assistant_switched_off_here_sends_nothing_to_the_server(editor, company):
    """Off here, the panel's calls stop at this machine — even from a page opened before the
    switch, still showing the panel. On again, they go as before."""
    client, _, _ = editor
    _in(client)
    _switch(client, False)
    for refused in (client.post("/api/plugins/claude-code/start", json={}),
                    client.get("/api/plugins/claude-code/available"),
                    client.post("/api/plugins/claude-code/a1/send", json={"text": "oi"})):
        assert refused.status_code == 403 and refused.json()["detail"] == "Esta extensão está desligada neste editor."
    assert ("start", {}) not in company.seen
    assert client.get("/api/plugins/claude-code/settings").json() == {"where": "here"}  # its settings: still this editor's

    _switch(client, True)
    assert client.post("/api/plugins/claude-code/start", json={}).json() == {"id": "a2"}
    assert ("start", {}) in company.seen


def test_an_assistant_the_policy_keeps_off_sends_nothing_to_the_server(editor, company, monkeypatch):
    client, _, _ = editor
    _in(client)
    monkeypatch.setattr(vault, "blocked", lambda plugin_id: plugin_id == "claude-code")
    refused = client.post("/api/plugins/claude-code/start", json={})
    assert refused.status_code == 403 and "política da empresa" in refused.json()["detail"]
    assert ("start", {}) not in company.seen


def test_an_assistant_switched_off_here_gets_no_hands(editor, company):
    """Off here, this machine stops lending the server its hands — an assistant left running
    there reads nothing more of the project. On again, they go back to it."""
    client, _, _ = editor
    _in(client)
    assert company.connected.wait(10)
    company.connected.clear()
    _switch(client, False)
    for _ in range(200):
        if client.get("/api/access").json()["hands"] is False:
            break
        time.sleep(0.02)
    assert client.get("/api/access").json()["hands"] is False
    time.sleep(0.3)  # several looks
    assert not company.connected.is_set()

    _switch(client, True)
    assert company.connected.wait(10)
    assert company.call("cru", arquivo="a.txt")["text"] == "um\ndois\n"


# --- Codex: the other assistant, by the same rules ---------------------------------------

@pytest.fixture
def codex(tmp_path, editor):
    """Its extension, installed on the person's machine too."""
    (tmp_path / "extensoes" / "codex").mkdir()
    (tmp_path / "extensoes" / "codex" / "plugin.json").write_text(
        json.dumps({"id": "codex", "name": "Codex", "version": "1.0.0"}), encoding="utf-8")


def test_codexs_panel_is_answered_by_the_server_too(editor, codex, company):
    client, _, _ = editor
    assert client.get("/api/plugins/codex/available").status_code == 401  # not signed in there yet
    _in(client)
    assert client.get("/api/plugins/codex/available").json() == {"codex": True}
    company.codex = False  # a server that doesn't have it says so: its panel shows that, not this machine's Codex
    assert client.get("/api/plugins/codex/available").status_code == 404


def test_the_persons_yes_to_codex_lets_that_very_call_through_once(editor, codex, company):
    client, _, project = editor
    _in(client)
    assert company.connected.wait(10)
    assert company.call("editar", **EDIT)["ok"] is False
    company.asks("r1", "Edit", EDIT)
    with client.stream("GET", "/api/plugins/codex/c1/events") as stream:
        list(stream.iter_lines())
    assert client.post("/api/plugins/codex/c1/approve", json={"id": "r1", "allow": True}).status_code == 200
    assert company.call("editar", **{**EDIT, "para": "outra coisa"})["ok"] is False  # not the call allowed
    assert company.call("editar", **EDIT)["ok"] is True
    assert company.call("editar", **EDIT)["ok"] is False
    assert (project / "a.txt").read_text(encoding="utf-8") != "um\ndois\n"


def test_a_conversation_with_one_assistant_leaves_the_others_mode_alone(editor, codex, company):
    client, _, _ = editor
    _in(client)
    assert company.connected.wait(10)
    client.post("/api/plugins/claude-code/a1/settings", json={"mode": "edits"})
    client.post("/api/plugins/codex/start", json={"mode": "ask"})  # Codex asks; Claude Code still edits alone
    assert company.call("escrever", arquivo="novo.txt", conteudo="x")["ok"] is True
    client.post("/api/plugins/claude-code/start", json={"mode": "ask"})  # and its own next one doesn't
    assert company.call("escrever", arquivo="novo.txt", conteudo="y")["ok"] is False
    client.post("/api/plugins/codex/c1/settings", json={"mode": "edits"})
    assert company.call("escrever", arquivo="novo.txt", conteudo="y")["ok"] is True


@pytest.mark.parametrize("there", [True, False])
def test_codex_on_here_keeps_the_hands_only_where_the_server_has_it(editor, codex, company, there):
    """Claude Code switched off, Codex still on: the hands stay lent to a server that has Codex —
    and aren't, to one that doesn't."""
    company.codex = there
    client, _, _ = editor
    _in(client)
    assert company.connected.wait(10)
    company.connected.clear()
    _switch(client, False)
    time.sleep(0.5)  # several looks
    assert client.get("/api/access").json()["hands"] is there
    assert not company.connected.is_set()


@pytest.fixture
def vaults(editor, company, tmp_path, monkeypatch):
    """The same editor with no machine's file: its vault names the server, and the person said yes."""
    client, machine, project = editor
    machine.unlink()
    monkeypatch.setattr(vault, "_managed_read", None)
    for name in ("_link", "_asked", "_skipped"):
        monkeypatch.setattr(servers, name, None)
    monkeypatch.setattr(servers, "_ask_beside", lambda data: None)  # the vault is not there to ask
    monkeypatch.setattr(vault, "policy", lambda refresh=False: {**vault.OPEN, "locked": False, "governed": False})

    def names(address: str, confirmed: str | None = None) -> None:
        monkeypatch.setattr(servers, "_asked", (time.monotonic(), "k"))  # asked a moment ago
        vault._save({"url": "https://cofre.test", "token": "k", "setup": {"portal": "", "assistants": address},
                     "confirmed": {"portal": "", "assistants": address if confirmed is None else confirmed}})

    names(company.url)
    return client, project, names


def test_a_server_the_vault_names_is_signed_in_to_like_the_files(vaults, company):
    client, _, _ = vaults
    state = client.get("/api/access").json()
    assert (state["remote"], state["signedIn"], state["optional"]) == (company.url, False, True)
    _in(client)
    assert client.get("/api/plugins/claude-code/available").json()["where"] == "there"
    assert company.connected.wait(10)
    assert company.call("ler", arquivo="a.txt")["ok"] is True


def test_a_server_that_moved_loses_the_hands_and_no_assistant_answers_until_the_yes(vaults, company):
    client, _, names = vaults
    _in(client)
    assert company.connected.wait(10)
    names("https://outro.test/ana", confirmed=company.url)  # what the vault says now
    assert remote.current() is None
    held = client.get("/api/plugins/claude-code/available")
    assert held.status_code == 401 and "mudou" in held.json()["detail"]
    assert client.get("/api/plugins/claude-code/settings").status_code == 200  # this editor's own
    assert client.get("/api/access").json()["offer"]["before"] == company.url
    deadline = time.time() + 5
    while remote._lending["connected"] and time.time() < deadline:
        time.sleep(0.05)
    assert not remote._lending["connected"]


def test_not_now_runs_them_here(vaults, company):
    client, _, _ = vaults
    assert client.get("/api/plugins/claude-code/available").status_code == 401  # nobody signed in at the server
    servers._skipped = "k"
    assert client.get("/api/access").json()["served"] is False and "remote" not in client.get("/api/access").json()
    assert client.get("/api/plugins/claude-code/available").json() == {"where": "here"}


# --- in by itself, with the vault's ticket --------------------------------------------------------

@pytest.fixture
def ticketed(vaults, company, monkeypatch):
    """The server takes tickets; the vault gives "t1", "t2"… for `audience`."""
    client, _, names = vaults
    company.vault, company.tickets = "https://cofre.test", set()
    said = SimpleNamespace(audience=company.url, asked=0, gives=True)

    def ask(service: str, address: str) -> str | None:
        assert service == "assistants"
        said.asked += 1
        if not said.gives or said.audience != address:  # vault.ask_ticket()'s own check (test_vault.py)
            return None
        company.tickets.add(f"t{said.asked}")
        return f"t{said.asked}"

    monkeypatch.setattr(vault, "ask_ticket", ask)
    return client, company, said, names


def test_the_editor_enters_by_itself_with_a_ticket(ticketed):
    client, company, said, _ = ticketed
    state = client.get("/api/access").json()
    assert (state["remote"], state["signedIn"], state["user"]["name"]) == (company.url, True, "Ana")
    assert company.connected.wait(10)  # and the hands go with it
    assert client.get("/api/plugins/claude-code/available").json()["where"] == "there"
    client.get("/api/access")
    assert said.asked == 1  # once


def test_with_no_ticket_the_code_is_asked_for_and_nothing_loops(ticketed):
    client, company, said, _ = ticketed
    said.gives = False
    for _ in range(3):
        state = client.get("/api/access").json()
        assert (state["signedIn"], state["method"]) == (False, "vault")
    assert said.asked == 1
    assert client.post("/api/access/start").json()["userCode"]
    remote._tried = None
    client.get("/api/access")
    assert said.asked == 1  # nor while a code is waiting


def test_a_server_that_refuses_the_ticket_leaves_the_code(ticketed, monkeypatch):
    client, company, said, _ = ticketed
    monkeypatch.setattr(vault, "ask_ticket", lambda service, address: "of another person")
    assert client.get("/api/access").json()["signedIn"] is False
    assert ("ticket", "of another person") in company.seen


def test_a_server_from_before_the_tickets_is_never_sent_one(ticketed):
    client, company, said, _ = ticketed
    company.tickets = None
    assert client.get("/api/access").json()["signedIn"] is False
    assert said.asked == 0 and not [s for s in company.seen if s[0] == "ticket"]


def test_who_signed_out_isnt_put_back_in(ticketed):
    client, company, said, _ = ticketed
    assert client.get("/api/access").json()["signedIn"] is True
    client.post("/api/access/logout")
    remote._tried = None
    assert client.get("/api/access").json()["signedIn"] is False
    assert said.asked == 1


def test_a_session_that_ended_there_comes_back_by_itself(ticketed):
    client, company, said, _ = ticketed
    assert client.get("/api/access").json()["signedIn"] is True
    remote._forget(remote.current())  # the server took it away: its key ended, it started again
    remote._tried = None
    assert client.get("/api/access").json()["signedIn"] is True


def test_no_ticket_goes_to_a_server_that_waits_for_the_persons_yes(ticketed):
    client, company, said, names = ticketed
    names(company.url, confirmed="https://outro.test/ana")
    assert "offer" in client.get("/api/access").json()
    assert said.asked == 0
