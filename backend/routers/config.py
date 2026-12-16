from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

import vault
import version
import windows_shell
from config_store import load_config, load_storage, open_workspace, save_config, update_storage
from routers.fs import open_url
from i18n import http_error

router = APIRouter(prefix="/config", tags=["config"])


@router.get("")
def get_config():
    return load_config()


class ConfigBody(BaseModel):
    workspaceRoot: str | None = None
    autoSave: bool | None = None
    maxFileSizeKB: int | None = Field(None, ge=1, le=100_000)
    sqlFormatStyle: Literal["aligned", "left"] | None = None
    sqlKeywordCase: Literal["upper", "lower", "preserve"] | None = None
    sqlIndentWidth: int | None = Field(None, ge=1, le=16)
    language: Literal["auto", "pt-BR", "en"] | None = None
    theme: Literal["system", "light", "dark"] | None = None
    palette: Literal["default", "violet", "rose", "blue", "amber", "emerald", "custom"] | None = None
    paletteColor: str | None = Field(None, pattern=r"^(#[0-9a-fA-F]{3}|#[0-9a-fA-F]{6})?$")
    design: Literal["fluxaway", "bootstrap", "metallic"] | None = None
    metalFinish: Literal["aurum", "inox", "black-inox", "bronze", "cobalt", "cobalt-aurum", "ferrum"] | None = None
    editorFontSize: int | None = Field(None, ge=8, le=40)
    editorTabSize: int | None = Field(None, ge=1, le=8)
    editorWordWrap: bool | None = None
    editorActiveLine: bool | None = None
    editorTrailingSpace: bool | None = None
    editorCodeTheme: Literal["dark", "auto"] | None = None  # the code's colours: always dark, or the theme's
    editorRulers: str | None = Field(None, max_length=60, pattern=r"^[\d,;\s]*$")
    terminalFontSize: int | None = Field(None, ge=8, le=40)
    terminalShell: str | None = None
    checkUpdates: bool | None = None
    keybindings: dict[str, str] | None = None


@router.put("")
def update_config(body: ConfigBody):
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    folder = updates.pop("workspaceRoot", None)
    if folder is not None and (fixed := vault.fixed_workspace()) and folder != fixed:
        raise http_error(403, "vault.folderFixed", path=fixed)  # the machine's: not the person's to change
    if folder:
        try:
            open_workspace(folder)  # also tracks it in the recent folders
        except ValueError:
            raise http_error(400, "config.folderMissing", path=folder) from None
    elif folder == "":
        updates["workspaceRoot"] = ""
    return save_config(updates)


@router.get("/storage")
def get_storage():
    """The page's localStorage, which the desktop window forgets when it closes."""
    return load_storage()


class StorageBody(BaseModel):
    changes: dict[str, str | None] = {}  # None: removed
    clear: bool = False


@router.post("/storage")
def post_storage(body: StorageBody):
    update_storage(body.changes, body.clear)
    return {"ok": True}


@router.get("/context-menu")
def get_context_menu():
    """"Abrir com o Fluxa Code" (open with Fluxa Code) in Windows Explorer (only for the packaged exe)."""
    return windows_shell.status()


class EnabledBody(BaseModel):
    enabled: bool


@router.put("/context-menu")
def set_context_menu(body: EnabledBody):
    if not windows_shell.status()["supported"]:
        raise http_error(400, "config.exeOnly")
    try:
        windows_shell.register() if body.enabled else windows_shell.unregister()
    except OSError as err:
        raise http_error(500, "config.menuFailed", error=err)
    return windows_shell.status()


@router.get("/terminal-command")
def get_terminal_command():
    """`cfx .` in a terminal opens the folder in the editor (only for the packaged exe)."""
    return windows_shell.command_status()


@router.put("/terminal-command")
def set_terminal_command(body: EnabledBody):
    if not windows_shell.command_status()["supported"]:
        raise http_error(400, "config.exeOnly")
    try:
        windows_shell.register_command() if body.enabled else windows_shell.unregister_command()
    except OSError as err:
        raise http_error(500, "config.commandFailed", error=err)
    return windows_shell.command_status()


@router.get("/version")
def get_version(check: bool = False, force: bool = False):
    """The editor's version — and, with check, whether GitHub has a newer release."""
    if not check:
        return {"version": version.current(), "latest": None, "url": version.RELEASES_URL, "newer": False}
    return version.check(force=force)


class UrlBody(BaseModel):
    url: str


@router.post("/open-url")
def post_open_url(body: UrlBody):
    """A web page in the system's browser (the desktop window has no address bar)."""
    url = body.url.strip()
    if not url.lower().startswith(("http://", "https://")):
        raise http_error(400, "config.badUrl")
    open_url(url)
    return {"opened": True}
