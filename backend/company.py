"""Linking this editor to the company with one click: the vault's address a link brings, and the
servers that vault names.

**The link.** The vault's page "Install on my computer" has a button that opens this editor at

    fluxa-code://ligar?cofre=https%3A%2F%2Fcofre.company.com     (Windows makes it ligar/?cofre=)

Any site can make a link like that one, and any program of this machine can start the editor with
one. So it carries an address and nothing else, nothing else that came with it is read
(take_link()), and it does nothing by itself: the page shows the address, and only the person's
yes asks that vault to connect this editor (accept_link()) — by the pairing every connection goes
through (vault.py), approved at the vault with their password. When the editor is connected to
another vault the page shows both. Where the machine's file names the vault, a link to another
one is refused.

**The servers.** Once connected, the vault says where the company's servers are, for this person:

    GET {vault}/api/editor/setup → {portal, assistants}      "" for what the person has none of

"portal" is the source the extensions come from (plugin_sources.py), "assistants" the server the
person's AI assistants run on (remote.py). That server reads the files of the folder open here,
so an address that comes from the vault — not from the machine's file, which only its
administrator writes — is used only after the person saw it and said yes to it: that very address
(confirm()). When the vault names another, or takes it away, the editor stops and asks again
(offer()): until the answer, no assistant runs here nor there (held()). "Not now" leaves it for
the next start of the editor, and until then the assistants run on this machine, as in an editor
with no such server.

What the machine's file says of the assistants ("assistants", "" included) always wins, and an
editor that is itself served to browsers (its "server") never takes an address: it is the server
the vault names, connected as the same person.

The vault is asked every minute while somebody looks (look()), its last answer and the person's
yes are kept beside the key (vault.json) and go with it: another key, another vault, and the
person is asked again. A vault from before this answers 404: it names no server.
"""

import logging
import threading
import time
from typing import Any
from urllib.parse import parse_qs, urlsplit

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import vault
import windows_shell
from i18n import http_error

router = APIRouter(prefix="/company", tags=["company"])
log = logging.getLogger("company")

SETUP_SECONDS = 60  # the vault is asked for the servers again after this
SERVERS = ("portal", "assistants")
ACTION = "ligar"  # the one thing a link asks for

_lock = threading.Lock()
_link: dict[str, str] | None = None  # the link this window was opened by: {"vault": address, or "" when it has none}
_asked: tuple[float, str] | None = None  # (when, whose key) the vault was last asked for the servers
_skipped: str | None = None  # the key whose offer the person left for later, in this run


# --- the link ------------------------------------------------------------------------------------

def is_link(arg: str) -> bool:
    return arg.lower().startswith(f"{windows_shell.SCHEME}:")


def take_link(args: list[str]) -> bool:
    """Whether the editor was started by a link — then it waits for the page to show it, and the
    caller drops the rest of the command line: a link with quotes in it, started by another
    program of this machine, becomes arguments of whoever wrote it (--integrate…)."""
    global _link
    if not args or not is_link(args[0]):
        return False
    with _lock:
        _link = {"vault": _link_vault(args[0])}
    return True


def _link_vault(link: str) -> str:
    """The vault's address in a link — "" when it isn't one this editor knows."""
    try:
        parts = urlsplit(link)
        if parts.netloc.lower() != ACTION or parts.path not in ("", "/"):
            return ""
        (address,) = parse_qs(parts.query, strict_parsing=True)["cofre"]
        # what the person is shown to check: no letter that only looks like another one
        if not address.isascii() or not address.isprintable() or len(address) > 300:
            return ""
        where = urlsplit(address)
        if where.query or where.fragment or not where.hostname or any(c in address for c in ' \\"<>'):
            return ""
        return vault.clean_url(address)
    except (KeyError, ValueError, HTTPException):
        return ""


def link() -> dict[str, Any] | None:
    """The link waiting for the person, as the page shows it: {"vault", "connected" (the other
    vault this editor is connected to, or ""), "refused"} — refused: "bad" (not an address),
    "managed" (the machine's file names another vault, or none). None: no link, or one to the
    vault this editor is already connected to — there is nothing to ask."""
    global _link
    with _lock:
        waiting = _link
    if waiting is None:
        return None
    now, company = vault.status(), vault.managed()
    address = waiting["vault"]
    refused = "bad" if not address else "managed" if company and company["url"] != address else None
    if refused is None and now["connected"] and now["url"] == address:
        with _lock:
            _link = None
        return None
    return {"vault": address, "connected": now["url"] if now["connected"] else "",
            "managed": company["url"] if company else "", "refused": refused}


@router.post("/link")
def accept_link():
    """The person said yes to the address on the screen: that vault is asked to connect this
    editor. The address is this process' own, never the page's word for it."""
    waiting = link()
    if waiting is None or waiting["refused"]:
        raise http_error(409, "company.noLink")
    return vault.begin(waiting["vault"])  # the link stays until this editor is connected there, to try again


@router.delete("/link")
def drop_link():
    global _link
    with _lock:
        _link = None
    return {"link": None}


# --- the servers the vault names -------------------------------------------------------------------

def _address(raw: Any) -> str:
    """A server's address as the vault gave it — "" unless it is a plain https:// one."""
    if not isinstance(raw, str) or not raw:
        return ""
    try:
        parts = urlsplit(raw)
        good = (parts.scheme == "https" and parts.hostname and "@" not in parts.netloc and raw.isascii()
                and raw.isprintable() and not parts.query and not parts.fragment
                and not any(c in raw for c in ' \\"<>') and len(raw) <= 300)
    except ValueError:
        good = False
    if not good:
        log.warning("the vault gave an address that isn't a plain https:// one: not used")
        return ""
    return raw.rstrip("/")


