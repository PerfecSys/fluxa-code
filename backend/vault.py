"""The company's vault: this editor connected to it as a person (Sear Steel speaks this).

A vault is a server that keeps the company's database connections and decides who reaches each
one — and with which account the AI assistants do. The editor never asks for the vault's
password: it asks to be connected, shows a short code, and the person approves it in the
browser, where they sign in to the vault as always (a pairing — an extension running in the
editor never sees that password). What the editor keeps is a key of its own, beside the
config, in a file only the user reads (vault.json):

    POST {url}/api/editor/pair     {name} → {device_code, user_code, verification_path,
                                             expires_in, interval}
    POST {url}/api/editor/token    {device_code} → {status: "pending"} — or, once the person
                                   approves, {status: "approved", token, user, editor, governance}
    GET  {url}/api/editor/me       (X-Vault-Token: <key>, as every call after the pairing)
    GET  {url}/api/editor/bundles  → [{name, description, environment, kind, assistant, expired}]
    GET  {url}/api/editor/bundles/{name}?role=person|assistant → {entries: {KEY: value}, …}
    GET  {url}/api/editor/policy   → {enabled, rules: {…}, sources: […], version}
    GET  {url}/api/editor/skills   → {enabled, skills: [{name, description, version}]}
    GET  {url}/api/editor/skills/{name} → {name, description, version, body}
    GET  {url}/api/editor/setup    → {portal, assistants}: the company's servers (company.py)
    POST {url}/api/editor/ticket   {service} → {ticket, audience}: to enter one of them (ask_ticket())
    POST {url}/api/editor/events   {events: [{at, assistant, tool, ok, blocked, facts}]}
    POST {url}/api/editor/logout

A bundle is a set of KEY=value the vault gives to the groups a person is in; one with KIND is
a database connection, and it has two sides — the person's (USER, PASSWORD) and the
assistant's (AI_USER, AI_PASSWORD…), each read on its own. A bundle with no assistant's side
is one the AI doesn't reach: the vault refuses it.

For the extensions (the Bancos plugin's connections): connected(), bundles(), read(name, role).
A bundle's values are never written anywhere: they are asked for when a connection opens, so
the vault's history says who took which credential, when — and whether for the assistant.

The vault also says what this editor obeys — its policy(), the person's own (the default one,
or their groups', the strictest of each rule):

    blocked_extensions      extensions the editor doesn't turn on (an assistant, say): blocked()
    assistant_connections   "vault": the assistants reach only the vault's connections
    assistant_reads_ask     an assistant's query on a database asks the person first
    assistant_max_rows      the most rows a query gives an assistant (0: the editor's own)
    terminal_blocked        no terminal, and no command run at the person's request: allows()
    install_blocked         the person installs no extension: allows()
    prompt_detectors        what a message to an assistant may not carry (cpf, cnpj, ssn, card,
    prompt_terms            email, secret) and the company's own phrases: check_prompt(), prompt_guard.py
    prompt_patterns         the company's own rules, each a name and a regular expression: held in
                            a message (check_prompt()) and withheld, piece by piece, from what an
                            assistant reads through the editor's tools (withhold(), routers/mcp.py)
    prompt_rules_on_reads   the detectors and the terms hold on what an assistant reads too, as
                            the company's own rules always do (withhold())

An editor says which of these it runs beyond the first ones when it asks for the policy
(RULES_HEADER: _later()), so that the vault can show its administrator an editor that doesn't
know a rule the company wrote — one from before it drops the rule without a word.

And the vault keeps the company's skills: how something is done there — a load shipped to a
customer, the month closed —, written for the assistants, each with a name and a line saying
what it is for. skills() is the person's (the ones given to everyone and to their groups), by
name and that line; skill_text(name) is one's text, asked for when an assistant reads it. They
reach every assistant as a tool of the editor itself (routers/mcp.py: empresa_skill), which
lists them where an assistant is told of it: nothing is installed for an assistant, and nothing
of its own has to be switched on for them. Only text — a skill runs nothing. The list is kept beside the
key, as the policy is: out of reach, the last one stands, and the texts already read (kept in
memory alone) are still read.

It is asked again every minute and its last answer is kept beside the key, so a vault out of
reach leaves the last policy standing — never none. And the editor tells the vault what the
assistants did: record() queues each tool an assistant called (which one, on what, how many
rows, whether the policy stopped it — never the SQL nor the rows) and they go in batches.

All of that is the company's to turn on, in its vault: not every company that keeps its
connections there wants rules over the editor. A vault says so with the key ("governance":
false) and with every policy ("enabled": false), and then this editor has its connections and
nothing else of it — no rule, nothing told of what the assistants did: policy()["governed"] is
False, as in an editor with no vault. A vault that says nothing of it is one from before the
switch: governed, as it always was.

A company may set the vault for every user of a machine, in a file only its administrator
writes (managed(): /etc/fluxa-code/managed.json, or %PROGRAMDATA%\\FluxaCode\\managed.json):
{"vault": "https://…", "required": true}. Then the editor connects only to that vault and,
with "required", is locked until someone connects: no extension answers, the window shows the
connection alone. This is the company's default made hard to miss — whoever owns the machine
can still run an editor without the file; what that editor never has is the vault's passwords.
The person who only uses it can't move it: the released exe reads the file from Windows' own
ProgramData, neither CE_MANAGED (the tests') nor %PROGRAMDATA% moves it (_managed_path()) — as long
as the editor itself is out of their reach (the installer is per user today: theirs to change).

The same file says what else this machine's editor is, whatever the vault's policy says (the
strictest of the two holds):

    "terminal": false            no terminal here
    "installExtensions": false   no extension installed here
    "workspace": "/work/app"     the one folder this editor opens: fixed_workspace()
    "server": {"url": "https://code.company.com", "owner": "ana@company.com", "sessionHours": 12}
                                 an editor served to browsers at that address, where each one signs
                                 in through the vault (access.py) — and only the owner's account,
                                 when the file names one. With a "serviceKey" (made at the vault), the
                                 owner's own editor gets in with a ticket, and no code: redeem_ticket()

That last one is the editor on a company's server instead of the person's machine: there the
person has no way around it — the code, the way to the databases, the assistants and this
editor's key exist only on the server — which is what makes the rules above more than a default.
"""

