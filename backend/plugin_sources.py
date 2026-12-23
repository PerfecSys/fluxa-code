"""Where extensions come from: the sources Settings → Extensions → Available lists them from.

A source is a server that speaks this — the company's Portal is one (Fluxa Enterprise's
/api/extensoes), each person signing in with their own login:

    POST {url}/login    {login, password, name} → {token, user: {login, name}, source}
    POST {url}/logout   (Authorization: Bearer <token>, as every call after the login)
    GET  {url}          → {source, user, extensions: [{id, name, description,
                           versions: [{version, fluxaCode, requires, sha256, size}]}]}
    GET  {url}/{id}/{version}.zip   that version's .zip

The company's Portal, once the person said yes to the address the vault gives (company.py), needs
no login: this editor is already the person's at the vault, and brings the Portal a ticket of its
(vault.ask_ticket()) —

    POST {url}/bilhete  {ticket, name} → {token, user, source, expiresIn}

That key is worth a day at most and is renewed the same way, by itself (_portal()). It goes with the
vault's: disconnected there, the Portal is no longer one of the sources. One signed in to with a
login stays as it is.

An editor just linked to the company shows what that Portal has for the person once, to check what
they want (choose(), prepare()); an extension that shows up there later is told of (news()) — and
nothing is ever installed by itself.

The sources and their keys live beside the config, in a file only the user reads
(extension-sources.json); the page gets them without the keys. Available: each source's
extensions with the newest version that fits this editor (its fluxaCode). Installing one brings
first what it requires from the same source — when it isn't installed, or is too old — checks
each .zip against its SHA-256 and puts it in the user's extensions (plugins.install_zip): the
editor loads them when it opens again.
"""

import hashlib
import json
import logging
import os
import socket
import threading
import time
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import company
import config_store
import plugins
import tls
import vault
import version
from i18n import http_error, t

router = APIRouter(prefix="/plugins", tags=["plugins"])
TIMEOUT = httpx.Timeout(15.0, read=120.0)  # a .zip may be big (the Bible's: ~50 MB)
PORTAL = "/api/extensoes"  # where the company's Portal keeps its source
RENEW = 300  # seconds before the end of a key by ticket: it is renewed from here on
log = logging.getLogger("sources")
_renewing = threading.Lock()  # the page asks for several things at once: one ticket is enough
AGAIN = 30  # seconds before another ticket is tried where the last one opened nothing
_kept_out: dict[str, Any] = {}  # that last one: {"where", "until", "note"}


def _path() -> Path:
    return Path(config_store.CONFIG_PATH).with_name("extension-sources.json")


def _file() -> dict[str, Any]:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _by() -> str:
    """The key of the vault a source by ticket came with, by its hash: with another key, or none,
    that source is nobody's."""
    token = vault._load().get("token")
    return hashlib.sha256(str(token).encode()).hexdigest()[:16] if token else ""


def _load() -> list[dict[str, Any]]:
    """The sources that stand: one by ticket goes with the vault's key, and with its yes."""
    kept = [s for s in _file().get("sources") or [] if isinstance(s, dict) and s.get("url")]
    if not any("by" in s for s in kept):
        return kept
    by, address = _by(), _portal_address()
    return [s for s in kept if "by" not in s or (s["by"] == by and s["url"] == address)]


def _save(sources: list[dict[str, Any]], **more: Any) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({**_file(), "sources": sources, **more}, indent=2, ensure_ascii=False), encoding="utf-8")
    if os.name != "nt":
        tmp.chmod(0o600)  # its keys: only the user
    tmp.replace(path)


def _public(source: dict[str, Any]) -> dict[str, Any]:
    return {"id": source["id"], "url": source["url"], "name": source.get("name") or source["url"],
            "user": source.get("user") or {}, "byVault": "by" in source}


def _source(sid: str) -> dict[str, Any]:
    found = next((s for s in _load() if s["id"] == sid), None)
    if not found:
        raise http_error(404, "plugins.sourceNotFound")
    return found


def _client() -> httpx.Client:
    """Every call to a source (the tests put a server of their own here)."""
    return httpx.Client(verify=tls.context(), timeout=TIMEOUT, follow_redirects=True, headers={"User-Agent": "fluxa-code"})


