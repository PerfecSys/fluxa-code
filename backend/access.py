"""Who gets in when the editor is served to browsers (the machine's file: "server", vault.py).

On a person's own machine the editor's window is the only thing that talks to its server, by a
secret drawn at every start (guard.py). Served from a company's server there is no such window:
a browser arrives from anywhere. So each browser signs in — through the vault, the same way the
editor itself is connected to it: the page shows a short code, the person approves it at the
vault with their own account (its password, its second factor), and that browser gets a
session. The vault's password is never typed here, and the editor needs no accounts of its own.

    GET  /api/access          {"served", "signedIn", "user", "vault", "pending", "language"}
    POST /api/access/start    asks the vault; the code and its page to show
    POST /api/access/poll     pending | approved | denied | expired | refused
    POST /api/access/cancel   the browser gave up
    POST /api/access/ticket   a person's own editor, with the vault's ticket: in, and no code
    POST /api/access/logout   this browser's session ends

A sign-in is a pairing (vault.ask_pairing): the key the vault gives becomes the editor's own —
the one it had is signed out there — so the vault's list of connected editors has this one
once, under the person, and its history says when someone got in.

One editor is one person's: their folder, their databases, their assistants. The machine's file
names the owner ("owner": the account's e-mail) and only that account's approval gets a
session; with no owner named, the first account to sign in is it, until the editor is
disconnected. Another account's approval is refused, and its key signed out at once.

The person whose own editor is already connected to the vault needs no second approval: that
editor asks the vault for a ticket and brings it here (remote.py), and this server trades it at the
vault with a key of its own (the machine's file: "serviceKey") for the same thing an approved code
gives. GET /api/access says "ticket": true where there is such a key.

A session stands while the editor is connected to the vault as that same person — and no
longer than "sessionHours". So what ends the editor's key ends every session with it: the
vault's administrator disconnecting this editor, the account disabled, its password changed.
While someone is signed in the vault is asked every minute (the policy's own asking), which is
how the editor finds out.

Sessions live in this process: an editor that restarts asks everyone to sign in again.

With no vault, the machine's file may give the owner a password of its own ("server":
{"owner": <a name>, "password": <hash()'s>}): the browser shows a user and password instead of
a code, and signs in with them — the one account there is.

    POST /api/access/login    {"user", "password"} → approved | refused

Guessing is bounded by where it comes from: past ten wrong passwords (or tickets) in a minute, or
twenty sign-ins under way, that address waits — and nobody else does, the owner least of all. Behind
a reverse proxy the address is the visitor's only when the server is told which proxy to believe:
FORWARDED_ALLOW_IPS, uvicorn's own (the proxy's address, or its network). Without it everyone comes
from the proxy's, and waits together.

The same page signs a person's own editor in to the server its assistants run on, when the
machine's file names one ("assistants", remote.py): GET /api/access then says {"served": false,
"remote": <the server>, "method", "vault", "signedIn", "pending", "language"}, and the sign-in is that
server's — through its vault (start, poll, cancel: the server asks, for this editor) or by its
password (login), as it says. "method" is null when the server didn't say: the page says it
wasn't reached, and asks again.

"language" is the one chosen in the editor's settings ("auto": the system's): the sign-in page
comes before the page reads the settings, and showed the system's language — English on a
Windows in English, beside the server's messages in the language chosen.
"""

import base64
import hashlib
import hmac
import ipaddress
import secrets
import threading
import time
from typing import Any

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

import config_store
import remote
import vault
from i18n import http_error

router = APIRouter(prefix="/access", tags=["access"])
SESSION, SIGNIN = "fluxa-session", "fluxa-signin"
PENDING_EACH = 20   # sign-ins under way at once from one address: anyone can start one
PENDING_MOST = 200  # and from everywhere
FAILS_EACH = 10     # wrong passwords (or tickets) a minute from one address
WATCH_SECONDS = 60

_lock = threading.Lock()
_sessions: dict[str, dict[str, Any]] = {}  # the cookie's value → {"email", "name", "until"}
_signins: dict[str, dict[str, Any]] = {}   # the cookie's value → the request (vault.ask_pairing)
_watcher: threading.Thread | None = None


def served() -> dict[str, Any] | None:
    """Where this editor is served to browsers (vault._served()) — None on a person's machine."""
    return (vault.managed() or {}).get("server")


def _cookie(header: str, name: str) -> str:
    for part in header.split(";"):
        key, _, value = part.strip().partition("=")
        if key == name:
            return value
    return ""


def hash_password(password: str, iterations: int = 600_000) -> str:
    """What the machine's file keeps of a password: pbkdf2_sha256$<iterations>$<salt>$<hash>."""
    salt = secrets.token_bytes(16)
    done = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    b64 = lambda raw: base64.b64encode(raw).decode("ascii")  # noqa: E731
    return f"pbkdf2_sha256${iterations}${b64(salt)}${b64(done)}"


