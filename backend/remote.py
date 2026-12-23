"""The assistants on the company's server, this editor on the person's machine.

The machine's file names the server ("assistants": its address — vault.managed()) — or, where the
file doesn't say, the company's vault does, and the person said yes to that address (company.py).
Then:

- the person signs in to it when the editor opens (access.py shows how; here, the server is
  asked), the way the server says one does: through the company's vault — a code the person
  approves there with their own account (start(), poll()) — or with a user and a password of the
  server's own (sign_in()). The session it gives stays in this process: closing the editor ends
  it here. A server that takes the vault's tickets is entered by itself (_enter_by_ticket()): this
  editor is already the person's at that vault, and they approve nothing again;
- what the editor's page asks of an assistant's plugin (PLUGINS: /api/plugins/claude-code/…,
  /api/plugins/codex/…) goes to the server's same plugin (Proxy; one the server doesn't have is a
  404): the conversation, the approvals, the assistant's own sign-in — all of it there, where the
  assistant runs, under the company's check of every message;
- and this machine lends its hands (hands.py), by a connection it opens to the server and keeps
  open (the server never reaches a person's machine): the assistant there reads and edits the
  project's files and runs commands in its terminal — here, in the folder open in the editor.

No assistant runs on this machine, and none needs to be installed on it.

What the hands do to the project is the person's to allow, and this machine doesn't take the
server's word for it. Reading goes ahead. Editing, writing a file and running a command wait for
a yes this machine saw: the server's request for one and the person's answer both cross this
editor (Proxy), which keeps, for each yes, the very call it was given to — and the hands let
through that call, once (_Yes). An edit also goes ahead while the person has the conversation on
"edit automatically", set from this editor. A call the server sends on its own — by a fault, or
by someone who took it over — is refused, and says so.

Two kinds of command need no yes, as with an assistant that runs on this machine: one that only
reads, inside the project (`git status`, `ls`, `grep`…), and one the person allowed for good
("always allow": `python -m pytest`). Which commands those are is this machine's own reading of
each, and its own list (`commands`: the Claude Code plugin's, when it is installed here) — never
the server's. The server asks before it shows a request ("livre": would this call wait for a
yes? "prefixo": what would "always allow" remember of it?), the hands read the command again when
it comes, and what joins the list is what this machine made of a command it saw the person
allow for good. The plugin's own settings — that list among them — are this editor's: they
aren't asked of the server.

Each window of the editor is a process of its own, on its own folder: its own session at the
server, its own hands. WINDOW tells them apart there — in the hands' first message and in every
call forwarded — so a conversation started in one window works on that window's project, and one
started in another window doesn't end it (the core's routers/mcp.py says how it travels).

Whether an assistant is on is this machine's too. Its switch in Extensions (PUT /api/plugins/
claude-code, the editor's own) is answered here, never by the server; and an assistant switched
off here — by the person, or kept off by the company's policy — sends nothing to the server: the
calls of a panel still open are refused here (_off), and the hands are withdrawn (_lend).
"""

import asyncio
import concurrent.futures
import json
import logging
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any

import httpx
from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

import company
import hands
import plugin_sources
import plugins
import tls
import vault
from fastapi import HTTPException

from i18n import http_error, t
from routers import mcp
from routers.fs import _workspace_root
from wsl_utils import wsl_target

log = logging.getLogger(__name__)

PLUGINS = ("claude-code", "codex")  # the assistants that run on the server: their plugins' calls go there
HANDS = "/api/plugins/maquina/ws"
SENT = ("content-type", "accept", "accept-language", "last-event-id")  # of the page's request, to the server
KEPT = ("content-type", "cache-control", "content-disposition", "retry-after")  # of its answer, to the page
LOOK = 2.0  # seconds between looks at whether the folder open here is still the one the server was told
STANDS = 600  # seconds a yes stands, waiting for the call it was given to
NATIVE = {"editar": "Edit", "escrever": "Write", "rodar": "Bash"}  # the hands' tools, as the panel asks for them