def _call(method: str, url: str, token: str = "", **kwargs) -> httpx.Response:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        with _client() as client:
            res = client.request(method, url, headers=headers, **kwargs)
    except httpx.HTTPError as err:
        raise http_error(502, "plugins.sourceUnreachable", url=url.split("?")[0], error=type(err).__name__) from None
    if res.status_code == 401 and token:
        raise http_error(401, "plugins.sourceSignIn")
    if res.status_code >= 400:
        try:
            detail = res.json().get("detail")
        except (ValueError, AttributeError):  # not JSON, or not an object
            detail = None
        if detail == res.reason_phrase:  # the server's own "Not Found": nothing the source said
            detail = None
        raise HTTPException(res.status_code if res.status_code < 500 else 502,
                            str(detail) if isinstance(detail, str) else t("plugins.sourceRefused", status=res.status_code))
    return res


def _json(res: httpx.Response) -> dict[str, Any]:
    try:
        data = res.json()
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise http_error(502, "plugins.sourceAnswer")
    return data


# --- the sources ---------------------------------------------------------------------------------

class SignIn(BaseModel):
    url: str
    login: str
    password: str


@router.get("/sources")
def list_sources():
    return {"sources": [_public(s) for s in _load()]}


def _sign_in(url: str, body: dict[str, str]) -> dict[str, Any] | None:
    """What the source at this address answers to a login; None: there is no source there
    (nothing at all, or some other page)."""
    try:
        data = _call("POST", f"{url}/login", json=body).json()
    except HTTPException as err:
        if err.status_code in (404, 405):
            return None
        raise
    except ValueError:
        return None
    return data if isinstance(data, dict) and data.get("token") else None


@router.post("/sources")
def add_source(body: SignIn):
    """Signs in to a source with the person's login; the key it gives stays here, the password not.
    The Portal's own address does too, as the browser shows it: its source is looked for there."""
    vault.require("install")  # a source is only good for installing
    typed = body.url.strip()
    if not typed.startswith(("https://", "http://")):
        raise http_error(400, "plugins.badSourceUrl")
    url = typed.split("#")[0].split("?")[0].rstrip("/")
    login = {"login": body.login, "password": body.password, "name": f"Fluxa Code — {socket.gethostname()}"}
    data = _sign_in(url, login)
    if data is None and not url.endswith(PORTAL):
        url = url.removesuffix("/api") + PORTAL
        data = _sign_in(url, login)
    if data is None:
        raise http_error(404, "plugins.noSourceThere", url=typed)
    sid = hashlib.sha256(url.encode("utf-8")).hexdigest()[:12]
    source = {"id": sid, "url": url, "name": str(data.get("source") or url), "user": data.get("user") or {},
              "token": str(data["token"])}
    _save([*(s for s in _load() if s["id"] != sid), source])  # signing in again replaces the key
    return _public(source)


@router.delete("/sources/{sid}")
def remove_source(sid: str):
    """Signs out there (when it answers) and forgets it."""
    source = _source(sid)
    try:
        _call("POST", f"{source['url']}/logout", source.get("token", ""))
    except HTTPException:
        pass  # gone already, or out of reach: it is forgotten here anyway
    _save([s for s in _load() if s["id"] != sid])
    return list_sources()


# --- the company's Portal, by the vault's word -------------------------------------------------

def _portal_address() -> str:
    """Where the source of the Portal the vault names is, once the person said yes to it."""
    portal = company.portal()
    return portal and portal.removesuffix(PORTAL) + PORTAL


def _portal(refused: str = "") -> str | None:
    """The company's Portal among the sources, its key good for a while yet. Nothing happens where the
    vault names none, the person signed in to it with a login, or there is no ticket to have: the
    sign-in there always was is what's left. Answers what the Portal said when it refused the person
    ("an administrator has to confirm"…). `refused`: a key the Portal just didn't take — by the
    time it is this one's turn, another question of the page may have renewed it."""
    address = _portal_address()
    if not address or not vault.allows("install"):
        return None
    with _renewing:
        have = next((s for s in _load() if s["url"] == address), None)
        if have and ("by" not in have or (have["token"] != refused and time.time() < have.get("until", 0) - RENEW)):
            return None
        where = f"{_by()} {address}"
        if _kept_out.get("where") == where and time.monotonic() < _kept_out["until"]:
            return _kept_out["note"]
        _kept_out.update(where=where, until=time.monotonic() + AGAIN, note=None)
        ticket = vault.ask_ticket("portal", company.portal())
        if ticket is None:
            return None
        try:
            # a ticket is for this address alone: wherever it would send us, it doesn't follow
            res = _call("POST", f"{address}/bilhete", json={"ticket": ticket, "name": f"Fluxa Code — {socket.gethostname()}"},
                        follow_redirects=False)
            data = _json(res)
        except HTTPException as err:
            if err.status_code in (404, 405):  # a Portal from before the tickets
                return None
            _kept_out["note"] = str(err.detail)
            return _kept_out["note"]
        if not data.get("token"):
            return None
        _kept_out.clear()
        source = {"id": hashlib.sha256(address.encode("utf-8")).hexdigest()[:12], "url": address,
                  "name": str(data.get("source") or address), "user": data.get("user") or {}, "token": str(data["token"]),
                  "by": _by(), "until": time.time() + min(float(data.get("expiresIn") or 0), 24 * 3600)}
        _save([*(s for s in _load() if s["id"] != source["id"]), source])
    return None


