"""The exe in Windows: 'Abrir com o Fluxa Code' (open with Fluxa Code) in Explorer's
context menu, and `cfx .` in a terminal, like VS Code's `code .`.

The menu: classic shell verbs under HKEY_CURRENT_USER (no admin rights): on a folder,
on a folder's background and on a file. Windows 11 lists them under "Show more
options" (or Shift+right-click); its new top-level menu only takes packaged apps.

The command: a folder of launchers on the user's PATH, as VS Code's bin folder —
cfx.cmd for PowerShell and cmd, and cfx, a POSIX script for WSL (which appends the
Windows PATH to its own and sees C: files as executable) and Git Bash. Each turns the
path into a Windows one (a WSL folder → \\\\wsl.localhost\\<distro>\\…) and starts the exe
with it, without waiting.

The link: fluxa-code://… in a browser opens the editor (company.py), by a key of its own under
HKEY_CURRENT_USER too. The installer sets it, whatever its two boxes say, and the uninstaller
takes it out. A test build has a scheme of its own (fluxa-code-teste).
"""

import os
import re
import sys
from pathlib import Path

from i18n import t

if os.name == "nt":
    import ctypes
    import winreg

# The exe's title and name (desktop.py, from the build): a test build gets its own entry.
TITLE = os.environ.get("CE_APP_TITLE", "Fluxa Code")
LABEL = f"Abrir com o {TITLE}"
VERB = os.environ.get("CE_APP_NAME", "FluxaCode")
COMMAND = os.environ.get("CE_APP_COMMAND", "cfx")
SCHEME = re.sub(r"(?<=[a-z])(?=[A-Z])", "-", VERB).lower()  # FluxaCode → fluxa-code
# key under HKCU\Software\Classes → argument Explorer hands to the exe
TARGETS = {
    r"Directory\shell": "%V",
    r"Directory\Background\shell": "%V",
    r"*\shell": "%1",
}


def _exe() -> str | None:
    """The packaged exe (a dev run has no exe to put in the menu)."""
    return sys.executable if os.name == "nt" and getattr(sys, "frozen", False) else None


def _key(target: str) -> str:
    return rf"Software\Classes\{target}\{VERB}"


def _registered_exe() -> str | None:
    """The exe the menu starts: `"<exe>" "%V"`."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _key(r"Directory\shell") + r"\command") as key:
            command = winreg.QueryValueEx(key, "")[0]
    except OSError:
        return None
    return command.split('"')[1] if command.startswith('"') else command


def status() -> dict:
    exe = _exe()
    if not exe:
        return {"supported": False, "enabled": False}
    registered = _registered_exe()
    return {"supported": True, "enabled": registered is not None, "current": registered == exe}


def register() -> None:
    exe = _exe()
    for target, arg in TARGETS.items():
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _key(target)) as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, LABEL)
            winreg.SetValueEx(key, "Icon", 0, winreg.REG_SZ, f'"{exe}",0')
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _key(target) + r"\command") as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, f'"{exe}" "{arg}"')


def unregister() -> None:
    for target in TARGETS:
        for sub in (r"\command", ""):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, _key(target) + sub)
            except FileNotFoundError:
                pass


def refresh() -> None:
    """At startup: the exe the menu or the command starts is gone (a new build elsewhere,
    another folder) → point them at this one. One still there keeps them: an installed
    editor and a build beside it don't take them from each other on every launch."""
    exe = _exe()
    if not exe:
        return
    for registered, fix in ((_registered_exe, register), (_command_exe, register_command), (_link_exe, register_link)):
        try:
            target = registered()
            if target and target != exe and not Path(target).exists():
                fix()
        except Exception:  # noqa: BLE001 — the editor opens without it
            pass


# ── fluxa-code://… ──

LINK_KEY = rf"Software\Classes\{SCHEME}"


