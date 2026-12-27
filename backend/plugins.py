"""Plugins: folders that add to the editor — VS Code's idea of extensions, with no build.

A plugin is a folder with a plugin.json:

    {
      "id": "documentos",               the folder's name: a-z, 0-9 and -
      "name": "Documentos",                 a text, or one per language:
      "version": "1.0.0",                   {"pt-BR": "…", "en": "…"}
      "description": "…",
      "frontend": "index.js",           ES module; the page calls its activate(ctx)
      "styles": ["DocEditor.css"],      stylesheets loaded with it
      "backend": "backend.py",          optional: its `router` answers at /api/plugins/<id>,
                                        and its agent_tools() goes to the assistants (below)
      "requires": ["documentos>=1.0"],  plugins that must load before this one, each with the
                                        versions it works with ("documentos" alone: any)
      "fluxaCode": ">=1.0",             the editor's versions it works with (">=1.1, <2")
      "projectMarkers": ["livro.yaml"], a file that marks a project's folder (launch.py)
      "claude": "claude"                a Claude Code plugin (skills…) in this folder (below)
    }

They live in two places: the built-in ones (plugins/ beside backend/, or inside the exe — none,
as the editor ships: each person installs the extensions they want; CE_BUILTIN_PLUGINS_DIR points
elsewhere, as the extensions' repositories do in their tests) and the user's own (CE_PLUGINS_DIR,
else %APPDATA%\\FluxaCode\\plugins on Windows and ~/.config/FluxaCode/plugins elsewhere, beside
the app's config). A user's plugin with the id of a built-in one replaces it. Every plugin's files
are served at /plugins/<id>/. CE_BUILTIN_PLUGINS (ids, comma-separated) narrows the built-in ones.

A plugin's Python is imported as the package ce_plugins.<id> (its backend file is the
package, so `from . import x` reads x.py from its folder, and another plugin can import
`ce_plugins.<id>.x`). It runs inside the editor's process, with the editor's modules
(routers.fs, spellcheck, config_store, wsl_utils) and the packages in plugin_runtime. Its
shutdown(), if it has one, runs when the editor closes: the processes it started go with it.

A backend may give the assistants tools: agent_tools() returns a list of
    {"name": "bancos_consultar", "description": "…", "input": {JSON schema of the arguments},
     "read_only": True | (lambda args: bool), "run": (lambda args: str)}
They reach an assistant (the Claude Code plugin's) through the editor's MCP server
(routers/mcp.py); one that only reads goes ahead, any other waits for the user's yes in the
assistant's panel.

A plugin may also bring a Claude Code plugin — a folder with .claude-plugin/plugin.json and
skills/<name>/SKILL.md — named by "claude" in its manifest. The Claude Code the Claude Code
plugin starts gets it with --plugin-dir (claude_plugins()): its skills exist in those
conversations only, and nothing is written into the project or the user's ~/.claude.

With the editor connected to the company's vault (vault.py), its policy may keep a plugin off
— an assistant the company doesn't use, say: such a plugin counts as switched off (no tools,
no skills, its interface isn't activated) and its backend's routes answer 403. The same for
every plugin while the editor is locked, waiting for someone to connect to the vault.
"""

import importlib.util
import io
import json
import logging
import os
import re
import shutil
import sys
import types
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import config_store
import plugin_runtime  # noqa: F401 — so the exe carries what plugins import
import vault
import version
from i18n import http_error, t

log = logging.getLogger("plugins")

ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
REQUIREMENT = re.compile(r"^([a-z0-9][a-z0-9-]{0,40})\s*(.*)$")  # "bancos>=1.1" → bancos, >=1.1
COMPARISON = re.compile(r"^(>=|<=|==|!=|>|<)?\s*(\d+(?:\.\d+){0,2})$")
MANIFEST = "plugin.json"
PACKAGE = "ce_plugins"

