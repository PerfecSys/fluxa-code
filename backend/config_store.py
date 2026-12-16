"""Persisted app configuration (the open workspace folder, the editor's settings).

The default folder can come from the environment (DEFAULT_WORKSPACE) so the app runs
unchanged on the host (dev) and inside a container, where the workspace is a mounted volume.
"""

import json
import os
from pathlib import Path

CONFIG_PATH = Path(os.environ.get("CONFIG_PATH") or (Path(__file__).resolve().parent / ".config.json"))

DEFAULTS = {
    "workspaceRoot": os.environ.get("DEFAULT_WORKSPACE", ""),
    # Recently opened workspace folders (most recent first).
    "recentFolders": [],
    # Save dirty tabs automatically ~1s after typing stops.
    "autoSave": False,
    # Largest file the editor/search will read, in KB.
    "maxFileSizeKB": 2000,
    # The SQL formatter of the editor itself (sqlparse) — only when no plugin formats .sql
    # (the Bancos plugin does, with its own options): "aligned" = keywords aligned on the
    # right (the "river" style; it glues commands together), "left" = all at the left margin.
    "sqlFormatStyle": "left",
    "sqlKeywordCase": "upper",  # upper | lower | preserve
    "sqlIndentWidth": 4,  # only in the "left" style
    # Plugins switched off in Extensions (by id).
    "disabledPlugins": [],
    # The interface's language: auto (the system's) | pt-BR | en.
    "language": "auto",
    # Look: system (the system's light or dark, as before there was a choice) | light | dark.
    "theme": "system",
    # FluxaWay's looks: the accent palette (custom: paletteColor), the design, and the
    # Metallic design's finish.
    "palette": "default",
    "paletteColor": "",
    "design": "fluxaway",
    "metalFinish": "aurum",
    "editorFontSize": 14,
    "editorTabSize": 4,
    "editorWordWrap": True,
    # the code's look (components/editor/codeEditing.js): the cursor's line, the spaces left at
    # the end of lines, the rulers' columns ("80, 120"; empty: none)
    "editorActiveLine": True,
    "editorTrailingSpace": True,
    "editorCodeTheme": "dark",
    "editorRulers": "",
    "terminalFontSize": 13,
    "terminalShell": "",  # an id from /api/terminal/shells; empty: the system's default
    # Ask GitHub for a newer release when the editor opens (version.py).
    "checkUpdates": True,
    # The window's shortcuts the user changed: command id → "Ctrl+Shift+P" ("" = none);
    # the defaults live in frontend/keybindings.js.
    "keybindings": {},
}


# The desktop app runs one process (with its own server) per window, all sharing
# this file. Once pinned (desktop.py), a window keeps ITS folder in memory: another
# window opening a folder no longer switches this one's. The file still records the
# last folder opened — where the next plain launch starts.
_pinned_root: str | None = None


def fixed_workspace() -> str | None:
    """The one folder this editor opens, when the machine's administrator fixed it — vault.py
    puts its own answer here (the machine's file); by itself, the editor has none."""
    return None


def pin_workspace(root: str) -> None:
    global _pinned_root
    _pinned_root = root


def load_config() -> dict:
    data = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        try:
            stored = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            # The editor spoke only Portuguese before it had a language setting: a config
            # from then keeps it, instead of following a Windows in English.
            stored.setdefault("language", "pt-BR")
            data.update(stored)
        except (json.JSONDecodeError, OSError, AttributeError):
            pass
    if _pinned_root is not None:
        data["workspaceRoot"] = _pinned_root
    if fixed := fixed_workspace():  # the machine's: neither the file nor a window changes it
        data["workspaceRoot"], data["recentFolders"] = fixed, []
    return data


def save_config(data: dict) -> dict:
    current = load_config()
    if fixed_workspace():
        data = {k: v for k, v in data.items() if k not in ("workspaceRoot", "recentFolders")}
    current.update({k: v for k, v in data.items() if k in DEFAULTS})
    if _pinned_root is not None and "workspaceRoot" in data:
        pin_workspace(current["workspaceRoot"])
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(current, indent=2), encoding="utf-8")
    return current


def _storage_path() -> Path:
    return CONFIG_PATH.with_name("ui-storage.json")


def load_storage() -> dict[str, str]:
    """The page's localStorage, kept beside the config: the desktop window forgets its
    own when it closes (WebView2 in private mode, and a new port — a new origin — at
    every launch)."""
    try:
        data = json.loads(_storage_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, str)} if isinstance(data, dict) else {}


def update_storage(changes: dict[str, str | None], clear: bool = False) -> None:
    """Merge a window's changes (None removes the key): the other windows' keys stay."""
    data = {} if clear else load_storage()
    for key, value in changes.items():
        if value is None:
            data.pop(key, None)
        else:
            data[key] = value
    path = _storage_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")  # one per window's process
    temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)


def open_workspace(folder: str) -> dict:
    """Make `folder` the open workspace and the most recent of the recent folders.
    Raises ValueError if it isn't a folder."""
    path = Path(folder).expanduser()
    if not path.is_dir():
        raise ValueError(f"Folder does not exist: {path}")
    resolved = str(path.resolve())
    recent = [resolved] + [f for f in load_config().get("recentFolders", []) if f != resolved]
    return save_config({"workspaceRoot": resolved, "recentFolders": recent[:8]})