def _get(source: dict[str, Any], path: str = "") -> httpx.Response:
    """Something of a source, with its key — one by ticket that was refused (the Portal started again
    with another database, say) is renewed once."""
    try:
        return _call("GET", f"{source['url']}{path}", source.get("token", ""))
    except HTTPException as err:
        if err.status_code != 401 or "by" not in source:
            raise
    _portal(refused=source.get("token", ""))
    return _call("GET", f"{source['url']}{path}", _source(source["id"]).get("token", ""))


# --- what each source has -------------------------------------------------------------------

def _fits(installed: str, versions: str) -> bool:
    try:
        return plugins.fits(installed, versions)
    except ValueError:
        return False  # versions it can't read: not for this editor


def _requirement(text: str) -> tuple[str, str]:
    match = plugins.REQUIREMENT.match(str(text).strip())
    return (match[1], match[2].strip()) if match else (str(text).strip(), "")


def _best(entry: dict[str, Any], also: str = "") -> dict[str, Any] | None:
    """The newest version of a catalog's extension that fits this editor (and `also`, a
    requirement's versions)."""
    editor = version.current()
    fitting = [v for v in entry.get("versions") or [] if isinstance(v, dict) and v.get("version")
               and _fits(editor, str(v.get("fluxaCode") or "")) and _fits(str(v["version"]), also)]
    return max(fitting, key=lambda v: version.parse(str(v["version"])), default=None)


def _catalog(source: dict[str, Any]) -> dict[str, dict[str, Any]]:
    data = _json(_get(source))
    return {str(e["id"]): e for e in data.get("extensions") or [] if isinstance(e, dict) and e.get("id")}


def _describe(entry: dict[str, Any], installed: dict[str, plugins.Plugin]) -> dict[str, Any]:
    best = _best(entry)
    newest = max((v for v in entry.get("versions") or [] if isinstance(v, dict) and v.get("version")),
                 key=lambda v: version.parse(str(v["version"])), default={})
    have = installed.get(entry["id"])
    have_version = str(have.manifest.get("version") or "") if have else ""
    if best is None:
        state = "incompatible"
    elif not have:
        state = "install"
    elif version.parse(have_version) < version.parse(str(best["version"])):
        state = "update"
    else:
        state = "installed"
    return {"id": entry["id"], "name": entry.get("name") or entry["id"], "description": entry.get("description") or "",
            "version": str((best or newest).get("version") or ""), "installed": have_version,
            "requires": (best or newest).get("requires") or [], "fluxaCode": str((best or newest).get("fluxaCode") or ""),
            "size": (best or {}).get("size"), "state": state}


@router.get("/available")
def available():
    """Each source's extensions, as they stand for this editor; a source that fails says why and
    the others still list."""
    installed = plugins.discover()
    note = _portal()
    out = []
    for source in _load():
        item = {**_public(source), "extensions": [], "error": None}
        try:
            item["extensions"] = [_describe(e, installed) for e in _catalog(source).values()]
        except HTTPException as err:
            item["error"] = note if note and "by" in source else err.detail
        out.append(item)
    portal = company.portal()  # the vault's, once the person said yes to it: its sign-in comes filled in
    known = _portal_address() in {s["url"] for s in out}
    return {"sources": out, "editor": version.current(), "portal": "" if known else portal,
            "portalNote": None if known else note}


# --- an editor just linked to the company: what the person wants of its Portal --------------------