if os.environ.get("CE_BUILTIN_PLUGINS_DIR"):
    BUILTIN_DIR = Path(os.environ["CE_BUILTIN_PLUGINS_DIR"]).expanduser()
elif hasattr(sys, "_MEIPASS"):  # packaged by PyInstaller
    BUILTIN_DIR = Path(sys._MEIPASS) / "plugins"
else:
    BUILTIN_DIR = Path(__file__).resolve().parent.parent / "plugins"


def user_dir() -> Path:
    if os.environ.get("CE_PLUGINS_DIR"):
        return Path(os.environ["CE_PLUGINS_DIR"]).expanduser()
    if os.name == "nt":
        return Path(os.environ.get("APPDATA") or Path.home()) / "FluxaCode" / "plugins"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "FluxaCode" / "plugins"


@dataclass
class Plugin:
    id: str
    dir: Path
    builtin: bool
    manifest: dict[str, Any] = field(default_factory=dict)
    error: str | None = None  # why it can't run (bad plugin.json, missing requirement, backend failed)

    @property
    def wants(self) -> list[tuple[str, str]]:
        """(id, versions) of each plugin it requires: "bancos>=1.1" → ("bancos", ">=1.1")."""
        items = [str(r).strip() for r in self.manifest.get("requires") or []]
        # one that isn't an id stays as it is: no plugin has it, so it shows as missing
        return [(m[1], m[2].strip()) if (m := REQUIREMENT.match(r)) else (r, "") for r in items]

    @property
    def requires(self) -> list[str]:
        return [plugin_id for plugin_id, _ in self.wants]


def fits(installed: str, versions: str) -> bool:
    """Whether a version is within ">=1.1, <2" (a version alone: that one or newer; nothing:
    any). A comparison that isn't one raises ValueError."""
    have = version.parse(installed)
    for part in filter(None, (p.strip() for p in versions.split(","))):
        match = COMPARISON.match(part)
        if not match:
            raise ValueError(part)
        op, want = match[1] or ">=", version.parse(match[2])
        width = max(len(have), len(want))  # 1.1 and 1.1.0 are the same
        a, b = have + (0,) * (width - len(have)), want + (0,) * (width - len(want))
        if not {">=": a >= b, "<=": a <= b, "==": a == b, "!=": a != b, ">": a > b, "<": a < b}[op]:
            return False
    return True


def _editor_mismatch(manifest: dict[str, Any]) -> str | None:
    """Why this editor can't run the plugin (its "fluxaCode"), or None when it can."""
    versions = str(manifest.get("fluxaCode") or "")
    if not fits(version.current(), versions):
        return t("plugins.needsEditor", versions=versions, version=version.current())
    return None


def _read(folder: Path, builtin: bool) -> Plugin | None:
    path = folder / MANIFEST
    if not path.is_file():
        return None
    plugin = Plugin(id=folder.name, dir=folder, builtin=builtin)
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            raise ValueError(t("plugins.notObject"))
        plugin.manifest = manifest
        plugin.id = str(manifest.get("id") or folder.name)
        if not ID.match(plugin.id):
            raise ValueError(t("plugins.badId", id=repr(plugin.id)))
        try:
            plugin.error = _editor_mismatch(manifest)
        except ValueError as err:
            raise ValueError(t("plugins.badVersions", versions=str(err))) from None
    except (OSError, ValueError) as err:
        plugin.error = f"plugin.json: {err}"
    return plugin


def _builtin_ids() -> set[str] | None:
    """The built-in plugins to load (CE_BUILTIN_PLUGINS); None: every one in plugins/."""
    ids = os.environ.get("CE_BUILTIN_PLUGINS")
    return {i.strip() for i in ids.split(",") if i.strip()} if ids is not None else None


