"""Desktop entry point: embeds the FastAPI server and opens the app in a
native-looking window.

Window strategy, in order of preference:
  1. pywebview (native WebView2 window on Windows), when installed;
  2. Edge/Chrome in --app mode — a chromeless standalone window. A dedicated
     --user-data-dir forces a separate browser process, so the process only
     exits when THIS window closes (otherwise an already-running browser
     adopts the window and the spawned process returns immediately);
  3. a tab of the default browser (a Linux with Firefox alone), until its pages are closed
     (backend/routers/presence.py).

The window gets in with a secret drawn at every start (backend/guard.py): only it talks to
the server.

`FluxaCode.exe --server-only [port]` starts just the HTTP server — used by
the build verification and handy for debugging. It has no secret unless CE_TOKEN gives
one (then the log prints the address that gets in); the guard's other checks still hold.

`FluxaCode.exe --integrate menu,command [--lang en]` is the installer's: the Explorer
menu and the `cfx` command, exactly the ones listed on and the others off (the
uninstaller passes ""), with Settings → Windows' own code; "link" is the fluxa-code:// link.

`FluxaCode.exe fluxa-code://ligar?cofre=…` is a click in the browser (backend/company.py): the
page asks the person before anything else. Nothing else in that command line is read.
"""

import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import urllib.request
from pathlib import Path

