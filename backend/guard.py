"""Only the editor's own window talks to its server.

The server listens on 127.0.0.1 alone, but every page open in the person's browser runs on
this machine too: a site could look for the port and open a terminal (a WebSocket crosses
origins freely), or, renaming itself to 127.0.0.1 (DNS rebinding), read the files. So every
request and websocket must:

- be addressed to this machine (Host: 127.0.0.1, localhost or [::1]) — a renamed site still
  comes with its own name;
- come from the editor's own page, when the browser says where it comes from (Origin,
  Sec-Fetch-Site) — another site's, another port's and a sandboxed page's are refused;
- carry this run's secret (TOKEN), when there is one. desktop.py draws it at every start and
  opens the window at /?token=<ticket>: a ticket good once (signed()), as an address can be
  seen (a browser's command line, in Linux's process list). That answer keeps the secret in
  a cookie (HttpOnly, SameSite=Strict, named after the port: a window on another port keeps
  its own) and sends the window on without the ticket in the address. Every later request of
  the window carries it; a tool sends it as `Authorization: Bearer …`. Another program or user
  of this machine doesn't know it.

And nothing under /api is ever a page of the editor's: its answers are data, and among them the
project's own files as they are (GET /api/fs/raw, an extension's images). Opened as a page, one
is shown with no script and no origin (DATA_ONLY). The editor's own pages, and the extensions', run
only the scripts this server serves, and no other site shows them in a frame (PAGES). An answer with
one of these headers of its own keeps it.

The dev server (desktop.py --server-only) has a secret only when CE_TOKEN gives one; the
other two checks always hold. POST /api/mcp and /api/mcp/prompt check a token of their own (the
assistants' and their hooks', routers/mcp.py).

An editor served to browsers from a company's server (the machine's file names its address:
access.py) has no window of its own, so the rules turn the other way round: it answers at that
address too — and there the page comes from https://<address>, not http:// — and what gets in
is not a secret of the run but each browser's session, signed in through the vault. With no
session a browser gets the page itself and the sign-in, nothing else (401). A link to the editor
followed from another site opens its page; nothing of /api is ever answered to another site.
CE_TOKEN, when there is one, is then a service's key (Authorization: Bearer): the health check
of whoever runs the editors.
"""

import json
import os
import secrets

import access
from i18n import t

LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]"}
OWN_TOKEN = {"/api/mcp", "/api/mcp/prompt"}  # routes that check a token of their own
# Popped: the terminal, git and Claude Code are this process's children, and none needs it.
TOKEN: str | None = os.environ.pop("CE_TOKEN", None) or None
ALL = ((b"x-content-type-options", b"nosniff"), (b"referrer-policy", b"same-origin"), (b"x-frame-options", b"SAMEORIGIN"))
DATA_ONLY = ((b"content-security-policy", b"sandbox"), *ALL)
# no Cache-Control: no-store here: an answer with it that the page doesn't read to its end (a file that is
# gone, a setting saved) never counts as finished, so the page is never idle (what tests and tools wait for)
# a document's pictures may be anywhere on the web; styles are written by the components themselves;
# a printed page and a report's preview are frames of the editor's own (srcdoc), under these same rules
PAGES = ((b"content-security-policy",
          b"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
          b"img-src 'self' data: blob: https: http:; font-src 'self' data:; media-src 'self' data: blob:; "
          b"connect-src 'self'; frame-src 'self' data: blob:; worker-src 'self' blob:; object-src 'none'; "
          b"base-uri 'self'; form-action 'self'; frame-ancestors 'self'"), *ALL)
_tickets: set[str] = set()  # signed()'s, each good for one first page


def cookie_name(host: str) -> str:
    """The window's cookie, by the port of the address it opened ("127.0.0.1:8123" → fluxa-8123)."""
    after = host.rpartition("]")[2]  # past an IPv6 address: "[::1]:8123" → ":8123"
    return f"fluxa-{after.rpartition(':')[2] if ':' in after else ''}"


def signed(url: str) -> str:
    """The url with a ticket that gets in once: the window's first page, or a page the editor
    opens itself outside its window (the headless browser that prints a book's PDF)."""
    if not TOKEN:
        return url
    ticket = secrets.token_urlsafe(32)
    _tickets.add(ticket)
    return f"{url}{'&' if '?' in url else '?'}token={ticket}"