def password_matches(password: str, kept: str) -> bool:
    try:
        name, iterations, salt, done = kept.split("$")
        if name != "pbkdf2_sha256":
            return False
        again = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), base64.b64decode(salt), int(iterations))
        return hmac.compare_digest(again, base64.b64decode(done))
    except (ValueError, TypeError):
        return False


def _person() -> str | None:
    """The account this editor is connected to the vault as, by its e-mail — or, signed in by a
    password of the machine's, its owner."""
    company = served()
    if company and company.get("password"):
        return company["owner"]
    state = vault.status()
    email = (state["user"] or {}).get("email") if state["connected"] else None
    return email.lower() if isinstance(email, str) and email else None


def session(cookies: str) -> dict[str, Any] | None:
    """The session of a request's cookies — None when it has none, it ran out, or the editor is
    no longer connected to the vault as that person."""
    sid = _cookie(cookies, SESSION)
    if not sid:
        return None
    now = time.time()
    with _lock:
        for old in [k for k, s in _sessions.items() if s["until"] < now]:
            del _sessions[old]
        found = _sessions.get(sid)
    if found is None or found["email"] != _person():
        return None
    return found


def open_to_all(scope: dict[str, Any]) -> bool:
    """What a browser gets with no session: signing in, and the editor's own page — its code is
    open, and it holds no data. The plugins' pages are not: some are a company's own."""
    path = scope["path"]
    if scope["type"] != "http":
        return False
    if path == "/api/access" or path.startswith("/api/access/"):
        return True
    return scope.get("method") in ("GET", "HEAD") and not path.startswith(("/api/", "/plugins/"))


def _check() -> None:
    """While someone is signed in, the vault is asked what it still says of this editor — now,
    whenever it was last asked: a key it refuses is forgotten (vault.py), and with it every
    session. So the vault's administrator disconnecting this editor puts out whoever is in
    within a minute."""
    with _lock:
        anyone = bool(_sessions)
    if anyone:
        vault.policy(refresh=True)


def _watch() -> None:
    while True:
        time.sleep(WATCH_SECONDS)
        try:
            _check()
        except Exception:  # noqa: BLE001 — an errand: it never takes the editor down
            pass


def _set(response: Response, name: str, value: str, seconds: int) -> None:
    response.set_cookie(name, value, max_age=seconds, path="/", httponly=True, samesite="lax",
                        secure=bool((served() or {}).get("secure")))


def _served_or_404() -> dict[str, Any]:
    company = served()
    if company is None:
        raise http_error(404, "access.notServed")
    return company


def _pending(request: Request) -> dict[str, Any] | None:
    sid = request.cookies.get(SIGNIN) or ""
    with _lock:
        return _signins.get(sid)


def _shown(signin: dict[str, Any] | None) -> dict[str, Any] | None:
    return signin and {"userCode": signin["user_code"], "verificationUrl": signin["verification_url"],
                       "interval": signin["interval"]}


@router.get("")
def state(request: Request):
    """What the page needs before anything else: is this an editor to sign in to, and is this
    browser in. On a person's own machine: {"served": false}."""
    company = served()
    if company is None:
        now = remote.state()  # {"served": False} — or the server its assistants run on, and whether it's in
        if not {"remote", "link", "offer", "choose"} & now.keys():
            return now  # no screen before the editor's own
    else:
        mine = session(request.headers.get("cookie", ""))
        now = {"served": True, "signedIn": mine is not None, "vault": (vault.managed() or {}).get("url", ""),
               "method": "password" if company.get("password") else "vault",
               **({"ticket": True} if _takes_tickets(company) else {}),
               "user": mine and {"name": mine["name"], "email": mine["email"]},
               "pending": None if mine else _shown(_pending(request))}
    return {**now, "language": config_store.load_config()["language"]}


class LoginBody(BaseModel):
    user: str
    password: str


_fails: list[tuple[float, str]] = []  # the last minute's wrong passwords (or tickets): (when, from where)


def _from(request: Request) -> str:
    """Where a request comes from — an IPv6 address by its network (/64): a single machine has all of
    it to choose from."""
    host = request.client.host if request.client else ""
    try:
        address = ipaddress.ip_address(host.partition("%")[0])
    except ValueError:
        return host
    if address.version == 4:
        return str(address)
    return str(address.ipv4_mapped or ipaddress.ip_network((address, 64), strict=False))


def _guessing(where: str) -> None:
    now = time.monotonic()
    with _lock:
        _fails[:] = [(at, who) for at, who in _fails if now - at < 60]
        if sum(who == where for _, who in _fails) >= FAILS_EACH:
            raise http_error(429, "access.tooMany")


def _failed(where: str) -> None:
    with _lock:
        _fails.append((time.monotonic(), where))


def _open_session(response: Response, company: dict[str, Any], email: str, name: str) -> None:
    global _watcher
    new = secrets.token_urlsafe(32)
    with _lock:
        _sessions[new] = {"email": email, "name": name, "until": time.time() + company["hours"] * 3600}
        if _watcher is None or not _watcher.is_alive():
            _watcher = threading.Thread(target=_watch, name="access-watch", daemon=True)
            _watcher.start()
    _set(response, SESSION, new, company["hours"] * 3600)