def _whose() -> str:
    """Whose list it is: this person's, of this vault, at this Portal — by none of their keys, since
    connecting again a month later is no reason to ask everything again."""
    data = vault._load()
    return " ".join((data.get("url", ""), str((data.get("user") or {}).get("email") or ""), _portal_address()))


def choose() -> dict[str, Any] | None:
    """Whether the person hasn't gone through the Portal's list yet: {"portal", "blocked"} — blocked:
    their company lets nobody install an extension, which the page says instead of the list."""
    portal = company.portal()
    if not portal or _file().get("prepared") == _whose():
        return None
    return {"portal": portal, "blocked": not vault.allows("install")}


@router.get("/prepare")
def prepare():
    """What that Portal has for the person and this editor doesn't, ready to install: {"source" (None
    when it wasn't entered), "extensions", "note" (why not)}. The ones the administrator recommends
    come with "recommended": the page checks those, and the person has the last word."""
    note = _portal()
    source = next((s for s in _load() if s["url"] == _portal_address()), None)
    if source is None:
        return {"source": None, "extensions": [], "note": note}
    installed = plugins.discover()
    found = [{**_describe(entry, installed), "recommended": entry.get("recommended") is True}
             for entry in _catalog(source).values() if not vault.blocked(str(entry["id"]))]
    return {"source": _public(source), "extensions": [e for e in found if e["state"] in ("install", "update")], "note": None}


@router.post("/prepare")
def prepared():
    """The person went through the list, whatever they took of it: it isn't shown again."""
    _save(_load(), prepared=_whose())
    return {"choose": choose()}


@router.get("/news")
def news():
    """The extensions that showed up in the company's Portal since the last time this was asked — by
    name, to tell the person. The first time says nothing: everything would be new."""
    _portal()
    source = next((s for s in _load() if s["url"] == _portal_address() and "by" in s), None)
    if source is None:
        return {"extensions": []}
    catalog, installed = _catalog(source), plugins.discover()
    kept = _file().get("seen") or {}
    before = kept.get("ids") if kept.get("whose") == _whose() else None
    now = sorted(catalog)
    if before != now:
        _save(_load(), seen={"whose": _whose(), "ids": now})
    fresh = [] if before is None else [i for i in now if i not in before and i not in installed and not vault.blocked(i)
                                       and _best(catalog[i])]
    return {"extensions": [{"id": i, "name": catalog[i].get("name") or i} for i in fresh]}


def _plan(catalog: dict[str, dict[str, Any]], plugin_id: str, installed: dict[str, plugins.Plugin]) -> list[dict[str, Any]]:
    """What to install, in order (what it requires first): [{id, version, sha256}]."""
    plan: list[dict[str, Any]] = []

    def need(pid: str, versions: str, chain: tuple[str, ...]) -> None:
        if pid in chain or any(p["id"] == pid for p in plan):
            return
        have = installed.get(pid)
        if chain and have and not have.error and _fits(str(have.manifest.get("version") or "0"), versions):
            return  # a requirement already there, recent enough
        entry = catalog.get(pid)
        best = _best(entry, versions) if entry else None
        if best is None:
            if not chain:
                raise http_error(404, "plugins.notAvailable", id=pid)
            raise http_error(409, "plugins.requirementNotAvailable", id=pid, versions=versions, plugin=chain[-1])
        for req in best.get("requires") or []:
            need(*_requirement(req), (*chain, pid))
        plan.append({"id": pid, "version": str(best["version"]), "sha256": str(best.get("sha256") or "")})

    need(plugin_id, "", ())
    return plan


@router.post("/available/{sid}/{plugin_id}")
def install(sid: str, plugin_id: str):
    """The extension's newest version that fits, from that source — with what it requires first."""
    vault.require("install")
    source = _source(sid)
    plan = _plan(_catalog(source), plugin_id, plugins.discover())
    done = []
    for step in plan:
        res = _get(source, f"/{step['id']}/{step['version']}.zip")
        if step["sha256"] and hashlib.sha256(res.content).hexdigest() != step["sha256"].lower():
            raise http_error(502, "plugins.badChecksum", id=step["id"], version=step["version"])
        out = plugins.install_zip(res.content)
        if out["id"] != step["id"]:
            raise http_error(502, "plugins.sourceAnswer")
        done.append({"id": out["id"], "version": out["version"]})
    return {"installed": done, "restart": True}