_lock = threading.Lock()
_session: dict[str, Any] | None = None  # {"server", "cookie", "user"} — None: nobody signed in
_lending = {"connected": False}
_how: dict[str, Any] = {}  # how one signs in to the server, as it last said: {"server", "at", "method", "vault"}
_signing: dict[str, Any] | None = None  # a sign-in through the vault under way: {"server", "client", "shown"}
_entering = threading.Lock()  # one entering by itself at a time: the page's questions come together
_tried: tuple[str, float] | None = None  # (the server, when) a ticket was last tried
_left = False  # the person signed out of the server: in again only by their own hand
AGAIN = 30  # seconds before another ticket is tried at the same server
ASKED = 60  # seconds the server's word on how one signs in stands
WINDOW = secrets.token_hex(8)  # this window — this process — to the server (the docstring)


def server() -> str | None:
    """The address of the server the assistants run on — None when this machine's editor runs
    its own (nobody names a server, or the person didn't say yes to the one the vault names), or
    is itself such a server."""
    machine = vault.managed() or {}
    return None if machine.get("server") else machine.get("assistants") or company.assistants() or None


def current() -> dict[str, Any] | None:
    """The session at the server, while it is still the one named (server())."""
    with _lock:
        mine = _session
    return mine if mine and mine["server"] == server() else None


def how(base: str) -> dict[str, Any]:
    """How one signs in to the server — it says (its GET /api/access): through the company's
    vault, where the person approves a code with their account ("vault", and the vault's
    address), or with a user and a password of the server's own ("password"). None when it
    doesn't say — it wasn't reached, or what answered was something before it (a proxy with the
    server down, a network's own page): never a guess, since the form of a password at a server
    with none makes a right password look wrong. That isn't kept: the next question asks again.
    "ticket": whether it also takes the vault's (_enter_by_ticket())."""
    now = time.monotonic()
    with _lock:
        if _how.get("server") == base and now - _how["at"] < ASKED:
            return {"method": _how["method"], "vault": _how["vault"], "ticket": _how["ticket"]}
    try:
        answer = httpx.get(f"{base}/api/access", verify=tls.context(), timeout=10)
        said = answer.json()
    except (httpx.HTTPError, ValueError) as error:
        log.info("how one signs in to %s: %s", base, type(error).__name__)
        return {"method": None, "vault": "", "ticket": False}
    if answer.status_code != 200 or not isinstance(said, dict) or said.get("method") not in ("vault", "password"):
        log.info("how one signs in to %s: it didn't say (%s)", base, answer.status_code)
        return {"method": None, "vault": "", "ticket": False}
    found = {"method": said["method"], "vault": str(said.get("vault") or ""), "ticket": said.get("ticket") is True}
    with _lock:
        _how.update(server=base, at=now, **found)
    return found


def state() -> dict[str, Any]:
    """What the page needs before anything else (access.py: GET /api/access)."""
    company.look()
    waiting = {name: said for name, said in (("link", company.link()), ("offer", company.offer())) if said}
    if not waiting and (list_ := plugin_sources.choose()):
        waiting = {"choose": list_}
    base = server()
    if base is None or waiting:  # what the person decides first may change the server
        return {"served": False, **waiting}
    said = how(base) if current() is None else None
    if said and said["ticket"]:
        _enter_by_ticket(base)
    mine = current()
    said = said or how(base)
    with _lock:
        shown = _signing["shown"] if _signing and _signing["server"] == base else None
    # one the vault named, and not the machine's file: the person may go on without it
    optional = {"optional": True} if base == company.assistants() else {}
    return {"served": False, "remote": base, "method": said["method"], "vault": said["vault"], "signedIn": mine is not None, **optional,
            "user": mine and mine["user"], "hands": _lending["connected"], "pending": None if mine else shown}