import json
import logging
import os
import socket
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote, urlsplit
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import config_store
import prompt_guard
import tls
from i18n import http_error, t
from routers.fs import open_url

router = APIRouter(prefix="/vault", tags=["vault"])
TIMEOUT = httpx.Timeout(10.0, connect=5.0)
HEADER = "X-Vault-Token"
RULES_HEADER = "X-Editor-Rules"  # the rules this editor runs beyond the first ones, to the vault (above)
LISTING_SECONDS = 20  # the bundles' list is asked again after this (a panel refreshes often)
POLICY_SECONDS = 60   # and the policy after this
SKILLS_SECONDS = 60   # and the company's skills
MAX_SKILLS = 50       # what a vault gives at most; more than that is not a vault's answer
SKILL_NAME, SKILL_LINE, SKILL_TEXT = 40, 200, 20_000  # and how long each part is, at most
EVENTS_KEPT = 500     # what the assistants did, waiting to go (the oldest give way)
EVENTS_BATCH = 100    # the most the vault takes at once
EVENTS_EVERY = 15     # seconds between sendings
# Windows refuses to replace a file someone is reading, and to open one being replaced: another
# window of the editor, another request, the antivirus. It is a matter of milliseconds.
BUSY_REFUSES = os.name == "nt"
BUSY_TRIES, BUSY_WAIT = 50, 0.02  # a second in all
log = logging.getLogger("vault")

# No rule at all: an editor with no vault, as the free editor is.
OPEN = {"blocked_extensions": [], "assistant_connections": "any", "assistant_reads_ask": False,
        "assistant_max_rows": 0, "terminal_blocked": False, "install_blocked": False,
        "prompt_detectors": [], "prompt_terms": [], "prompt_patterns": [], "prompt_rules_on_reads": False}
# Connected, and the vault never said what the policy is (it went out of reach right after the
# pairing): the careful rules, until it answers — for the databases, and every detector on the
# messages (the company's own phrases can't be guessed). Not on what an assistant reads: that is
# an option the company takes, and every e-mail address of the code would go with it.
UNKNOWN = {**OPEN, "assistant_connections": "vault", "assistant_reads_ask": True,
           "prompt_detectors": list(prompt_guard.DETECTORS)}

_lock = threading.Lock()
_pairing: dict[str, Any] | None = None  # the request under way: its device code never leaves here
# (when, whose key, the list — or why the vault didn't give it: a vault out of reach is not
# asked again at every refresh of a panel, each waiting for the timeout)
_listing: tuple[float, str, "list[dict[str, Any]] | VaultError"] | None = None
_policy_asked: tuple[float, str] | None = None  # (when, whose key) the policy was last asked for
_skills_asked: tuple[float, str] | None = None  # the same for the company's skills
_skill_texts: dict[str, tuple[str, str]] = {}   # a skill's text as last read: name → (version, text)
_events: deque[dict[str, Any]] = deque(maxlen=EVENTS_KEPT)
_managed_read: tuple[tuple[str, int, int], dict[str, Any] | None] | None = None  # (the file as read, what it said)
_sender: threading.Thread | None = None


class VaultError(Exception):
    """What went wrong with the vault, in the interface's language. status: the vault's own
    (401 the key no longer stands, 403 it refuses this, 404 no such bundle) or 502."""

    def __init__(self, message: str, status: int = 502) -> None:
        super().__init__(message)
        self.status = status


# --- the key, beside the config --------------------------------------------------------------

def _path() -> Path:
    return Path(config_store.CONFIG_PATH).with_name("vault.json")


def _when_free(act: Callable[[], Any]) -> Any:
    """act(), again while Windows says the file is busy; what it raises after that is for real."""
    for _ in range(BUSY_TRIES - 1 if BUSY_REFUSES else 0):
        try:
            return act()
        except PermissionError:
            time.sleep(BUSY_WAIT)
    return act()


