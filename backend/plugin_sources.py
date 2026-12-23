"""Where extensions come from: the sources Settings → Extensions → Available lists them from.

A source is a server that speaks this — the company's Portal is one (Fluxa Enterprise's
/api/extensoes), each person signing in with their own login:

    POST {url}/login    {login, password, name} → {token, user: {login, name}, source}
    POST {url}/logout   (Authorization: Bearer <token>, as every call after the login)
    GET  {url}          → {source, user, extensions: [{id, name, description,
                           versions: [{version, fluxaCode, requires, sha256, size}]}]}
    GET  {url}/{id}/{version}.zip   that version's .zip

The sources and their keys live beside the config, in a file only the user reads
(extension-sources.json); the page gets them without the keys. Available: each source's
extensions with the newest version that fits this editor (its fluxaCode). Installing one brings
first what it requires from the same source — when it isn't installed, or is too old — checks
each .zip against its SHA-256 and puts it in the user's extensions (plugins.install_zip): the
editor loads them when it opens again.
"""

import hashlib
import json
import os
import socket
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import company
import config_store
import plugins
import vault
import version
from i18n import http_error, t

router = APIRouter(prefix="/plugins", tags=["plugins"])
TIMEOUT = httpx.Timeout(15.0, read=120.0)  # a .zip may be big (the Bible's: ~50 MB)


def _path() -> Path:
    return Path(config_store.CONFIG_PATH).with_name("extension-sources.json")


def _load() -> list[dict[str, Any]]:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [s for s in data.get("sources", []) if isinstance(s, dict) and s.get("url")] if isinstance(data, dict) else []


def _save(sources: list[dict[str, Any]]) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"sources": sources}, indent=2, ensure_ascii=False), encoding="utf-8")
    if os.name != "nt":
        tmp.chmod(0o600)  # its keys: only the user
    tmp.replace(path)


def _public(source: dict[str, Any]) -> dict[str, Any]:
    return {"id": source["id"], "url": source["url"], "name": source.get("name") or source["url"],
            "user": source.get("user") or {}}


def _source(sid: str) -> dict[str, Any]:
    found = next((s for s in _load() if s["id"] == sid), None)
    if not found:
        raise http_error(404, "plugins.sourceNotFound")
    return found


def _client() -> httpx.Client:
    """Every call to a source (the tests put a server of their own here)."""
    return httpx.Client(timeout=TIMEOUT, follow_redirects=True, headers={"User-Agent": "fluxa-code"})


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


PORTAL = "/api/extensoes"  # where the company's Portal keeps its source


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
    data = _json(_call("GET", source["url"], source.get("token", "")))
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
    out = []
    for source in _load():
        item = {**_public(source), "extensions": [], "error": None}
        try:
            item["extensions"] = [_describe(e, installed) for e in _catalog(source).values()]
        except HTTPException as err:
            item["error"] = err.detail
        out.append(item)
    portal = company.portal()  # the vault's, once the person said yes to it: its sign-in comes filled in
    known = {s["url"] for s in out}
    return {"sources": out, "editor": version.current(), "portal": portal if portal and portal not in known else ""}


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
        res = _call("GET", f"{source['url']}/{step['id']}/{step['version']}.zip", source.get("token", ""))
        if step["sha256"] and hashlib.sha256(res.content).hexdigest() != step["sha256"].lower():
            raise http_error(502, "plugins.badChecksum", id=step["id"], version=step["version"])
        out = plugins.install_zip(res.content)
        if out["id"] != step["id"]:
            raise http_error(502, "plugins.sourceAnswer")
        done.append({"id": out["id"], "version": out["version"]})
    return {"installed": done, "restart": True}