def _enter_by_ticket(base: str) -> None:
    """Signs in to the server with a ticket of the vault this editor is connected to. Nothing is said
    when it doesn't work: the page shows the sign-in there always was, with its code.

    The ticket goes to `base` and nowhere else, and only when the vault made it for that very
    address: one the person said yes to, or the machine's file names (server())."""
    global _tried
    with _entering:
        now = time.monotonic()
        with _lock:
            waiting = _left or _signing is not None or (_tried and _tried[0] == base and now - _tried[1] < AGAIN)
            if waiting or _session is not None and _session["server"] == base:
                return
            _tried = (base, now)
        ticket = vault.ask_ticket("assistants", base)
        if ticket is None:
            return
        try:
            with httpx.Client(base_url=base, verify=tls.context(), timeout=20) as client:  # redirects aren't followed
                answer = client.post("/api/access/ticket", json={"ticket": ticket})
                if answer.status_code == 200 and answer.json().get("status") == "approved":
                    _enter(base, client, "")
                else:
                    log.info("%s didn't take the ticket (%s)", base, answer.status_code)
        except (httpx.HTTPError, ValueError, AttributeError) as error:
            log.info("the ticket at %s: %s", base, type(error).__name__)


def _enter(base: str, client: httpx.Client, fallback: str) -> None:
    """The server took the sign-in: its session stays with this editor, and the hands go to it."""
    global _session, _left
    who = client.get("/api/access").json().get("user") or {"name": fallback, "email": fallback}
    cookie = "; ".join(f"{name}={value}" for name, value in client.cookies.items())
    mine = {"server": base, "cookie": cookie, "user": who}
    _yes.clear()  # what an earlier session allowed ended with it
    with _lock:
        _session, _left = mine, False
    threading.Thread(target=_lend, args=(mine,), name="hands", daemon=True).start()


def _not_taken(base: str, way: str) -> HTTPException:
    """The server didn't take a sign-in by `way` as one at all — it has another way by now (404:
    the page asks again which, and shows it), or it isn't the server that answered."""
    with _lock:
        _how.clear()
    if how(base)["method"] in (None, way):
        return http_error(502, "remote.unreachable", server=base)
    return http_error(404, "remote.otherWay", server=base)


def sign_in(user: str, password: str) -> bool:
    """The server's own sign-in, with what the person typed: its session, kept here. False only
    when the server itself says they are wrong."""
    base = server()
    if base is None:
        raise http_error(404, "access.notServed")
    try:
        with httpx.Client(base_url=base, verify=tls.context(), timeout=20) as client:
            answer = client.post("/api/access/login", json={"user": user, "password": password})
            if answer.status_code == 429:
                raise http_error(429, "access.tooMany")
            if answer.status_code != 200:
                raise _not_taken(base, "password")
            if answer.json().get("status") != "approved":
                return False
            _enter(base, client, user)
    except (httpx.HTTPError, ValueError):
        raise http_error(502, "remote.unreachable", server=base) from None
    return True


def start() -> dict[str, Any]:
    """A sign-in through the company's vault begins, at the server: the code to show, and the
    vault's page where the person approves it with their own account — its password is typed
    there, never here. This editor is the browser the server keeps the request for (its cookies)."""
    global _signing
    base = server()
    if base is None:
        raise http_error(404, "access.notServed")
    cancel()  # starting again: the one before goes
    client = httpx.Client(base_url=base, verify=tls.context(), timeout=20)
    try:
        answer = client.post("/api/access/start")
        said = answer.json()
    except (httpx.HTTPError, ValueError):
        client.close()
        raise http_error(502, "remote.unreachable", server=base) from None
    if answer.status_code != 200 or not isinstance(said, dict) or not said.get("userCode"):
        client.close()
        if answer.status_code == 404:
            raise _not_taken(base, "vault")
        detail = said.get("detail") if isinstance(said, dict) else None
        raise HTTPException(answer.status_code if answer.status_code >= 400 else 502,
                            detail if isinstance(detail, str) else t("remote.unreachable", server=base))
    shown = {key: said.get(key) for key in ("userCode", "verificationUrl", "interval")}
    with _lock:
        _signing = {"server": base, "client": client, "shown": shown}
    return shown