def _link_exe() -> str | None:
    """The exe the link starts: `"<exe>" "%1"`."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, LINK_KEY + r"\shell\open\command") as key:
            command = winreg.QueryValueEx(key, "")[0]
    except OSError:
        return None
    return command.split('"')[1] if command.startswith('"') else command


def link_status() -> dict:
    exe = _exe()
    if not exe:
        return {"supported": False, "enabled": False}
    registered = _link_exe()
    return {"supported": True, "enabled": registered is not None, "current": registered == exe}


def register_link() -> None:
    exe = _exe()
    for sub, name, value in (
        ("", "", f"URL:{TITLE}"),
        ("", "URL Protocol", ""),  # what makes the key a link's
        (r"\DefaultIcon", "", f'"{exe}",0'),
        (r"\shell\open\command", "", f'"{exe}" "%1"'),
    ):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, LINK_KEY + sub) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)


def unregister_link() -> None:
    for sub in (r"\shell\open\command", r"\shell\open", r"\shell", r"\DefaultIcon", ""):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, LINK_KEY + sub)
        except FileNotFoundError:
            pass


# ── `cfx .` ──

def _bin_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / VERB / "bin"


def _cmd_exe(exe: str) -> str:
    """The exe as cfx.cmd names it, in ASCII when it can: cmd reads a batch file in the
    console's code page, which may lack a letter of the path (João on 437). The user's
    folders go as %LOCALAPPDATA% & co., which cmd expands whole; else the 8.3 short name."""
    for var in ("LOCALAPPDATA", "APPDATA", "USERPROFILE"):
        base = os.environ.get(var, "").rstrip("\\")
        rest = exe[len(base):]
        if base and exe.lower().startswith(base.lower() + "\\") and rest.isascii():
            return f"%{var}%" + rest.replace("%", "%%")
    if not exe.isascii() and os.name == "nt":
        short = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.kernel32.GetShortPathNameW(exe, short, len(short)):
            exe = short.value
    return exe.replace("%", "%%")


def cmd_script(exe: str) -> str:
    """cfx.cmd: `start` returns at once (a batch file waits even for a windowed exe).
    cmd can't stand in a network folder (\\\\wsl.localhost\\…): it starts in Windows' own,
    where `.` would point — so a relative path there is an error, not C:\\Windows."""
    return "\r\n".join([
        "@echo off",
        "setlocal",
        f"rem {TITLE}: {COMMAND} .",
        f'set "exe={_cmd_exe(exe)}"',
        'if "%~1"=="" (',
        '  start "" "%exe%"',
        "  exit /b",
        ")",
        'set "arg=%~1"',
        'if /i "%CD%"=="%SystemRoot%" if not "%arg:~1,1%"==":" if not "%arg:~0,2%"=="\\\\" (',
        f"  echo {COMMAND}: {t('config.commandUnc')} 1>&2",
        "  exit /b 1",
        ")",
        'if not exist "%~1" (',
        f'  echo {COMMAND}: "%~1": {t("config.commandMissing")} 1>&2',
        "  exit /b 1",
        ")",
        'start "" "%exe%" "%~f1"',
        "",
    ])


def _sh_quote(exe: str) -> str:
    return "'" + exe.replace("'", "'\\''") + "'"


def sh_script(exe: str) -> str:
    """cfx for WSL (wslpath) and Git Bash (cygpath). It keeps the exe's path as is (UTF-8):
    the one to read back which exe the launchers start."""
    missing = t("config.commandMissing")
    return "\n".join([
        "#!/bin/sh",
        f"# {TITLE}: {COMMAND} .",
        f"exe={_sh_quote(exe)}",
        "if command -v wslpath >/dev/null 2>&1; then conv=wslpath; else conv=cygpath; fi",
        "if [ $# -gt 0 ]; then",
        f'  [ -e "$1" ] || {{ printf "%s\\n" "{COMMAND}: $1: {missing}" >&2; exit 1; }}',
        '  case "$1" in -*) set -- "./$1" ;; esac  # a name, not an option of wslpath',
        '  win="$($conv -aw "$1")" && [ -n "$win" ] || exit 1',
        '  set -- "$win"',
        "fi",
        '"$($conv -u "$exe")" "$@" </dev/null >/dev/null 2>&1 &',
        "",
    ])


def _command_exe() -> str | None:
    """The exe the launchers start, read back from the POSIX one."""
    try:
        lines = (_bin_dir() / COMMAND).read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError):
        return None
    line = next((line for line in lines if line.startswith("exe='")), None)
    return line[len("exe='"):-1].replace("'\\''", "'") if line else None


def _same_dir(a: str, b: Path) -> bool:
    return os.path.normcase(os.path.expandvars(a).rstrip("\\/")) == os.path.normcase(str(b))


def _on_path(path: str, folder: Path) -> bool:
    return any(_same_dir(p, folder) for p in path.split(";") if p)


def with_dir(path: str, folder: Path) -> str:
    """The PATH value with `folder` at its end (once)."""
    parts = [p for p in path.split(";") if p and not _same_dir(p, folder)]
    return ";".join([*parts, str(folder)])


def without_dir(path: str, folder: Path) -> str:
    return ";".join(p for p in path.split(";") if p and not _same_dir(p, folder))


def _user_path() -> tuple[str, int]:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            return winreg.QueryValueEx(key, "Path")
    except OSError:
        return "", winreg.REG_EXPAND_SZ


def _set_user_path(value: str, kind: int) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
        winreg.SetValueEx(key, "Path", 0, kind, value)
    # Explorer rereads it, so terminals opened from now on find the command
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "Environment", 0x0002, 5000, None)


def command_status() -> dict:
    exe = _exe()
    if not exe:
        return {"supported": False, "enabled": False, "command": COMMAND}
    target = _command_exe()
    enabled = (target is not None and (_bin_dir() / f"{COMMAND}.cmd").is_file()
               and _on_path(_user_path()[0], _bin_dir()))
    return {"supported": True, "enabled": enabled, "current": enabled and target == exe, "command": COMMAND}


def register_command() -> None:
    exe, folder = _exe(), _bin_dir()
    folder.mkdir(parents=True, exist_ok=True)
    # ASCII but for a path with no short name: then the console's code page is the best bet
    oem = f"cp{ctypes.windll.kernel32.GetOEMCP()}"
    (folder / f"{COMMAND}.cmd").write_bytes(cmd_script(exe).encode(oem, errors="replace"))
    (folder / COMMAND).write_bytes(sh_script(exe).encode("utf-8"))
    path, kind = _user_path()
    if not _on_path(path, folder):
        _set_user_path(with_dir(path, folder), kind)
    # the editor's own terminals, opened from now on, find it too
    os.environ["PATH"] = with_dir(os.environ.get("PATH", ""), folder)


def unregister_command() -> None:
    folder = _bin_dir()
    path, kind = _user_path()
    if _on_path(path, folder):
        _set_user_path(without_dir(path, folder), kind)
    os.environ["PATH"] = without_dir(os.environ.get("PATH", ""), folder)
    for name in (f"{COMMAND}.cmd", COMMAND):
        (folder / name).unlink(missing_ok=True)