# PyInstaller onefile unpacks bundled data into sys._MEIPASS.
BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def _identity() -> dict:
    """The exe's name, title and terminal command, written by scripts/build_windows.sh. A test
    build ("teste") has its own, so it runs beside the everyday one as a new user's would."""
    try:
        return json.loads((BASE_DIR / "app_identity.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


IDENTITY = {"name": "FluxaCode", "title": "Fluxa Code", "command": "cfx", **_identity()}
WINDOW_TITLE = IDENTITY["title"]


def _data_dir() -> Path:
    """Per-user config, log and plugins — the exe's folder may be read-only."""
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or (Path.home() / "AppData/Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base / IDENTITY["name"]


# The data folder's name before Fluxa Code: the everyday exe's and the test build's.
LEGACY_NAMES = {"FluxaCode": "CodeEditor", "FluxaCodeTeste": "CodeEditorTeste"}


def _take_legacy_data() -> None:
    """The first start after the new name: the old folder (config, sessions, extensions, the
    connections' passwords and their key) is copied to the new one. The old one stays as it
    was, for the old exe. Copied whole or not at all: a half copy would never be finished."""
    new = _data_dir()
    legacy = LEGACY_NAMES.get(IDENTITY["name"])
    old = new.with_name(legacy) if legacy else None
    if new.exists() or old is None or not old.is_dir():
        return
    partial = new.with_name(new.name + ".copiando")
    try:
        shutil.rmtree(partial, ignore_errors=True)
        shutil.copytree(old, partial, ignore=shutil.ignore_patterns("desktop.log"))
        partial.rename(new)
    except OSError:
        shutil.rmtree(partial, ignore_errors=True)


_take_legacy_data()

# In a --windowed PyInstaller app there is no console: sys.stdout/stderr are
# None, and the first log write (uvicorn logs at startup) raises and kills
# the process silently. Route them to a log file next to the user config.
if sys.stdout is None or sys.stderr is None:
    _log_path = _data_dir() / "desktop.log"
    _log_path.parent.mkdir(parents=True, exist_ok=True)
    _log_file = open(_log_path, "a", buffering=1, encoding="utf-8", errors="replace")
    if sys.stdout is None:
        sys.stdout = _log_file
    if sys.stderr is None:
        sys.stderr = _log_file

# Must happen before the backend is imported (config_store reads CONFIG_PATH
# at import time).
os.environ.setdefault("CONFIG_PATH", str(_data_dir() / "config.json"))
# the app's own plugins folder, beside its config (%APPDATA%\<name>\plugins, ~/.config/<name>/plugins)
os.environ.setdefault("CE_PLUGINS_DIR", str(_data_dir() / "plugins"))
os.environ["CE_APP_NAME"], os.environ["CE_APP_TITLE"] = IDENTITY["name"], IDENTITY["title"]
os.environ["CE_APP_COMMAND"] = IDENTITY["command"]
sys.path.insert(0, str(BASE_DIR / "backend"))

import uvicorn  # noqa: E402

import company  # noqa: E402
import config_store  # noqa: E402
import guard  # noqa: E402
import i18n  # noqa: E402
import plugins  # noqa: E402
import restart  # noqa: E402
import windows_shell  # noqa: E402
from launch import launch_target  # noqa: E402
from main import app  # noqa: E402  — backend/main.py
from routers import presence  # noqa: E402


def _path_arg() -> str | None:
    """`FluxaCode.exe <folder | file>` (the Explorer menu), skipping our flags."""
    args = sys.argv[1:]
    for i, arg in enumerate(args):
        if arg.startswith("--") or (i > 0 and args[i - 1] == "--server-only" and arg.isdigit()):
            continue
        return arg
    return None


def _start_workspace() -> str | None:
    """This window's folder: the one passed on the command line, else the last one
    opened. Pinned in memory, so other windows can't switch it. Returns the file
    to open, when a file was passed."""
    config_store.pin_workspace(config_store.load_config().get("workspaceRoot") or "")
    arg = _path_arg()
    target = launch_target(arg) if arg else None
    if not target:
        return None
    root, file = target
    config_store.open_workspace(root)
    return file


def _said(key: str) -> str:
    """A message for the terminal: there is no page yet to say the language, so with "auto" it is the system's."""
    i18n.ACCEPT.set(os.environ.get("LC_ALL") or os.environ.get("LANG") or "")
    return i18n.t(key)


def _integrate() -> bool:
    """`--integrate <list>`, from the installer: set the Windows integrations and quit."""
    if "--integrate" not in sys.argv:
        return False
    args = sys.argv[sys.argv.index("--integrate") + 1:]
    wanted = set(args[0].split(",")) if args and not args[0].startswith("--") else set()
    if "--lang" in args[:-1]:  # the installer's language, for the texts cfx prints
        i18n.ACCEPT.set(args[args.index("--lang") + 1])
    for name, state, on, off in (
        ("menu", windows_shell.status, windows_shell.register, windows_shell.unregister),
        ("command", windows_shell.command_status, windows_shell.register_command,
         windows_shell.unregister_command),
        ("link", windows_shell.link_status, windows_shell.register_link, windows_shell.unregister_link),
    ):
        try:
            if name in wanted:
                on()
            elif state()["current"]:  # off is ours only: another exe's (a build beside) stays
                off()
        except OSError:
            import traceback
            traceback.print_exc()  # desktop.log
    return True


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_until_up(url: str, timeout: float = 20.0) -> bool:
    import time
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(urllib.request.Request(
                    url, headers={"Authorization": f"Bearer {guard.TOKEN}"}), timeout=1):
                return True
        except OSError:
            time.sleep(0.15)
    return False


def _find_browser() -> str | None:
    override = os.environ.get("CE_BROWSER")
    if override and Path(override).exists():
        return override
    if os.name == "nt":
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        local = os.environ.get("LOCALAPPDATA", "")
        candidates = [
            rf"{pf86}\Microsoft\Edge\Application\msedge.exe",
            rf"{pf}\Microsoft\Edge\Application\msedge.exe",
            rf"{pf}\Google\Chrome\Application\chrome.exe",
            rf"{local}\Google\Chrome\Application\chrome.exe",
        ]
        return next((c for c in candidates if c and Path(c).exists()), None)
    return next(
        (path for name in ("chromium", "chromium-browser", "google-chrome", "microsoft-edge")
         if (path := shutil.which(name))),
        None,
    )


def _from_sources_on_windows() -> bool:
    return os.name == "nt" and not getattr(sys, "frozen", False)


def _quietly(fn) -> None:
    """A nicety that must never take the window down with it."""
    try:
        fn()
    except Exception:  # noqa: BLE001
        import traceback
        traceback.print_exc()


def _own_taskbar_entry() -> None:
    """Run from the sources (python desktop.py), Windows takes the window for Python's: its
    group in the taskbar, its icon. An app id of its own keeps it apart (the exe has its own path,
    which is its id already — and its pinned shortcut's)."""
    import ctypes
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"PerfecSys.{IDENTITY['name']}.Sources")
    except (AttributeError, OSError):
        pass


def _set_window_icons() -> None:
    """The editor's icon on this process's windows (the title bar, the taskbar) — from the
    sources, they'd have python.exe's. Once the window shows (pywebview's shown event)."""
    import ctypes
    from ctypes import wintypes
    icon = BASE_DIR / "frontend" / "assets" / "icon.ico"
    user32 = ctypes.windll.user32
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    WM_SETICON, ICON_SMALL, ICON_BIG, IMAGE_ICON, LR_LOADFROMFILE = 0x80, 0, 1, 1, 0x10
    sizes = {ICON_BIG: user32.GetSystemMetrics(11), ICON_SMALL: user32.GetSystemMetrics(49)}  # SM_CXICON, SM_CXSMICON
    handles = {kind: user32.LoadImageW(None, str(icon), IMAGE_ICON, size, size, LR_LOADFROMFILE) for kind, size in sizes.items()}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid() and user32.IsWindowVisible(hwnd):
            for kind, handle in handles.items():
                if handle:
                    user32.SendMessageW(hwnd, WM_SETICON, kind, handle)
        return True

    user32.EnumWindows(each, 0)


def _open_window(url: str) -> None:
    # Preferred: pywebview (WebView2) — the window belongs to THIS process,
    # so the taskbar shows FluxaCode's icon instead of the browser's. Any
    # failure (not installed, missing runtime, broken bundle) falls back to a
    # browser app-mode window so the app always opens.
    try:
        import webview
        # text_select: pywebview turns off selecting text in the page, unless asked
        window = webview.create_window(WINDOW_TITLE, url, width=1400, height=900, text_select=True)
        if _from_sources_on_windows():
            _own_taskbar_entry()
            window.events.shown += lambda: _quietly(_set_window_icons)
        restart.close = window.destroy
        webview.start()
        return
    except Exception as error:
        restart.close = None
        # not installed at all (the Linux package) is no failure: straight to the browser
        if not (isinstance(error, ModuleNotFoundError) and error.name == "webview"):
            import traceback
            traceback.print_exc()  # lands in desktop.log when packaged

    browser = _find_browser()
    if browser:
        profile = Path(tempfile.gettempdir()) / f"{IDENTITY['name']}-window-profile"
        window = subprocess.Popen(
            [
                browser,
                f"--app={url}",
                f"--user-data-dir={profile}",
                "--no-first-run",
                "--no-default-browser-check",
            ],
        )
        restart.close = window.terminate
        window.wait()
        return

    # Last resort: regular browser tab; keep serving while it is open (routers/presence.py).
    # No browser at all: say so and end, rather than serve a window that never opens.
    import webbrowser
    if not webbrowser.open(url):
        sys.exit(_said("desktop.noBrowser"))
    presence.wait_until_closed()


def _start_again() -> None:
    """The page asked for the editor to open again (backend/restart.py): the same program, on this
    window's folder. Started once the window is gone — a browser still open on its profile would
    take the new window and end at once."""
    folder = config_store.load_config().get("workspaceRoot") or ""
    program = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, str(Path(__file__).resolve())]
    flags = {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" \
        else {"start_new_session": True}
    subprocess.Popen(
        [*program, *([folder] if folder else [])], close_fds=True,
        # the exe unpacks itself for the new process, instead of using this one's folder, which goes with it
        env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}, **flags)


def main() -> None:
    if company.take_link(sys.argv[1:]):  # before any flag is looked at
        del sys.argv[1:]
    if _integrate():
        return
    open_file = _start_workspace()
    windows_shell.refresh()  # a new build elsewhere: the Explorer menu follows the exe

    if "--server-only" in sys.argv:
        # Port: positional arg after the flag, else CE_PORT, else 8123.
        idx = sys.argv.index("--server-only")
        arg = sys.argv[idx + 1] if len(sys.argv) > idx + 1 and sys.argv[idx + 1].isdigit() else None
        port = int(arg or os.environ.get("CE_PORT", "8123"))
        if guard.TOKEN:  # CE_TOKEN's: it gets in as often as needed (a ticket gets in once)
            print(f"Fluxa Code: http://127.0.0.1:{port}/?token={guard.TOKEN}", flush=True)
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="info", server_header=False)
        return

    guard.TOKEN = secrets.token_urlsafe(32)
    port = _free_port()
    url = f"http://127.0.0.1:{port}"
    server = threading.Thread(
        target=uvicorn.run,
        kwargs={"app": app, "host": "127.0.0.1", "port": port, "log_level": "warning", "server_header": False},
        daemon=True,
    )
    server.start()
    if not _wait_until_up(f"{url}/api/config"):
        sys.exit(_said("desktop.noAnswer"))
    _open_window(guard.signed(f"{url}/?open={urllib.parse.quote(open_file)}" if open_file else f"{url}/"))
    # os._exit skips the server's lifespan: the processes the plugins started end here
    _quietly(plugins.shutdown)
    if restart.wanted:
        _quietly(_start_again)
    os._exit(0)  # window closed → drop the daemon server thread immediately


if __name__ == "__main__":
    main()