def poll() -> dict[str, str]:
    """Whether the person decided at the vault — approved: this editor is in, as with a password."""
    global _signing
    with _lock:
        under_way = _signing
    if under_way is None or under_way["server"] != server():
        return {"status": "none"}
    client = under_way["client"]
    try:
        status = str(client.post("/api/access/poll").json().get("status") or "none")
        if status == "pending":
            return {"status": "pending"}
        if status == "approved":
            _enter(under_way["server"], client, "")
    except (httpx.HTTPError, ValueError, AttributeError):
        raise http_error(502, "remote.unreachable", server=under_way["server"]) from None
    with _lock:
        if _signing is under_way:
            _signing = None
    client.close()
    return {"status": status}


def cancel() -> None:
    """The person gave the sign-in up, or began another."""
    global _signing
    with _lock:
        under_way, _signing = _signing, None
    if under_way is not None:
        try:
            under_way["client"].post("/api/access/cancel")
        except httpx.HTTPError:
            pass  # the request there runs out by itself
        under_way["client"].close()


def sign_out() -> None:
    global _session, _left
    cancel()
    with _lock:
        mine, _session = _session, None
        _left = True
    _yes.clear()
    if mine:
        try:
            httpx.post(f"{mine['server']}/api/access/logout", headers={"cookie": mine["cookie"]}, verify=tls.context(), timeout=10)
        except httpx.HTTPError:
            pass  # the session there runs out by itself


def _forget(mine: dict[str, Any]) -> None:
    """The server no longer takes this session: the page signs in again."""
    global _session
    with _lock:
        if _session is mine:
            _session = None
    _yes.clear()


# --- the person's yes, as this machine saw it ---------------------------------------------

class _Yes:
    """What the person allowed in this editor's panel, from what crossed this machine: the
    server's requests (an "approval" event of a tool that acts here: its name as the panel shows
    it, and the call as it was made — "asked") and the page's answers to them."""

    def __init__(self):
        self.lock = threading.Lock()
        # a conversation is (its assistant's plugin, its id): each assistant has its own
        self.asked: dict[tuple[tuple[str, str], str], dict[str, Any]] = {}  # (conversation, request) → {"name", "asked"}
        self.given: list[dict[str, Any]] = []  # {"name", "asked", "until"}: each lets one call through
        self.editing: set[tuple[str, str]] = set()  # the conversations on "edit automatically"

    def clear(self) -> None:
        with self.lock:
            self.asked.clear()
            self.given.clear()
            self.editing.clear()

    def request(self, conversation: tuple[str, str], event: dict[str, Any]) -> None:
        key = (conversation, str(event.get("id")))
        if event.get("kind") == "approval" and isinstance(event.get("asked"), dict) and event.get("id"):
            with self.lock:
                self.asked[key] = {"name": event.get("name"), "asked": event["asked"]}
        elif event.get("kind") == "decided":  # answered already (a stream read again from its start)
            with self.lock:
                self.asked.pop(key, None)

    def answer(self, conversation: tuple[str, str], body: dict[str, Any]) -> dict[str, Any] | None:
        """The page's answer to a request, on its way to the server: a yes becomes one call's pass."""
        with self.lock:
            request = self.asked.pop((conversation, str(body.get("id"))), None)
            if not body.get("allow"):
                return None
            if body.get("all_edits"):
                self.editing.add(conversation)
            if request is None:
                return None
            given = {**request, "until": time.monotonic() + STANDS}
            self.given.append(given)
            return given

    def take_back(self, given: dict[str, Any] | None) -> None:
        """The server didn't take the answer (the request was no longer waiting): no pass."""
        with self.lock:
            if given in self.given:
                self.given.remove(given)

    def mode(self, conversation: tuple[str, str], mode: Any, alone: bool = False) -> None:
        with self.lock:
            if alone:  # a new conversation: the one before it, with the same assistant, ended
                self.editing = {one for one in self.editing if one[0] != conversation[0]}
            (self.editing.add if mode == "edits" else self.editing.discard)(conversation)

    def allows(self, tool: str, args: Any) -> bool:
        """Whether the hands may do this call: one the person said yes to — that very call, once
        — or an edit while a conversation is on "edit automatically"."""
        now = time.monotonic()
        with self.lock:
            self.given = [given for given in self.given if given["until"] > now]
            for given in self.given:
                if given["name"] == NATIVE.get(tool) and given["asked"] == args:
                    self.given.remove(given)
                    return True
            return tool in ("editar", "escrever") and bool(self.editing)


