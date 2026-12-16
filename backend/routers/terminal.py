"""Interactive terminal bridged to the browser over a WebSocket.

Unix: a real PTY via os.openpty() + create_subprocess_exec — the shell is a
normal child process whose stdio is the PTY slave, launched through
`setsid -c` so it gets the slave as its CONTROLLING terminal (Ctrl+C works).

Windows: a ConPTY via pywinpty (same foundation VS Code uses). Reads block,
so a daemon thread pumps output into the event loop.
"""

import asyncio
import contextlib
import json
import os
import shutil
import threading

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

import vault
from config_store import load_config
from wsl_utils import wsl_target

IS_WINDOWS = os.name == "nt"

if IS_WINDOWS:
    try:
        from winpty import PtyProcess  # pywinpty (ConPTY)
    except ImportError:
        PtyProcess = None
else:
    import fcntl
    import pty
    import struct
    import termios

router = APIRouter(prefix="/terminal", tags=["terminal"])


async def _end(ws: WebSocket) -> None:
    """The shell ended: the page hears it (its tab says so), and the handler's receive()
    returns, for it to clean up."""
    with contextlib.suppress(RuntimeError, WebSocketDisconnect):  # the page left first
        await ws.close()


def _workspace_cwd() -> str:
    cwd = load_config().get("workspaceRoot") or ""
    if not cwd or not os.path.isdir(cwd):
        cwd = os.path.expanduser("~")
    return cwd


def _unix_shells() -> list[dict]:
    """Installed login shells (deduped by name — /bin/bash and /usr/bin/bash
    are the same choice), with the user's $SHELL first."""
    current = os.environ.get("SHELL") or "/bin/bash"
    candidates = [current]
    try:
        with open("/etc/shells", encoding="utf-8") as fh:
            candidates += [line.strip() for line in fh
                           if line.strip() and not line.startswith("#")]
    except OSError:
        candidates += ["/bin/bash", "/bin/sh"]
    shells, seen = [], set()
    for path in candidates:
        name = os.path.basename(path)
        if name in seen or not os.path.exists(path):
            continue
        seen.add(name)
        shells.append({"id": path, "label": name})
    return shells


def _windows_shells(cwd: str) -> list[dict]:
    shells = []
    wsl = wsl_target(cwd)
    if wsl:
        shells.append({"id": "wsl", "label": f"WSL ({wsl[0]})"})
    for exe, label in (("powershell.exe", "PowerShell"), ("pwsh.exe", "PowerShell 7"), ("cmd.exe", "CMD")):
        if shutil.which(exe) or (exe == "cmd.exe" and os.environ.get("COMSPEC")):
            shells.append({"id": exe, "label": label})
    return shells


@router.get("/shells")
def list_shells():
    """Shell choices for the terminal dropdown. Ids are what the WS accepts
    as ?shell=; the first entry is the default."""
    shells = _windows_shells(_workspace_cwd()) if IS_WINDOWS else _unix_shells()
    return {"shells": shells, "default": shells[0]["id"] if shells else ""}


@router.websocket("/ws")
async def terminal_ws(ws: WebSocket):
    if not vault.allows("terminal"):  # the company's policy, or the machine's file: no shell here
        await ws.close(code=1008)
        return
    await ws.accept()
    shell = ws.query_params.get("shell") or ""
    if IS_WINDOWS:
        await _serve_windows(ws, _workspace_cwd(), shell)
    else:
        await _serve_unix(ws, _workspace_cwd(), shell)


# ── Windows (ConPTY via pywinpty) ────────────────────────────────────────────