def _load() -> dict[str, Any]:
    """What is kept. A busy file is waited for: taken for an empty one, the next _save() would
    write it without the key."""
    try:
        data = json.loads(_when_free(lambda: _path().read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save(data: dict[str, Any]) -> None:
    global _listing, _policy_asked, _skills_asked
    if data.get("token") != _load().get("token"):
        _policy_asked = None  # another key (or none): its policy is asked for at once
        _skills_asked = None  # and its skills: another person's are other ones
        _skill_texts.clear()
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}-{threading.get_ident()}.tmp")  # one per window's process, and request
    try:
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        if os.name != "nt":
            tmp.chmod(0o600)  # its key: only the user
        _when_free(lambda: tmp.replace(path))
    except OSError:
        tmp.unlink(missing_ok=True)  # it has the key
        raise
    _listing = None


def _forget_key() -> None:
    """The key no longer stands (expired, the account's password changed, an administrator
    disconnected this editor): the address stays, to connect again."""
    data = _load()
    if data.get("token"):
        _save({"url": data.get("url", "")})


def clean_url(text: str) -> str:
    """The vault's address as typed → scheme://host[/path], or a 400."""
    parts = urlsplit(text.strip())
    if parts.scheme not in ("http", "https") or not parts.netloc or "@" in parts.netloc:
        raise http_error(400, "vault.badUrl")
    return f"{parts.scheme}://{parts.netloc}{parts.path.rstrip('/')}"


def _everyday_exe() -> bool:
    """The released exe (desktop.py puts the build's name in CE_APP_NAME before this is imported),
    not a test build ("teste": FluxaCodeTeste) nor a run from the code."""
    return bool(getattr(sys, "frozen", False)) and os.environ.get("CE_APP_NAME", "FluxaCode") == "FluxaCode"


def _program_data() -> Path:
    """C:\\ProgramData as Windows has it: %PROGRAMDATA% is the person's to change, and with it the
    file their company put there would be another, of their own."""
    import ctypes  # Windows' alone

    folder = ctypes.c_wchar_p()
    program_data = ctypes.create_string_buffer(UUID("62AB5D82-FDC1-4DC3-A9DD-070D1D495D97").bytes_le, 16)
    if ctypes.windll.shell32.SHGetKnownFolderPath(program_data, 0, None, ctypes.byref(folder)) != 0:
        return Path(r"C:\ProgramData")
    try:
        return Path(folder.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(folder)


def _managed_path() -> Path:
    """The file whoever administers the machine writes. Read however the editor is started (the
    Explorer menu, `cfx`, a shortcut): nothing the person sets moves it. CE_MANAGED points elsewhere
    for the tests and the labs (the code, or a test build); the everyday exe never takes it — a
    `set CE_MANAGED=x` would open it outside the company's file. A test build reads its own,
    %PROGRAMDATA%\\FluxaCodeTeste\\managed.json, so it gets the file as a new machine would and
    leaves the everyday editor's alone."""
    if os.environ.get("CE_MANAGED") and not _everyday_exe():
        return Path(os.environ["CE_MANAGED"])
    if os.name == "nt":
        name = os.environ.get("CE_APP_NAME", "FluxaCode") if getattr(sys, "frozen", False) else "FluxaCode"
        return _program_data() / name / "managed.json"
    return Path("/etc/fluxa-code/managed.json")


def _served(raw: Any) -> dict[str, Any] | None:
    """The file's "server" → where this editor is served to browsers: {"url" (its origin),
    "host", "address" (the whole of it: with several people's servers under one name, the path
    says whose), "secure", "owner" (the one account that gets in, or None), "hours" (a session's),
    "key" (this server's at the vault, to trade a ticket: redeem_ticket() — or None),
    "password" (access.py's hash of the owner's password — a browser signs in with it instead of
    through a vault — or None)}."""
    if not isinstance(raw, dict):
        return None
    try:
        address = clean_url(str(raw["url"]))
        parts = urlsplit(address)
        hours = max(1, min(int(raw.get("sessionHours") or 12), 24 * 30))
    except (KeyError, TypeError, ValueError, HTTPException):
        return None
    owner, password, key = raw.get("owner"), raw.get("password"), raw.get("serviceKey")
    return {"url": f"{parts.scheme}://{parts.netloc}".lower(), "host": parts.netloc.lower(),
            "address": address, "key": key.strip() if isinstance(key, str) and key.strip() else None,
            "secure": parts.scheme == "https", "hours": hours,
            "owner": owner.strip().lower() if isinstance(owner, str) and owner.strip() else None,
            "password": password if isinstance(password, str) and password else None}


def managed() -> dict[str, Any] | None:
    """What the machine's administrator set for every user of it — or None: a file the users of
    the machine read and only its administrator writes. {"url", "required"}: the vault ("" with
    none: then "policy" is the machine's own); what this machine's editor is beyond the vault's
    policy — "terminal" and "install" (False: not here), "workspace" (the one folder it opens, or
    None) and "server" (_served(), or None); "assistants": the address of the company's server
    this machine's assistants run on ("" with none: they run here — remote.py); and "policy": the
    rules of an editor with no vault (_rules(): the messages' check, the extensions kept off…), or None."""
    global _managed_read
    path = _managed_path()
    try:
        stat = path.stat()
        stamp = (str(path), stat.st_mtime_ns, stat.st_size)
    except OSError:
        return None
    if _managed_read and _managed_read[0] == stamp:  # asked at every request: read once per change
        return _managed_read[1]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        # A file is a vault's, or — with no vault — a policy of its own, or a served editor's
        url = clean_url(str(data["vault"])) if data.get("vault") else ""
        assistants = clean_url(str(data["assistants"])) if data.get("assistants") else ""
        if not (url or assistants or "policy" in data or "server" in data):
            raise KeyError("vault")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, HTTPException):
        found = None
    else:
        folder = data.get("workspace")
        found = {"url": url, "required": bool(url and data.get("required")),
                 "terminal": data.get("terminal") is not False,
                 "install": data.get("installExtensions") is not False,
                 "workspace": folder.strip() if isinstance(folder, str) and folder.strip() else None,
                 "server": _served(data.get("server")),
                 "assistants": assistants,
                 "policy": _rules(data["policy"]) if not url and isinstance(data.get("policy"), dict) else None}
    _managed_read = (stamp, found)
    return found


def managed_says(key: str) -> bool:
    """Whether the machine's file has this entry at all — "" included: an administrator who wrote
    "assistants": "" chose that they run here, and one who left it out said nothing of it."""
    if managed() is None:
        return False
    try:
        return key in json.loads(_managed_path().read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return True  # it is there and can't be read now: nothing takes its place


def fixed_workspace() -> str | None:
    """The one folder this machine's editor opens, when its administrator fixed it."""
    company = managed()
    return company["workspace"] if company else None


config_store.fixed_workspace = fixed_workspace  # config_store knows nothing of the vault


def status() -> dict[str, Any]:
    """What the page may know: where, who, until when — never the key."""
    data = _load()
    company = managed()
    return {"url": (company or {}).get("url") or data.get("url", ""),
            "connected": bool(data.get("url") and data.get("token")),
            "user": data.get("user") or None, "editor": data.get("editor") or None}


def connected() -> bool:
    return status()["connected"]


# --- talking to it ---------------------------------------------------------------------------

def _client() -> httpx.Client:
    """Every call to the vault (the tests put a vault of their own here)."""
    return httpx.Client(verify=tls.context(), timeout=TIMEOUT, follow_redirects=False, headers={"User-Agent": "fluxa-code"})


def _detail(res: httpx.Response) -> str | None:
    try:
        detail = res.json().get("detail")
    except (ValueError, AttributeError):
        return None
    return detail if isinstance(detail, str) else None


def _call(method: str, url: str, path: str, token: str = "", **kwargs) -> httpx.Response:
    """One request; network trouble becomes a VaultError that names the address."""
    headers = {**(kwargs.pop("headers", None) or {}), **({HEADER: token} if token else {})}
    try:
        with _client() as client:
            return client.request(method, f"{url}{path}", headers=headers, **kwargs)
    except httpx.HTTPError as err:
        raise VaultError(t("vault.unreachable", url=url, error=type(err).__name__)) from None


def _json(res: httpx.Response) -> Any:
    try:
        return res.json()
    except ValueError:
        raise VaultError(t("vault.badAnswer")) from None


def _ask(path: str, **kwargs) -> Any:
    """A call with this editor's key; raises VaultError saying what the person can do."""
    data = _load()
    url, token = data.get("url"), data.get("token")
    if not (url and token):
        raise VaultError(t("vault.notConnected"), 401)
    res = _call("GET", url, path, token, **kwargs)
    if res.status_code == 401:
        _forget_key()
        raise VaultError(t("vault.connectAgain"), 401)
    if res.status_code >= 400:
        status_code = res.status_code if res.status_code < 500 else 502
        raise VaultError(_detail(res) or t("vault.refused", status=res.status_code), status_code)
    return _json(res)


def bundles(refresh: bool = False) -> list[dict[str, Any]]:
    """The bundles the person's groups give them — names, environment, the database's kind and
    whether the assistant has a side; no values. [] when the editor isn't connected to a vault.
    Kept for a few seconds: the panels ask often."""
    global _listing
    token = _load().get("token") or ""
    if not connected():
        return []
    now = time.monotonic()
    with _lock:
        kept = _listing
    if not refresh and kept and kept[1] == token and now - kept[0] < LISTING_SECONDS:
        if isinstance(kept[2], VaultError):
            raise kept[2]
        return kept[2]
    try:
        items = _ask("/api/editor/bundles")
        if not isinstance(items, list):
            raise VaultError(t("vault.badAnswer"))
    except VaultError as err:
        if err.status != 401:  # a key refused was forgotten already: nothing to keep
            with _lock:
                _listing = (now, token, err)
        raise
    found = [b for b in items if isinstance(b, dict) and isinstance(b.get("name"), str)]
    with _lock:
        _listing = (now, token, found)
    return found


def read(name: str, role: Literal["person", "assistant"] = "person") -> dict[str, str]:
    """One side of a bundle, with its values — the person's, or the assistant's. Asked for
    each time (nothing is kept): the vault's history records the reading. A value the vault
    couldn't decipher is a failure here: half a connection opens nothing."""
    data = _ask(f"/api/editor/bundles/{quote(name, safe='')}", params={"role": role})
    entries = data.get("entries") if isinstance(data, dict) else None
    if not isinstance(entries, dict):
        raise VaultError(t("vault.badAnswer"))
    if data.get("undecryptable"):
        raise VaultError(t("vault.undecryptable", name=name, keys=", ".join(map(str, data["undecryptable"]))))
    return {str(k): str(v) for k, v in entries.items()}


# --- the policy this editor obeys ---------------------------------------------------------------

def _rules(raw: Any) -> dict[str, Any]:
    """Rules as the vault gave them → the ones this editor knows, each of the right kind."""
    data = raw if isinstance(raw, dict) else {}
    try:
        rows = max(0, int(data.get("assistant_max_rows") or 0))
    except (TypeError, ValueError):
        rows = 0
    return {"blocked_extensions": sorted({str(x) for x in data.get("blocked_extensions") or [] if isinstance(x, str)}),
            "assistant_connections": "vault" if data.get("assistant_connections") == "vault" else "any",
            "assistant_reads_ask": bool(data.get("assistant_reads_ask")),
            "assistant_max_rows": rows,
            "terminal_blocked": bool(data.get("terminal_blocked")),
            "install_blocked": bool(data.get("install_blocked")),
            "prompt_detectors": sorted({str(x) for x in data.get("prompt_detectors") or []
                                        if x in prompt_guard.DETECTORS}),
            "prompt_terms": [str(x) for x in data.get("prompt_terms") or [] if isinstance(x, str) and x.strip()],
            "prompt_patterns": prompt_guard.rules(data.get("prompt_patterns")),
            "prompt_rules_on_reads": bool(data.get("prompt_rules_on_reads"))}


def _here(rules: dict[str, Any], company: dict[str, Any] | None) -> dict[str, Any]:
    """The vault's rules with what the machine's file closes: the strictest of the two."""
    if not company:
        return rules
    return {**rules, "terminal_blocked": rules["terminal_blocked"] or not company["terminal"],
            "install_blocked": rules["install_blocked"] or not company["install"]}


def _no_vaults(company: dict[str, Any] | None, locked: bool = False) -> dict[str, Any]:
    """The policy of an editor no vault governs: the machine's own, when its file has one
    ("sources": ["machine"]) — else no rule (the free editor)."""
    own = (company or {}).get("policy")
    return {**_here(own or OPEN, company), "locked": locked, "sources": ["machine"] if own else [],
            "known": True, "governed": bool(own)}


def _vault_governs(data: dict[str, Any]) -> bool:
    """Whether the vault this editor is connected to governs it — by what was kept of its last
    word, with no asking: only a vault that said its company left the governance off doesn't."""
    kept = data.get("policy")
    return not (isinstance(kept, dict) and kept.get("enabled") is False)


def policy(refresh: bool = False) -> dict[str, Any]:
    """What this editor obeys now: the rules, plus "locked" (the machine asks for a vault and
    nobody connected: nothing of the extensions works), "sources" (whose policy: the person's
    groups, or "default"), "known" (the vault said it) and "governed" (somebody's rules hold
    here and what the assistants do is told: the vault's, or the machine's own file's).

    Connected, the vault is asked every minute and its answer kept beside the key: out of
    reach, the last one stands. A vault whose company left the governance off gives no rule,
    whatever is written there. No vault's rules at all: the machine's own policy, when its
    file has one ("sources": ["machine"]) — else no rule (the free editor)."""
    global _policy_asked
    data = _load()
    company = managed()
    if not (data.get("url") and data.get("token")):
        return _no_vaults(company, locked=bool(company and company["required"]))
    now = time.monotonic()
    with _lock:
        asked = _policy_asked
    due = refresh or asked is None or asked[1] != data["token"] or now - asked[0] >= POLICY_SECONDS
    if due:
        with _lock:
            _policy_asked = (now, data["token"])  # whatever comes of it: not again for a minute
        try:
            answer = _ask("/api/editor/policy", headers={RULES_HEADER: _later()})
            if not isinstance(answer, dict) or not isinstance(answer.get("rules"), dict):
                raise VaultError(t("vault.badAnswer"))
            kept = {"rules": _rules(answer["rules"]), "sources": [str(s) for s in answer.get("sources") or []],
                    "version": str(answer.get("version") or ""),
                    "enabled": answer.get("enabled") is not False}  # a vault from before the switch: on
            if kept != data.get("policy"):
                _save({**_load(), "policy": kept})
            data = _load()
        except VaultError as err:
            if err.status == 401:  # the key was refused and forgotten: an editor with no vault
                return policy()
            log.warning("the vault's policy: %s", err)
    if not _vault_governs(data):
        _events.clear()  # nothing more to tell it
        return _no_vaults(company)
    kept = data.get("policy")
    if not isinstance(kept, dict):
        return {**_here(UNKNOWN, company), "locked": False, "sources": [], "known": False, "governed": True}
    return {**_here(_rules(kept.get("rules")), company), "locked": False, "sources": kept.get("sources") or [],
            "known": True, "governed": True}


def blocked(plugin_id: str) -> bool:
    """Whether the policy keeps an extension off — every one, while the editor is locked."""
    rules = policy()
    return rules["locked"] or plugin_id in rules["blocked_extensions"]


def allows(what: Literal["terminal", "install"]) -> bool:
    """Whether the person may open a terminal (or run a command), or install an extension —
    neither while the editor is locked."""
    rules = policy()
    return not (rules["locked"] or rules[f"{what}_blocked"])


def require(what: Literal["terminal", "install"]) -> None:
    """A route's guard: 403, saying it is the company's policy, when allows() says no."""
    if not allows(what):
        raise http_error(403, f"vault.{what}Blocked")


# --- the company's skills, for the assistants ---------------------------------------------------

def _skill_list(raw: Any) -> list[dict[str, str]]:
    """Skills as the vault gave them (or as they were kept) → the ones this editor takes: a name,
    a line, a version, each a text of a size a skill has."""
    found: list[dict[str, str]] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        name, line = item.get("name"), item.get("description")
        if not (isinstance(name, str) and isinstance(line, str) and name.strip() and line.strip()):
            continue
        if len(name) > SKILL_NAME or any(s["name"] == name for s in found):
            continue
        found.append({"name": name, "description": " ".join(line.split())[:SKILL_LINE],
                      "version": str(item.get("version") or "")[:64]})
    return found[:MAX_SKILLS]


def skills(refresh: bool = False) -> list[dict[str, str]]:
    """The company's skills this person has: [{"name", "description", "version"}] — none with no
    vault, with one whose company left the governance off, or with one from before the skills.

    Asked for every minute while somebody wants them and kept beside the key: a vault out of
    reach leaves the last list standing."""
    global _skills_asked
    data = _load()
    if not (data.get("url") and data.get("token")) or not _vault_governs(data):
        return []
    now = time.monotonic()
    with _lock:
        asked = _skills_asked
    if refresh or asked is None or asked[1] != data["token"] or now - asked[0] >= SKILLS_SECONDS:
        with _lock:
            _skills_asked = (now, data["token"])  # whatever comes of it: not again for a minute
        try:
            answer = _ask("/api/editor/skills")
            if not isinstance(answer, dict) or not isinstance(answer.get("skills"), list):
                raise VaultError(t("vault.badAnswer"))
            kept = [] if answer.get("enabled") is False else _skill_list(answer["skills"])
        except VaultError as err:
            if err.status == 401:  # the key was refused and forgotten: an editor with no vault
                return []
            # a vault from before the skills has none to give; any other trouble, the last list stands
            kept = [] if err.status == 404 else None
            if kept is None:
                log.warning("the vault's skills: %s", err)
        if kept is not None and kept != _load().get("skills", []):
            _save({**_load(), "skills": kept})
        data = _load()
    return _skill_list(data.get("skills"))


def skill_text(name: str) -> str:
    """The text of one of the person's skills, as the company wrote it. Asked of the vault when
    the skill changed since it was last read (its version) or was never read; a vault out of
    reach leaves the text last read standing. Raises VaultError (404: no such skill of theirs)."""
    global _skills_asked
    listed = next((s for s in skills() if s["name"] == name), None)
    if listed is None:
        raise VaultError(f"no skill named {name[:SKILL_NAME]}", 404)  # the assistant is told by routers/mcp.py
    with _lock:
        read = _skill_texts.get(name)
    if read and read[0] == listed["version"]:
        return read[1]
    try:
        answer = _ask(f"/api/editor/skills/{quote(name, safe='')}")
        body = answer.get("body") if isinstance(answer, dict) else None
        if not isinstance(body, str):
            raise VaultError(t("vault.badAnswer"))
    except VaultError as err:
        if err.status == 404:  # taken from the person since the list was asked for: the next list says so
            with _lock:
                _skills_asked = None
                _skill_texts.pop(name, None)
            raise
        if read and err.status not in (401, 403):
            return read[1]  # out of reach: as it was last read
        raise
    body = body[:SKILL_TEXT]
    with _lock:
        _skill_texts[name] = (str(answer.get("version") or listed["version"]), body)
    return body


# --- what the assistants did, told to the vault ----------------------------------------------

def record(tool: str, assistant: str = "", ok: bool = True, blocked: bool = False,
           facts: dict[str, Any] | None = None, kind: Literal["tool", "prompt"] = "tool") -> None:
    """Notes a tool an assistant called, to go to the vault's history with the next batch:
    which assistant, which tool, whether it worked or the policy stopped it, and a few plain
    facts (the connection, how many rows) — never what was asked nor what came back. With no
    vault — or one whose company left the governance off — what the policy stopped goes to the
    editor's log instead (the machine's own policy: its log is its history); nothing else is
    noted."""
    global _sender
    if not connected() or not _vault_governs(_load()):
        if blocked:
            log.warning("held by the policy: %s %s (%s) %s", kind, tool, assistant or "-",
                        ", ".join(f"{k}={v}" for k, v in sorted((facts or {}).items())))
        return
    plain = {str(k): v for k, v in (facts or {}).items() if isinstance(v, (str, int, bool)) or v is None}
    event = {"at": datetime.now(timezone.utc).isoformat(), "assistant": assistant[:40], "tool": tool[:80],
             "ok": bool(ok), "blocked": bool(blocked), "facts": plain}
    if kind != "tool":  # a vault from before messages were checked takes only tools: no key it doesn't know
        event["kind"] = kind
    _events.append(event)
    with _lock:
        if _sender is None or not _sender.is_alive():
            _sender = threading.Thread(target=_send_forever, name="vault-events", daemon=True)
            _sender.start()


def _later() -> str:
    """The kinds of rule this editor runs that an earlier one doesn't know, as it tells the vault:
    the company's own rules only with the engine that runs them (prompt_guard.knows_rules()). And
    that it knows the company's skills (skills()): a vault shows its administrator an editor
    whose person has one and that doesn't."""
    return ",".join(["prompt_rules_on_reads", *(["prompt_patterns"] if prompt_guard.knows_rules() else []), "skills"])


def check_prompt(text: str, assistant: str = "", source: str = "panel") -> list[str]:
    """Whether a message the person wrote may go to an assistant: the rules it breaks
    (prompt_guard's names: "cpf", "term"…) — none, it goes. A held message is noted for the
    vault's history with the rules it broke and where it was written (`source`: the panel, a
    hook), never its text. A locked editor holds every one ("locked")."""
    rules = policy()
    if rules["locked"]:
        return ["locked"]
    found = prompt_guard.findings(text, rules["prompt_detectors"], rules["prompt_terms"],
                                  rules.get("prompt_patterns") or [])
    if found:
        record(source, assistant, ok=False, blocked=True, facts={"reason": ",".join(found)}, kind="prompt")
    return found


def prompt_refusal(found: list[str]) -> str:
    """What the person reads when a message was held: which rules, in the interface's language —
    a rule of the company's own by the name the company gave it."""
    def said(name: str) -> str:
        if name.startswith(prompt_guard.RULE):
            return t("vault.promptRule.rule", name=name[len(prompt_guard.RULE):])
        return t(f"vault.promptRule.{name}")
    return t("vault.promptBlocked", rules=", ".join(said(name) for name in found))


def withhold(text: str, prefix: str | None = None) -> tuple[str, list[str]]:
    """What an assistant gets of a tool's answer, and the rules that found something in it
    (prompt_guard.withhold): each such piece gives way to a mark that says which. The company's
    own rules always; the detectors and the terms when the policy says so (prompt_rules_on_reads).
    `prefix`: what starts each line of that tool's answer and isn't content."""
    rules = policy()
    too = bool(rules.get("prompt_rules_on_reads"))
    return prompt_guard.withhold(text, rules.get("prompt_patterns") or [], prefix,
                                 rules.get("prompt_detectors") or [] if too else (),
                                 rules.get("prompt_terms") or [] if too else ())


def flush() -> int:
    """Sends what is waiting, in batches; what the vault didn't take stays for the next time.
    Returns how many went."""
    data = _load()
    url, token = data.get("url"), data.get("token")
    sent = 0
    if not _vault_governs(data):
        _events.clear()  # the governance went off while they waited: they are nobody's
    while _events and url and token:
        batch = [_events.popleft() for _ in range(min(len(_events), EVENTS_BATCH))]
        try:
            res = _call("POST", url, "/api/editor/events", token, json={"events": batch})
        except VaultError:
            _events.extendleft(reversed(batch))  # out of reach: they wait
            break
        if res.status_code == 401:
            _forget_key()
            _events.clear()  # no longer this vault's editor: nothing to tell it
            break
        if res.status_code >= 400:  # it refuses them as they are: asking again changes nothing
            log.warning("the vault refused %d events (%s)", len(batch), res.status_code)
            continue
        sent += len(batch)
    return sent


def _send_forever() -> None:
    while True:
        time.sleep(EVENTS_EVERY)
        try:
            flush()
        except Exception:  # noqa: BLE001 — the history's errand never takes the editor down
            log.exception("sending the assistants' events")


# --- the API: connect (pairing), who is connected, disconnect ---------------------------------

class PairBody(BaseModel):
    url: str


def _editor_name() -> str:
    return f"Fluxa Code — {socket.gethostname()}"


def _page(pending: dict[str, Any] | None = None) -> dict[str, Any]:
    """Everything the page shows: who is connected, the request under way, what the machine's
    administrator set and the policy in force."""
    rules = policy()
    return {**status(), "pairing": pending, "managed": managed(),
            "policy": {k: rules[k] for k in (*OPEN, "locked", "sources", "known", "governed")},
            # what the company wrote for the assistants, by name and what each is for — no text
            "skills": [{"name": s["name"], "description": s["description"]} for s in skills()]}


@router.get("")
def get_status():
    with _lock:
        pending = _pairing and {"userCode": _pairing["user_code"], "verificationUrl": _pairing["verification_url"],
                                "interval": _pairing["interval"]}
    return _page(pending)


def ask_pairing(url: str) -> dict[str, Any]:
    """Asks the vault at `url` to connect this editor. The request as this process keeps it:
    {"url", "device_code" (what turns into the key: it never leaves here), "user_code",
    "verification_url", "interval", "until"}. Raises HTTPException saying why not."""
    try:
        res = _call("POST", url, "/api/editor/pair", json={"name": _editor_name()})
    except VaultError as err:
        raise HTTPException(502, str(err)) from None
    if res.status_code >= 400:
        raise HTTPException(res.status_code if res.status_code < 500 else 502,
                            _detail(res) or t("vault.refused", status=res.status_code))
    try:
        data = _json(res)
        device, code, path = str(data["device_code"]), str(data["user_code"]), str(data["verification_path"])
    except (VaultError, KeyError, TypeError):
        raise http_error(502, "vault.badAnswer") from None
    if not path.startswith("/"):  # only ever a page of the vault itself
        raise http_error(502, "vault.badAnswer")
    interval = max(1, min(int(data.get("interval") or 3), 30))
    return {"url": url, "device_code": device, "user_code": code, "verification_url": f"{url}{path}",
            "interval": interval, "until": time.monotonic() + max(30, int(data.get("expires_in") or 600))}


def take_pairing(pairing: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Whether the person decided on a request of ask_pairing(): ("pending" | "denied" |
    "expired", {}) or ("approved", the vault's answer: token, user, editor). Raises
    HTTPException when the vault can't be asked."""
    if time.monotonic() > pairing["until"]:
        return "expired", {}
    try:
        res = _call("POST", pairing["url"], "/api/editor/token", json={"device_code": pairing["device_code"]})
    except VaultError as err:
        raise HTTPException(502, str(err)) from None
    if res.status_code in (403, 404):  # refused there — or the request is gone (expired)
        return ("denied" if res.status_code == 403 else "expired"), {}
    if res.status_code >= 400:
        raise HTTPException(502, _detail(res) or t("vault.refused", status=res.status_code))
    try:
        data = _json(res)
    except VaultError as err:
        raise HTTPException(502, str(err)) from None
    if not isinstance(data, dict) or data.get("status") != "approved" or not data.get("token"):
        return "pending", {}
    return "approved", data


def adopt(url: str, answer: dict[str, Any]) -> None:
    """The key the vault gave becomes this editor's; the one it had, if another, is signed out
    there, unless the vault says the new one already took its place. Its policy is asked for at
    once — and a vault that says, with the key, that its company left the governance off is taken
    at its word from this moment: with no policy yet, the careful rules (UNKNOWN) are for a vault
    that governs."""
    old = _load()
    gone = old.get("url") == url and (old.get("editor") or {}).get("id") in (answer.get("replaced") or [])
    if old.get("url") and old.get("token") and old["token"] != answer["token"] and not gone:
        sign_out(old["url"], old["token"])
    kept = {"url": url, "token": str(answer["token"]),
            "user": answer.get("user") or {}, "editor": answer.get("editor") or {}}
    if answer.get("governance") is False:
        kept["policy"] = {"rules": dict(OPEN), "sources": [], "version": "", "enabled": False}
    _save(kept)


def sign_out(url: str, token: str) -> None:
    """Tells the vault a key is no longer used (when it answers)."""
    try:
        _call("POST", url, "/api/editor/logout", token)
    except VaultError:
        pass  # out of reach: the key is forgotten here anyway


# --- the company's servers, with no other approval ------------------------------------------------

def ask_ticket(service: Literal["portal", "assistants"], address: str) -> str | None:
    """A ticket to enter one of the company's servers: one use, a minute, and only at the address the
    vault has for this person — which has to be this very one, where the caller is going to send it.
    None when there is none to have (a vault from before them, a company that wants the code each
    time, no key for that server…): the way in is then the one there always was."""
    data = _load()
    url, token = data.get("url"), data.get("token")
    if not (url and token):
        return None
    try:
        res = _call("POST", url, "/api/editor/ticket", token, json={"service": service})
        if res.status_code == 401:
            _forget_key()
        if res.status_code >= 400:
            log.info("no ticket for %s: %s", service, res.status_code)
            return None
        answer = _json(res)
    except VaultError as err:
        log.warning("a ticket for %s: %s", service, err)
        return None
    ticket = answer.get("ticket") if isinstance(answer, dict) else None
    if not isinstance(ticket, str) or not ticket or answer.get("audience") != address:
        log.warning("the vault's ticket for %s is for another address: not used", service)
        return None
    return ticket


def redeem_ticket(url: str, key: str, ticket: str, address: str) -> dict[str, Any] | None:
    """The other end, at an editor served from the company's server: the ticket a person's editor
    brought → what a pairing gives (take_pairing(): token, user, editor), for this server alone.
    None: the vault doesn't take it. Raises HTTPException when the vault can't be asked."""
    try:
        res = _call("POST", url, "/api/editor/ticket/redeem", key,
                    json={"ticket": ticket, "address": address, "name": _editor_name()})
        if res.status_code == 404:
            return None
        if res.status_code >= 400:  # this server's key above all: whoever runs it reads the log
            log.warning("the vault didn't take this server's key: %s", res.status_code)
            raise VaultError(_detail(res) or t("vault.refused", status=res.status_code))
        data = _json(res)
    except VaultError as err:
        raise HTTPException(502, str(err)) from None
    return data if isinstance(data, dict) and data.get("token") else None


def _not_served() -> None:
    """An editor served to browsers connects only by a browser's sign-in (access.py), where the
    owner's account is checked: the pairing of a person's own machine isn't for it."""
    if (managed() or {}).get("server"):
        raise http_error(409, "vault.served")


@router.post("/pair")
def pair(body: PairBody):
    """Asks the vault to connect this editor: a short code to show here, and its page in the
    system's browser, where the person signs in and approves. The code that turns into the key
    (device_code) stays in this process."""
    company = managed()
    return begin(company["url"] if company else clean_url(body.url))  # the machine's vault, when it has one


def begin(url: str) -> dict[str, Any]:
    """pair(), for an address already settled (a link's too: company.py)."""
    global _pairing
    _not_served()
    pairing = ask_pairing(url)
    with _lock:
        _pairing = pairing
    opened = True
    try:
        open_url(pairing["verification_url"])
    except (HTTPException, OSError):
        opened = False  # no browser to call here: the page shows the address to open by hand
    return {"userCode": pairing["user_code"], "verificationUrl": pairing["verification_url"],
            "interval": pairing["interval"], "opened": opened}


@router.post("/pair/poll")
def poll_pairing():
    """Whether the person decided: pending, approved (the key is kept, the answer says who
    connected), denied or expired. The page asks every `interval` seconds."""
    global _pairing
    _not_served()
    with _lock:
        pairing = _pairing
    if pairing is None:
        return {"status": "none", **_page()}
    state, answer = take_pairing(pairing)
    if state == "pending":
        return {"status": "pending"}
    with _lock:
        _pairing = None
    if state != "approved":
        return {"status": state}
    adopt(pairing["url"], answer)
    return {"status": "approved", **_page()}  # the policy is asked for at once: _page() → policy()


@router.delete("/pair")
def cancel_pairing():
    """The person gave up: the request is forgotten here (there, it expires by itself)."""
    global _pairing
    with _lock:
        _pairing = None
    return {"status": "none", **_page()}


@router.post("/open")
def open_pairing_page():
    """The vault's page of the request under way, in the browser again."""
    with _lock:
        pairing = _pairing
    if pairing is None:
        raise http_error(409, "vault.noPairing")
    open_url(pairing["verification_url"])
    return {"opened": True}


@router.delete("")
def disconnect():
    """Signs this editor out there (when the vault answers) and forgets the key; the address
    stays, to connect again."""
    data = _load()
    if data.get("url") and data.get("token"):
        sign_out(data["url"], data["token"])
    _events.clear()
    _save({"url": data.get("url", "")})
    return _page()


@router.get("/check")
def check():
    """Asks the vault whether this editor's key still stands (Settings shows it on opening):
    a key refused there is forgotten here."""
    if not connected():
        return _page()
    try:
        me = _ask("/api/editor/me")
    except VaultError as err:
        if err.status == 401:
            return _page()
        raise HTTPException(err.status, str(err)) from None
    data = _load()
    if isinstance(me, dict) and (me.get("user") != data.get("user") or me.get("editor") != data.get("editor")):
        _save({**data, "user": me.get("user") or data.get("user"), "editor": me.get("editor") or data.get("editor")})
    policy(refresh=True)  # Settings shows the rules as they are now
    skills(refresh=True)  # and the company's skills
    return _page()