_yes = _Yes()

# The reading of commands, by whoever can read them — the Claude Code plugin, with what it already
# does for a command its own assistant wants to run here (its commands.py), over its own list of
# the commands allowed for good. None, with nobody to read them: every command asks.
#   .free(command, root)  whether it runs without asking, in the project at `root`
#   .prefix(command)      what "always allow" would remember of it, or None
#   .always(command)      the person allowed it for good: its prefix joins the list
commands: Any = None


def _bash(root: Path) -> bool:
    """Whether the project's terminal is one whose commands are read here: not PowerShell's."""
    return commands is not None and (os.name != "nt" or wsl_target(str(root)) is not None)


def free(root: Path, tool: str, args: Any) -> bool:
    """A call the hands do without the person's yes: a command that only reads, or one allowed
    for good — by this machine's own reading of it."""
    if tool != "rodar" or not isinstance(args, dict) or not _bash(root):
        return False
    try:
        return bool(commands.free(str(args.get("comando") or ""), root))
    except Exception:  # noqa: BLE001 — a command it can't read is one that asks
        return False


def prefix(root: Path, args: Any) -> str:
    """What "always allow" would remember of a command — "": nothing (the panel offers no such yes)."""
    if not isinstance(args, dict) or not _bash(root):
        return ""
    try:
        return str(commands.prefix(str(args.get("comando") or "")) or "")
    except Exception:  # noqa: BLE001
        return ""


def _for_good(given: dict[str, Any] | None) -> None:
    """The person said "always allow" to a command, in this editor's panel: this machine keeps
    what it makes of that command itself — the server names nothing for the list."""
    command = ((given or {}).get("asked") or {}).get("comando")
    if commands is None or (given or {}).get("name") != "Bash" or not isinstance(command, str):
        return
    try:
        commands.always(command)
    except Exception:  # noqa: BLE001 — not kept: it asks again
        log.exception("always allow")


# In English, as everything the hands answer (hands.py says why)
REFUSED = ("This machine didn't do the call: it only edits, writes or runs what the person allowed in its own "
           "Fluxa Code, and it saw no yes for this one. Ask again, from the panel.")


# --- the hands ------------------------------------------------------------------------

def _folder():
    try:
        return _workspace_root()
    except Exception:  # noqa: BLE001 — no folder open yet, or it went away
        return None


def _off(plugin: str) -> str | None:
    """Why an assistant's plugin is off in this editor (the message's key) — None: it is on."""
    if vault.blocked(plugin):
        return "plugins.blockedByPolicy"
    return None if plugins.switched_on(plugin) else "plugins.switchedOff"


def _there_now(mine: dict[str, Any]) -> tuple[str, ...]:
    """Which of the assistants the server has (its GET /api/plugins) — all of them when it doesn't
    say. One it doesn't have, on here, is no reason to lend it this machine's hands (_wanted)."""
    try:
        said = httpx.get(f"{mine['server']}/api/plugins", headers={"cookie": mine["cookie"]}, verify=tls.context(), timeout=10).json()
        on = {plugin["id"] for plugin in said["plugins"] if plugin.get("enabled", True)}
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return PLUGINS
    return tuple(plugin for plugin in PLUGINS if plugin in on)


def _wanted(mine: dict[str, Any]) -> bool:
    """Whether an assistant that runs on the server is on here — with none, no hands are lent."""
    return any(_off(plugin) is None for plugin in mine.get("assistants", PLUGINS))