def _hostname(host: str) -> str:
    """The Host header without its port: "127.0.0.1:8123" → "127.0.0.1", "[::1]:80" → "[::1]"."""
    host = host.strip().lower()
    if host.startswith("["):
        return host[:host.find("]") + 1]
    return host.split(":", 1)[0]


def _cookie(header: str, name: str) -> str:
    for part in header.split(";"):
        key, _, value = part.strip().partition("=")
        if key == name:
            return value
    return ""


def _same(given: str, expected: str) -> bool:
    return secrets.compare_digest(given.encode(), expected.encode())


class Guard:
    """Plain ASGI, so websockets and streamed answers go through it as well."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        if scope["type"] == "http":
            send = _with(DATA_ONLY if scope["path"].startswith("/api/") else PAGES, send)
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers") or []}
        host = headers.get("host", "")
        origin = headers.get("origin")
        served = access.served()  # None on a person's own machine
        public = served is not None and host.lower() == served["host"]
        if (not (public or _hostname(host) in LOCAL_HOSTS)
                or (origin is not None and origin.lower() != (served["url"] if public else f"http://{host.lower()}"))
                or (headers.get("sec-fetch-site") in ("cross-site", "same-site")
                    and not (served and _a_link_followed(scope, headers)))):
            return await _deny(scope, receive, send)

        if served:  # each browser's session, not a secret of the run
            if not (scope["path"] in OWN_TOKEN or access.open_to_all(scope)
                    or (TOKEN and _same(headers.get("authorization", ""), f"Bearer {TOKEN}"))
                    or access.session(headers.get("cookie", "")) is not None):
                return await _deny(scope, receive, send, 401, "access.signIn")
            return await self.app(scope, receive, send)

        if TOKEN and scope["path"] not in OWN_TOKEN:
            name = cookie_name(host)
            query = scope.get("query_string", b"").decode("latin-1")
            given = next((p[6:] for p in query.split("&") if p.startswith("token=")), None)
            if given is not None:  # a first page: the secret goes to the cookie
                if scope["type"] != "http" or not (given in _tickets or _same(given, TOKEN)):
                    return await _deny(scope, receive, send)
                _tickets.discard(given)  # used: whoever reads the address later gets nothing
                return await _keep(scope, send, name, query)
            if not (_same(_cookie(headers.get("cookie", ""), name), TOKEN)
                    or _same(headers.get("authorization", ""), f"Bearer {TOKEN}")):
                return await _deny(scope, receive, send)

        return await self.app(scope, receive, send)


def _with(headers, send):
    """The answer with these headers, each where it has none of its own."""
    async def sending(message):
        if message["type"] == "http.response.start":
            given = list(message.get("headers") or [])
            names = {name.lower() for name, _ in given}
            message = {**message, "headers": given + [h for h in headers if h[0] not in names]}
        await send(message)
    return sending


def _a_link_followed(scope, headers: dict[str, str]) -> bool:
    """A page of the editor opened from another site's link (the vault's "back to the editor", a
    bookmark page): the page alone — never a call to /api, nor a plugin's page."""
    return (scope["type"] == "http" and scope.get("method") == "GET"
            and headers.get("sec-fetch-mode") == "navigate"
            and not scope["path"].startswith(("/api/", "/plugins/")))


async def _keep(scope, send, name: str, query: str) -> None:
    """303 to the same address without the secret, which stays in the cookie."""
    rest = "&".join(p for p in query.split("&") if p and not p.startswith("token="))
    path = scope.get("raw_path") or scope["path"].encode()
    location = path + (b"?" + rest.encode("latin-1") if rest else b"")
    await send({"type": "http.response.start", "status": 303, "headers": [
        (b"location", location),
        (b"set-cookie", f"{name}={TOKEN}; Path=/; HttpOnly; SameSite=Strict".encode()),
        (b"cache-control", b"no-store"),
        (b"content-length", b"0"),
    ]})
    await send({"type": "http.response.body", "body": b""})


async def _deny(scope, receive, send, status: int = 403, message: str = "guard.denied") -> None:
    if scope["type"] == "websocket":
        await receive()  # websocket.connect; closing before accepting answers the handshake 403
        await send({"type": "websocket.close", "code": 1008})
        return
    body = json.dumps({"detail": t(message)}).encode()
    await send({"type": "http.response.start", "status": status, "headers": [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(body)).encode()),
    ]})
    await send({"type": "http.response.body", "body": body})