async def _serve_windows(ws: WebSocket, cwd: str, shell_id: str = "") -> None:
    if PtyProcess is None:
        await ws.send_text(
            "\x1b[91mTerminal indisponível: o pacote 'pywinpty' não está instalado.\x1b[0m\r\n"
        )
        await ws.close()
        return

    # WSL workspace: open the shell INSIDE the distro (like VS Code's
    # Remote-WSL terminal) instead of a Windows shell on the UNC path.
    # The workspace is passed as the UNC *cwd* — wsl.exe converts it to the
    # Linux path itself; a quoted `--cd` argument gets mangled by the winpty
    # cmdline and the process dies at spawn.
    wsl = wsl_target(cwd)
    if wsl and shell_id in ("", "wsl"):
        distro, _linux_path = wsl
        proc = PtyProcess.spawn(["wsl.exe", "-d", distro], cwd=cwd)
    else:
        # An explicit Windows shell from the dropdown, validated against the
        # advertised list; anything else falls back to the default chain.
        allowed = {s["id"] for s in _windows_shells(cwd)}
        shell = (shell_id in allowed and shell_id != "wsl" and shutil.which(shell_id)) or None
        shell = shell or (
            shutil.which("powershell.exe")
            or os.environ.get("COMSPEC")
            or "cmd.exe"
        )
        # A LIST, never an f-string: spawn() shlex-splits strings, so a path
        # with spaces ("C:\Program Files\PowerShell\7\pwsh.exe") is torn at
        # the space and the session dies at spawn.
        proc = PtyProcess.spawn([shell], cwd=cwd)

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def reader() -> None:
        try:
            while proc.isalive():
                data = proc.read(4096)  # blocking, returns str
                if not data:
                    break
                loop.call_soon_threadsafe(queue.put_nowait, data)
        except (EOFError, ConnectionAbortedError, OSError):
            pass
        loop.call_soon_threadsafe(queue.put_nowait, None)

    threading.Thread(target=reader, daemon=True).start()

    async def pump_to_client():
        while True:
            data = await queue.get()
            if data is None:  # shell exited
                await _end(ws)
                break
            await ws.send_text(data)

    sender = asyncio.create_task(pump_to_client())

    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if msg.get("bytes") is not None:
                proc.write(msg["bytes"].decode("utf-8", errors="ignore"))
            elif msg.get("text") is not None:
                try:
                    ctrl = json.loads(msg["text"])
                except json.JSONDecodeError:
                    proc.write(msg["text"])
                    continue
                if ctrl.get("type") == "resize":
                    proc.setwinsize(int(ctrl.get("rows", 24)), int(ctrl.get("cols", 80)))
    except WebSocketDisconnect:
        pass
    finally:
        sender.cancel()
        try:
            proc.terminate(force=True)
        except Exception:
            pass


# ── Unix (real PTY) ──────────────────────────────────────────────────────────

def _set_winsize(fd: int, rows: int, cols: int) -> None:
    winsize = struct.pack("HHHH", rows, cols, 0, 0)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, winsize)


async def _serve_unix(ws: WebSocket, cwd: str, shell_id: str = "") -> None:
    allowed = {s["id"] for s in _unix_shells()}
    shell = shell_id if shell_id in allowed else (os.environ.get("SHELL") or "/bin/bash")

    master, slave = pty.openpty()
    env = {**os.environ, "TERM": "xterm-256color"}

    # `setsid -c` gives the shell a new session with the slave PTY as its
    # CONTROLLING terminal, so Ctrl+C / Ctrl+Z reach the running command.
    # (preexec_fn breaks under uvloop; `setsid -c` sidesteps that.)
    proc = await asyncio.create_subprocess_exec(
        "setsid", "-c", shell, "-i",
        stdin=slave, stdout=slave, stderr=slave,
        cwd=cwd, env=env,
    )
    os.close(slave)
    os.set_blocking(master, False)

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def on_readable():
        try:
            data = os.read(master, 65536)
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            data = b""
        if not data:  # EOF, and it stays readable: read no more, or the loop never rests
            loop.remove_reader(master)
        queue.put_nowait(data)

    loop.add_reader(master, on_readable)

    async def pump_to_client():
        while True:
            data = await queue.get()
            if not data:  # EOF: shell exited
                await _end(ws)
                break
            await ws.send_bytes(data)

    sender = asyncio.create_task(pump_to_client())

    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            # Keystrokes arrive as binary; control messages (resize) as text JSON.
            if msg.get("bytes") is not None:
                os.write(master, msg["bytes"])
            elif msg.get("text") is not None:
                try:
                    ctrl = json.loads(msg["text"])
                except json.JSONDecodeError:
                    os.write(master, msg["text"].encode())
                    continue
                if ctrl.get("type") == "resize":
                    _set_winsize(master, int(ctrl.get("rows", 24)), int(ctrl.get("cols", 80)))
    except WebSocketDisconnect:
        pass
    finally:
        loop.remove_reader(master)
        sender.cancel()
        try:
            proc.kill()
        except ProcessLookupError:
            pass
        os.close(master)