def discover() -> dict[str, Plugin]:
    """Every installed plugin by id, in load order (each after what it requires)."""
    found: dict[str, Plugin] = {}
    shipped = _builtin_ids()
    for base, builtin in ((BUILTIN_DIR, True), (user_dir(), False)):
        if not base.is_dir():
            continue
        for folder in sorted(p for p in base.iterdir() if p.is_dir()):
            plugin = _read(folder, builtin)
            if not plugin or (builtin and shipped is not None and plugin.id not in shipped):
                continue
            found[plugin.id] = plugin  # a user's plugin replaces the built-in one
    ordered: dict[str, Plugin] = {}

    def visit(plugin: Plugin, path: tuple[str, ...]) -> None:
        if plugin.id in ordered or plugin.id in path:
            return
        for req, versions in plugin.wants:
            if req not in found:
                plugin.error = plugin.error or t("plugins.missingRequirement", id=req)
                continue
            visit(found[req], (*path, plugin.id))
            installed = str(found[req].manifest.get("version") or "0")
            try:
                ok = fits(installed, versions)
            except ValueError:
                plugin.error = plugin.error or f"plugin.json: {t('plugins.badVersions', versions=versions)}"
                continue
            if not ok:
                plugin.error = plugin.error or t("plugins.oldRequirement", id=req, versions=versions, version=installed)
        ordered[plugin.id] = plugin

    for plugin in found.values():
        visit(plugin, ())
    return ordered


def project_markers() -> tuple[str, ...]:
    """Files that make a folder a project (beyond .git) — Explorer's "Abrir com" (Open with) opens it there."""
    return tuple(m for p in discover().values() if not p.error
                 for m in p.manifest.get("projectMarkers") or [] if isinstance(m, str))


def _disabled() -> set[str]:
    return set(config_store.load_config().get("disabledPlugins") or [])


def _enabled(plugin: Plugin, plugins: dict[str, Plugin], disabled: set[str]) -> bool:
    if plugin.error or plugin.id in disabled or vault.blocked(plugin.id):
        return False
    return all(r in plugins and _enabled(plugins[r], plugins, disabled) for r in plugin.requires)


def switched_on(plugin_id: str) -> bool:
    """Whether a plugin is on in this editor: installed and sound, not switched off in Extensions
    nor kept off by the company's policy — and so is every plugin it requires."""
    found = _loaded or discover()
    plugin = found.get(plugin_id)
    return plugin is not None and _enabled(plugin, found, _disabled())


# --- loading -----------------------------------------------------------------------------

_loaded: dict[str, Plugin] = {}
_agent_tools: dict[str, Any] = {}  # plugin id → its agent_tools()
_shutdowns: dict[str, Any] = {}  # plugin id → its shutdown()