def _lend(mine: dict[str, Any]) -> None:
    """This machine's hands, for as long as the session stands: connected to the server, and
    connected again when the connection drops or the person opens another folder. With no folder
    open, or the assistant switched off here, there is nothing to lend: it looks again."""
    address = mine["server"].replace("http", "ws", 1) + HANDS
    wait = 1.0
    while current() is mine:
        company.look_beside()  # the vault may name another server: this one is no longer current()
        root = _folder() if _wanted(mine) else None
        if root is None:
            time.sleep(LOOK)
            continue
        mine["assistants"] = _there_now(mine)
        if not _wanted(mine):  # what is on here, the server doesn't have
            time.sleep(LOOK)
            continue
        try:
            with connect(address, additional_headers={"Cookie": mine["cookie"]}, max_size=16_000_000,
                         open_timeout=15, ssl=tls.context() if address.startswith("wss:") else None) as socket:
                socket.send(json.dumps({**hands.about(root), "janela": WINDOW}, ensure_ascii=False))
                wait = 1.0
                _lending["connected"] = True
                _serve(socket, mine, root)
        except (OSError, WebSocketException, TimeoutError) as error:
            log.info("the hands' connection to %s: %s", mine["server"], type(error).__name__)
        finally:
            _lending["connected"] = False
        time.sleep(wait)
        wait = min(wait * 2, 30.0)


def _serve(socket, mine: dict[str, Any], root) -> None:
    sending = threading.Lock()

    def answer(call: dict[str, Any]) -> None:
        tool, args = str(call.get("tool")), call.get("args")
        try:
            if tool == "livre":  # the server asks, before it shows a request: would this call wait for a yes?
                of = args if isinstance(args, dict) else {}
                done = "sim" if free(root, str(of.get("tool")), of.get("args")) else "não"
            elif tool == "prefixo":  # and, for the request's "always allow": what this machine would keep
                done = prefix(root, args)
            elif tool in hands.CHANGES and not free(root, tool, args) and not _yes.allows(tool, args):
                raise hands.Refused(REFUSED)
            else:
                done = hands.run(root, tool, args)
            said = {"id": call.get("id"), "ok": True, "text": done}
        except hands.Refused as refused:
            said = {"id": call.get("id"), "ok": False, "text": str(refused)}
        except Exception as error:  # noqa: BLE001 — a tool's failure is its answer
            said = {"id": call.get("id"), "ok": False, "text": f"{type(error).__name__}: {error}"}
        with sending:
            try:
                socket.send(json.dumps(said, ensure_ascii=False))
            except (OSError, WebSocketException):
                pass  # the connection went: the server tells the assistant

    with concurrent.futures.ThreadPoolExecutor(max_workers=4, thread_name_prefix="hands") as pool:
        while current() is mine and _folder() == root and _wanted(mine):
            company.look_beside()
            try:
                message = socket.recv(timeout=LOOK)
            except TimeoutError:
                continue
            try:
                call = json.loads(message)
            except ValueError:
                continue
            if isinstance(call, dict):
                pool.submit(answer, call)


# --- the assistants' plugins, at the server ---------------------------------------------

def _there(path: str) -> bool:
    """A call to an assistant's plugin (/api/plugins/claude-code/…) — not /api/plugins/claude-code
    itself, the editor's switch for it: this machine's."""
    return any(path.startswith(f"/api/plugins/{plugin}/") for plugin in PLUGINS)