def _takes() -> tuple[str, ...]:
    """The servers this editor would take from its vault: none when it is itself one of them, nor
    the assistants' where the machine's file already says (an editor whose administrator chose)."""
    company = vault.managed()
    if company and company.get("server"):
        return ()
    return tuple(name for name in SERVERS if name != "assistants" or not vault.managed_says("assistants"))


def _connected() -> dict[str, Any] | None:
    """What is kept beside the key — None in an editor with no vault."""
    data = vault._load()
    return data if data.get("url") and data.get("token") else None


def _kept(data: dict[str, Any], name: str) -> dict[str, str]:
    kept = data.get(name) if isinstance(data.get(name), dict) else {}
    return {server: str(kept.get(server) or "") for server in SERVERS}


def _ask(token: str) -> None:
    try:
        answer = vault._ask("/api/editor/setup")
        if not isinstance(answer, dict):
            raise vault.VaultError("not an answer")
    except vault.VaultError as err:
        if err.status == 401:  # the key was refused and forgotten, and what was kept with it
            return
        if err.status != 404:  # out of reach: the last answer stands
            log.warning("the vault's servers: %s", err)
            return
        answer = {}  # a vault from before them names none
    found = {name: _address(answer.get(name)) for name in SERVERS}
    data = vault._load()
    if data.get("token") == token and data.get("setup") != found:
        vault._save({**data, "setup": found})


def look() -> None:
    """Asks the vault for the servers when a minute went by. It waits for the answer when
    something hangs on it — nothing was ever said, or the assistants go to a server it named: one
    it no longer names isn't signed in to. Else the window opens at once, and the answer comes
    by itself."""
    if (data := _due()) is None:
        return
    if "setup" not in data or _kept(data, "confirmed")["assistants"]:
        _ask(data["token"])
    else:
        _ask_beside(data)


def look_beside() -> None:
    """look(), without ever waiting: for a loop that has its own to do (the hands', remote.py)."""
    if (data := _due()) is not None:
        _ask_beside(data)


def _due() -> dict[str, Any] | None:
    """What is kept beside the key, when the vault is to be asked now — and then not again for a
    minute, whatever comes of it."""
    global _asked
    data = _connected()
    if data is None or not _takes():
        return None
    now = time.monotonic()
    with _lock:
        if _asked and _asked[1] == data["token"] and now - _asked[0] < SETUP_SECONDS:
            return None
        _asked = (now, data["token"])
    return data


def _ask_beside(data: dict[str, Any]) -> None:
    threading.Thread(target=_ask, args=(data["token"],), name="company-setup", daemon=True).start()


def offer() -> dict[str, Any] | None:
    """What the vault names and the person hasn't said yes to: {"vault", "portal", "assistants",
    "before" (the assistants' address they had said yes to, "" the first time)} — None when there
    is nothing to ask, or they left it for later in this run. "assistants" is there when it
    changed: "" means the vault took the server away."""
    data = _connected()
    takes = _takes()
    if data is None or not takes or _skipped == data["token"]:
        return None
    said, confirmed = _kept(data, "setup"), _kept(data, "confirmed")
    # A Portal taken away asks nothing: nothing of this machine goes to it by itself.
    portal = said["portal"] if "portal" in takes else ""
    moved = "assistants" in takes and said["assistants"] != confirmed["assistants"]
    if not moved and (not portal or portal == confirmed["portal"]):
        return None
    return {"vault": data["url"], "portal": portal,
            "assistants": said["assistants"] if moved else None,
            "before": confirmed["assistants"] if moved else ""}


def held() -> bool:
    """Whether the assistants wait for the person's word on the server: neither here nor there."""
    waiting = offer()
    return waiting is not None and waiting["assistants"] is not None


def _confirmed(name: str) -> str:
    """The address of a server the vault names, once the person said yes to it as it is now."""
    data = _connected()
    if data is None or name not in _takes():
        return ""
    said = _kept(data, "setup")[name]
    return said if said == _kept(data, "confirmed")[name] else ""


def assistants() -> str:
    """"" too when the person left it for later (skip()): that is about the assistants, and a
    Portal they said yes to stays."""
    address = _confirmed("assistants")
    return address if _skipped is None or _skipped != vault._load().get("token") else ""


def portal() -> str:
    return _confirmed("portal")


class ConfirmBody(BaseModel):
    portal: str = ""
    assistants: str | None = None


@router.post("/confirm")
def confirm(body: ConfirmBody):
    """The person's yes to the addresses on the screen: the page says which ones it showed, and
    one that changed meanwhile isn't confirmed — the page shows it."""
    waiting = offer()
    if waiting is None or (body.portal, body.assistants) != (waiting["portal"], waiting["assistants"]):
        raise http_error(409, "company.changed")
    data = vault._load()
    confirmed = _kept(data, "confirmed")
    if waiting["portal"]:
        confirmed["portal"] = waiting["portal"]
    if waiting["assistants"] is not None:
        confirmed["assistants"] = waiting["assistants"]
    vault._save({**data, "confirmed": confirmed})
    return state()


@router.post("/skip")
def skip():
    """Not now: until the editor opens again, its assistants run on this machine."""
    global _skipped
    data = _connected()
    if data is not None:
        _skipped = data["token"]
    return state()


@router.get("")
def state():
    """What the page shows: the link and the offer waiting, and the servers in use."""
    return {"link": link(), "offer": offer(), "portal": portal(), "assistants": assistants()}