@router.post("/login")
def login(body: LoginBody, request: Request, response: Response):
    """A sign-in by the owner's password of the machine's file — an editor with no vault. On a
    person's own machine whose assistants run on the company's server (remote.py), the sign-in is
    that server's: what was typed goes there, and its session stays with this editor."""
    if served() is None and remote.server():
        return {"status": "approved" if remote.sign_in(body.user, body.password) else "refused"}
    company = _served_or_404()
    if not company.get("password") or not company["owner"]:
        raise http_error(404, "access.notServed")
    where = _from(request)
    _guessing(where)
    right = password_matches(body.password, company["password"])  # whatever the name: a refusal takes the same time
    if body.user.strip().lower() != company["owner"] or not right:
        _failed(where)
        time.sleep(1)  # each guess costs a second as well
        return {"status": "refused"}
    _open_session(response, company, company["owner"], company["owner"])
    return {"status": "approved"}


@router.post("/start")
def start(request: Request, response: Response):
    """A sign-in begins: the vault is asked, and this browser keeps the request by a cookie —
    only it can finish it. On a person's own machine whose assistants run on the company's
    server, that server is the one that asks its vault, for this editor (remote.py)."""
    if served() is None and remote.server():
        return remote.start()
    if _served_or_404().get("password"):
        raise http_error(404, "access.notServed")  # signed in by the password: no vault to ask
    company = vault.managed()
    where = _from(request)
    now = time.monotonic()
    with _lock:
        for old in [k for k, s in _signins.items() if s["until"] < now]:
            del _signins[old]
        _signins.pop(request.cookies.get(SIGNIN) or "", None)  # starting again: the old one goes
        if len(_signins) >= PENDING_MOST or sum(s["from"] == where for s in _signins.values()) >= PENDING_EACH:
            raise http_error(429, "access.tooMany")
    signin = vault.ask_pairing(company["url"])
    sid = secrets.token_urlsafe(32)
    with _lock:
        _signins[sid] = {**signin, "from": where}
    _set(response, SIGNIN, sid, max(30, int(signin["until"] - now)))
    return _shown(signin)


@router.post("/poll")
def poll(request: Request, response: Response):
    """Whether the person decided at the vault. Approved by the editor's owner: this browser is
    in. By someone else: refused, and the key the vault gave is signed out."""
    if served() is None and remote.server():
        return remote.poll()
    company = _served_or_404()
    sid = request.cookies.get(SIGNIN) or ""
    with _lock:
        signin = _signins.get(sid)
    if signin is None:
        return {"status": "none"}
    status, answer = vault.take_pairing(signin)
    if status == "pending":
        return {"status": "pending"}
    with _lock:
        _signins.pop(sid, None)
    response.delete_cookie(SIGNIN, path="/")
    if status != "approved":
        return {"status": status}
    return {"status": "approved" if _let_in(response, company, signin["url"], answer) else "refused"}


def _let_in(response: Response, company: dict[str, Any], url: str, answer: dict[str, Any]) -> bool:
    """The vault said who it is and gave a key: this editor's owner is in; anyone else's key is
    signed out there and nothing is kept."""
    user = answer.get("user") if isinstance(answer.get("user"), dict) else {}
    email = str(user.get("email") or "").strip().lower()
    owner = company["owner"] or _person()
    if not email or (owner and email != owner):
        vault.sign_out(url, str(answer["token"]))
        return False
    vault.adopt(url, answer)
    _open_session(response, company, email, str(user.get("name") or email))
    return True


def _takes_tickets(company: dict[str, Any]) -> bool:
    return bool(company.get("key") and not company.get("password") and (vault.managed() or {}).get("url"))


class TicketBody(BaseModel):
    ticket: str


@router.post("/ticket")
def ticket(body: TicketBody, request: Request, response: Response):
    """The owner's own editor, with a ticket the vault gave it for this server (remote.py)."""
    company = _served_or_404()
    if not _takes_tickets(company):
        raise http_error(404, "access.notServed")
    where = _from(request)
    _guessing(where)
    url = vault.managed()["url"]
    answer = vault.redeem_ticket(url, company["key"], body.ticket, company["address"])
    if answer is None or not _let_in(response, company, url, answer):
        _failed(where)
        return {"status": "refused"}
    return {"status": "approved"}


@router.post("/cancel")
def cancel(request: Request, response: Response):
    if served() is None:
        remote.cancel()
    with _lock:
        _signins.pop(request.cookies.get(SIGNIN) or "", None)
    response.delete_cookie(SIGNIN, path="/")
    return {"status": "none"}


@router.post("/logout")
def logout(request: Request, response: Response):
    """This browser's session ends. The editor stays connected to the vault: it is still the
    person's, and they may be in from another browser."""
    if served() is None:
        remote.sign_out()  # a person's own editor: out of the server its assistants run on
    with _lock:
        _sessions.pop(request.cookies.get(SESSION) or "", None)
    response.delete_cookie(SESSION, path="/")
    return {"signedIn": False}