async def _say(send, status: int, detail: str) -> None:
    body = json.dumps({"detail": detail}).encode()
    await send({"type": "http.response.start", "status": status, "headers": [
        (b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})


def _call(path: str) -> tuple[str, str, str]:
    """(the assistant's plugin, the conversation, what is asked of it) of a call to it:
    ("codex", "a1b2", "approve") — ("codex", "", "start") for the plugin's own."""
    plugin, *parts = path.split("/")[3:]  # /api/plugins/<plugin>/…
    return (plugin, parts[0], parts[1]) if len(parts) == 2 else (plugin, "", parts[0] if parts else "")


def _json(raw: bytes) -> dict[str, Any]:
    try:
        found = json.loads(raw)
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}


class _Events:
    """The server's stream of a conversation's events, read as it goes to the page."""

    def __init__(self, conversation: tuple[str, str]):
        self.conversation, self.rest = conversation, b""

    def feed(self, chunk: bytes) -> None:
        *lines, self.rest = (self.rest + chunk).split(b"\n")
        for line in lines:
            if line.startswith(b"data: "):
                _yes.request(self.conversation, _json(line[6:]))


class Proxy:
    """Plain ASGI, inside the guard: a call to an assistant's plugin is answered by the server's
    — a stream of events as it comes, for as long as the page listens. On the way, this machine
    reads what it needs to know the person's yes (_Yes): the requests in the stream, the answers
    the page gives, the mode the person sets."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not _there(scope["path"]):
            return await self.app(scope, receive, send)
        named = server() is not None
        if not named and not company.held():  # they run here
            return await self.app(scope, receive, send)
        plugin, conversation, asked = _call(scope["path"])
        if not conversation and asked == "settings":  # the plugin's own settings: this editor's, kept here
            return await self.app(scope, receive, send)
        # switched off here: nothing goes to the server (in a thread: the policy may ask the vault)
        if (off := await asyncio.to_thread(_off, plugin)) is not None:
            return await _say(send, 403, t(off))
        if not named:  # the page asks the person (app.js, on a 401)
            return await _say(send, 401, t("company.held"))
        mine = current()
        if mine is None:
            return await _say(send, 401, t("access.signIn"))
        body = b""
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return None
            body += message.get("body", b"")
            if not message.get("more_body"):
                break
        headers = {name.decode("latin-1"): value.decode("latin-1") for name, value in scope.get("headers") or []
                   if name.decode("latin-1").lower() in SENT}
        headers |= {"cookie": mine["cookie"], "accept-encoding": "identity", mcp.WINDOW: WINDOW}
        query = scope.get("query_string", b"").decode("latin-1")
        url = f"{mine['server']}{scope['path']}" + (f"?{query}" if query else "")
        said = _json(body) if scope["method"] == "POST" and asked in ("approve", "settings", "start") else {}
        given = _yes.answer((plugin, conversation), said) if asked == "approve" else None  # before the server lets the call go
        if asked == "settings" and said.get("mode") is not None:
            _yes.mode((plugin, conversation), said["mode"])
        async with httpx.AsyncClient(verify=tls.context(), timeout=httpx.Timeout(30, read=None)) as client:  # a stream has no end to wait for
            try:
                there = await client.send(client.build_request(scope["method"], url, headers=headers, content=body),
                                          stream=True)
            except httpx.HTTPError:
                return await _say(send, 502, t("remote.unreachable", server=mine["server"]))
            try:
                if there.status_code == 401:  # the session ended there: the page signs in again
                    _forget(mine)
                if there.status_code != 200:
                    _yes.take_back(given)
                elif said.get("always"):  # "always allow", taken by the server: this machine keeps it
                    _for_good(given)
                stream = there.headers.get("content-type", "").startswith("text/event-stream")
                events = _Events((plugin, conversation)) if asked == "events" and stream and there.status_code == 200 else None
                started = bytearray() if asked == "start" and there.status_code == 200 else None
                await send({"type": "http.response.start", "status": there.status_code, "headers": [
                    (name.encode("latin-1"), value.encode("latin-1")) for name, value in there.headers.items()
                    if name.lower() in KEPT]})

                async def relay() -> None:
                    async for chunk in there.aiter_raw():
                        if events is not None:
                            events.feed(chunk)
                        if started is not None and len(started) < 65_536:
                            started.extend(chunk)
                        await send({"type": "http.response.body", "body": chunk, "more_body": True})
                    if started is not None and (new := _json(bytes(started)).get("id")):
                        # the mode the person started it on
                        _yes.mode((plugin, str(new)), said.get("mode"), alone=True)
                    await send({"type": "http.response.body", "body": b""})

                async def gone() -> None:
                    while (await receive())["type"] != "http.disconnect":
                        pass

                tasks = [asyncio.ensure_future(relay()), asyncio.ensure_future(gone())]
                _, left = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in left:  # the page stopped listening, or the answer ended
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
            finally:
                await there.aclose()
        return None