def _import_backend(plugin: Plugin) -> types.ModuleType:
    if PACKAGE not in sys.modules:
        root = types.ModuleType(PACKAGE)
        root.__path__ = []
        sys.modules[PACKAGE] = root
    name = f"{PACKAGE}.{plugin.id.replace('-', '_')}"
    spec = importlib.util.spec_from_file_location(
        name, plugin.dir / plugin.manifest["backend"], submodule_search_locations=[str(plugin.dir)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        del sys.modules[name]
        raise
    return module


class _PluginFiles(StaticFiles):
    """A plugin's folder over HTTP — its Python stays private."""

    async def get_response(self, path: str, scope):
        if path.endswith((".py", ".pyc")) or "__pycache__" in path:
            raise HTTPException(404)
        return await super().get_response(path, scope)


def mount(app: FastAPI) -> None:
    """Serve every plugin's files and plug in their backends. Call before the catch-all
    "/" mount. A plugin that fails keeps its error (shown in Extensions); the editor runs."""
    _loaded.clear()
    _agent_tools.clear()
    _shutdowns.clear()
    for plugin in discover().values():
        _loaded[plugin.id] = plugin
        app.mount(f"/plugins/{plugin.id}", _PluginFiles(directory=plugin.dir), name=f"plugin-{plugin.id}")
        if plugin.error or not plugin.manifest.get("backend"):
            continue
        if any(_loaded.get(r) is None or _loaded[r].error for r in plugin.requires):
            plugin.error = t("plugins.requirementFailed")
            continue
        try:
            module = _import_backend(plugin)
            router = getattr(module, "router", None)
            if router is not None:
                app.include_router(router, prefix=f"/api/plugins/{plugin.id}", dependencies=[Depends(_gate(plugin.id))])
            if callable(getattr(module, "agent_tools", None)):
                _agent_tools[plugin.id] = module.agent_tools
            if callable(getattr(module, "shutdown", None)):
                _shutdowns[plugin.id] = module.shutdown
        except Exception as err:  # noqa: BLE001 — a broken plugin must not take the editor down
            log.exception("plugin %s", plugin.id)
            plugin.error = f"backend: {type(err).__name__}: {err}"


def _gate(plugin_id: str):
    """Before every request to a plugin's backend: the company's policy may keep it off."""
    def allowed() -> None:
        if vault.blocked(plugin_id):
            raise http_error(403, "plugins.blockedByPolicy")
    return allowed


def shutdown() -> None:
    """The editor is closing: every backend's shutdown(), each on its own."""
    for plugin_id, stop in _shutdowns.items():
        try:
            stop()
        except Exception:  # noqa: BLE001 — one plugin failing leaves the others to close
            log.exception("shutdown of %s", plugin_id)


def agent_tools() -> dict[str, dict[str, Any]]:
    """The tools of the plugins switched on, by name (see the module's docstring)."""
    disabled = _disabled()
    tools: dict[str, dict[str, Any]] = {}
    for plugin_id, provide in _agent_tools.items():
        plugin = _loaded.get(plugin_id)
        if plugin is None or not _enabled(plugin, _loaded, disabled):
            continue
        try:
            for tool in provide():
                tools[tool["name"]] = tool
        except Exception:  # noqa: BLE001 — one plugin's tools failing leaves the others
            log.exception("agent tools of %s", plugin_id)
    return tools


def _claude_dir(plugin: Plugin) -> Path | None:
    """The plugin's Claude Code plugin (its manifest's "claude"): a folder inside its own,
    with .claude-plugin/plugin.json — else None."""
    folder = plugin.manifest.get("claude")
    if not isinstance(folder, str):
        return None
    path = (plugin.dir / folder).resolve()
    ok = plugin.dir.resolve() in path.parents and (path / ".claude-plugin" / "plugin.json").is_file()
    return path if ok else None


def claude_plugins() -> list[Path]:
    """The Claude Code plugins of the plugins switched on, for --plugin-dir."""
    return [path for _, path in claude_plugin_sources()]


def claude_plugin_sources() -> list[tuple["Plugin", Path]]:
    """(the editor's plugin, its Claude Code plugin folder) for the plugins switched on."""
    disabled = _disabled()
    return [(plugin, path) for plugin in _loaded.values()
            if _enabled(plugin, _loaded, disabled) and (path := _claude_dir(plugin))]


# --- the API: list, switch on/off, install ------------------------------------------------

router = APIRouter(prefix="/plugins", tags=["plugins"])


def _text(value: Any, default: str = "") -> str | dict[str, str]:
    """A manifest text: a string, or {locale: string} for the page to pick from."""
    if isinstance(value, dict):
        return {str(k): str(v) for k, v in value.items() if isinstance(v, str)} or default
    return str(value) if value else default


def _describe(plugin: Plugin, plugins: dict[str, Plugin], disabled: set[str]) -> dict[str, Any]:
    m = plugin.manifest
    base = f"/plugins/{plugin.id}/"
    return {
        "id": plugin.id,
        "name": _text(m.get("name"), plugin.id),
        "version": str(m.get("version") or ""),
        "description": _text(m.get("description")),
        "builtin": plugin.builtin,
        "requires": [f"{plugin_id} {versions}".strip() for plugin_id, versions in plugin.wants],
        "fluxaCode": str(m.get("fluxaCode") or ""),
        "enabled": _enabled(plugin, plugins, disabled),
        "disabled": plugin.id in disabled,
        "blocked": vault.blocked(plugin.id),  # kept off by the company's policy (vault.py)
        "error": plugin.error,
        "frontend": base + m["frontend"] if isinstance(m.get("frontend"), str) else None,
        "styles": [base + s for s in m.get("styles") or [] if isinstance(s, str)],
        "claude": _claude_dir(plugin) is not None,  # brings skills to Claude Code
    }


@router.get("")
def list_plugins():
    """What's installed, in load order. Plugins installed after the editor started
    show up only after a restart (their backend loads at startup)."""
    plugins = _loaded or discover()
    disabled = _disabled()
    return {"plugins": [_describe(p, plugins, disabled) for p in plugins.values()],
            "folder": str(user_dir())}


class SwitchBody(BaseModel):
    enabled: bool


@router.put("/{plugin_id}")
def switch_plugin(plugin_id: str, body: SwitchBody):
    if plugin_id not in (_loaded or discover()):
        raise http_error(404, "plugins.notFound")
    disabled = _disabled()
    disabled.discard(plugin_id) if body.enabled else disabled.add(plugin_id)
    config_store.save_config({"disabledPlugins": sorted(disabled)})
    return list_plugins()


@router.post("/open-folder")
def open_folder():
    """The user's plugins folder in Explorer — where a plugin's folder goes by hand."""
    from routers.fs import open_with_system

    folder = user_dir()
    folder.mkdir(parents=True, exist_ok=True)
    open_with_system(folder)
    return {"path": str(folder)}


@router.post("/install")
async def install_plugin(request: Request):
    """A plugin as a .zip (its plugin.json at the root or in one folder) → the user's
    plugins folder. Takes effect when the editor restarts."""
    vault.require("install")  # an extension is code running in the editor: the policy may say no
    return install_zip(await request.body())


def install_zip(data: bytes) -> dict[str, Any]:
    """A plugin's .zip into the user's plugins folder (replacing the one of that id): the upload's
    and an extension source's (plugin_sources.py). Raises HTTPException when it can't."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise http_error(400, "plugins.notZip")
    names = [n for n in archive.namelist() if not n.endswith("/")]
    manifests = [n for n in names if n.rsplit("/", 1)[-1] == MANIFEST and n.count("/") <= 1]
    if len(manifests) != 1:
        raise http_error(400, "plugins.noManifest")
    prefix = manifests[0][: -len(MANIFEST)]
    try:
        manifest = json.loads(archive.read(manifests[0]).decode("utf-8"))
        plugin_id = str(manifest.get("id") or prefix.strip("/"))
    except (ValueError, AttributeError):
        raise http_error(400, "plugins.badManifest")
    if not ID.match(plugin_id):
        raise http_error(400, "plugins.badPluginId", id=repr(plugin_id))
    try:
        mismatch = _editor_mismatch(manifest)
    except ValueError:
        raise http_error(400, "plugins.badManifest")
    if mismatch:  # it would install and never load
        raise HTTPException(400, mismatch)
    target = user_dir() / plugin_id
    staging = target.with_name(f".{plugin_id}.novo")
    shutil.rmtree(staging, ignore_errors=True)
    for name in names:
        if not name.startswith(prefix):
            continue
        rel = PurePosixPath(name[len(prefix):])
        if rel.is_absolute() or ".." in rel.parts or "\\" in name or ":" in name:  # the last two: Windows' paths
            raise http_error(400, "plugins.badZipPath", name=name)
        out = staging / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(archive.read(name))
    shutil.rmtree(target, ignore_errors=True)
    staging.rename(target)
    return {"id": plugin_id, "version": str(manifest.get("version") or ""), "path": str(target), "restart": True}
