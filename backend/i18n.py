"""The backend's messages to the interface (errors, mostly) in the interface's language.

The language is the config's "language"; with "auto", the browser's (its Accept-Language,
the same list the interface matches): Portuguese for any pt, else English, as the
interface does. Portuguese is the source: a key missing in English says it in Portuguese.

Catalogs are Python files with MESSAGES = {"area.key": "text with {param}"}, one per
locale (pt_BR.py, en.py): the editor's in backend/locales (imported, so the exe carries
them), a plugin's in its own locales/ folder, beside its interface's .js catalogs (read
from disk with add_folder() — the exe carries plugins as files).

    raise http_error(404, "fs.notFound")
    raise http_error(400, "fs.badRegex", error=err)
"""

import contextvars
import runpy
from pathlib import Path

from fastapi import HTTPException

from config_store import load_config
from locales import en, pt_BR

LOCALES = ("pt-BR", "en")
SOURCE = "pt-BR"

_messages: dict[str, dict[str, str]] = {loc: {} for loc in LOCALES}
ACCEPT = contextvars.ContextVar("accept_language", default="")  # set per request (main.py)
_last_accept = ""  # the browser's, for messages made outside a request (Claude Code's reader)


def add_folder(folder: Path) -> None:
    for loc in LOCALES:
        path = folder / f"{loc.replace('-', '_')}.py"
        if path.is_file():
            _messages[loc].update(runpy.run_path(str(path)).get("MESSAGES", {}))


def match(header: str) -> str:
    """An Accept-Language header → one of LOCALES (English when none is ours)."""
    for part in header.split(","):
        tag = part.split(";")[0].strip().lower()
        if tag.startswith("pt"):
            return "pt-BR"
        if tag.startswith("en"):
            return "en"
    return "en" if header else SOURCE


def language() -> str:
    try:
        setting = load_config().get("language")
    except Exception:  # noqa: BLE001 — a broken config still gets a message
        setting = None
    return setting if setting in LOCALES else match(ACCEPT.get() or _last_accept)


def t(key: str, **params) -> str:
    text = _messages[language()].get(key) or _messages[SOURCE].get(key) or key
    return text.format(**params) if params else text


def http_error(status: int, key: str, **params) -> HTTPException:
    return HTTPException(status, t(key, **params))


class LanguageMiddleware:
    """Keeps the request's Accept-Language where t() finds it (plain ASGI: streaming
    answers and websockets go through untouched)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        global _last_accept
        header = dict(scope.get("headers") or []).get(b"accept-language", b"").decode("latin-1")
        if header:
            _last_accept = header
        token = ACCEPT.set(header)
        try:
            await self.app(scope, receive, send)
        finally:
            ACCEPT.reset(token)


def _add(loc: str, messages: dict[str, str]) -> None:
    _messages[loc].update(messages)


_add("pt-BR", pt_BR.MESSAGES)
_add("en", en.MESSAGES)
