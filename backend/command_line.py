"""A command line run for an assistant: what it said, as text, and an end to it when it takes too
long. For one that runs on the company's server (hands.py) and for a model of this machine's
(routers/exec.py).

A console of Windows starts in the system's old code page (850 in Brazil), in which "ação" isn't
UTF-8 and "✓" doesn't exist: the shell is told to speak UTF-8 before the command. What still comes
in another encoding — a Python that writes to a pipe, an old file that git shows — is read in
Windows' own, line by line; no program is told to write differently than in the person's terminal.
"""

import os
import signal
import subprocess
from typing import Any

from wsl_utils import NO_WINDOW

# What PowerShell writes, and what it hands to a program (a commit's message piped to git was kept with
# "?" for its accents). Where a company's policy doesn't let it be set, the command runs all the same.
# Get-Content stays as it is: 5.1 reads a file in the ANSI code page and Set-Content writes it back in
# the same one. If only the reading were UTF-8, the pair would change the file's encoding.
_POWERSHELL = "try { [Console]::OutputEncoding = $OutputEncoding = [Text.UTF8Encoding]::new($false) } catch { }\n"

# Windows' own programs by their whole path: cmd would look for them first in the project's folder.
_SYSTEM = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
# cmd looks at the code page once, as it starts: one changes it, and another runs the command — which
# goes by the environment, for the first not to take its quotes, & and > as its own.
_CMD = rf'{_SYSTEM}\cmd.exe /v:on /c "{_SYSTEM}\chcp.com 65001 >nul & {_SYSTEM}\cmd.exe /v:off /c !FLUXA_COMMAND!"'


def powershell(command: str) -> dict[str, Any]:
    """`command` in Windows PowerShell — run()'s arguments."""
    return {"args": ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _POWERSHELL + command]}


def system(command: str) -> dict[str, Any]:
    """`command` in the system's shell, cmd or sh — run()'s arguments."""
    if os.name == "nt":
        return {"args": _CMD, "env": {**os.environ, "FLUXA_COMMAND": f'"{command}"'}}
    return {"args": command, "shell": True}


def run(limit: float, merged: bool = False, **start: Any) -> subprocess.CompletedProcess:
    """Runs it for `limit` seconds at most; past them, subprocess.TimeoutExpired, with nothing of it
    left running. `merged`: its errors among its output, in the order they came."""
    process = subprocess.Popen(**start, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT if merged else subprocess.PIPE,
                               creationflags=NO_WINDOW, start_new_session=True)
    try:
        out, errors = process.communicate(timeout=limit)
    except BaseException:
        _stop(process)
        raise
    return subprocess.CompletedProcess(process.args, process.returncode, _text(out), _text(errors or b""))


def _stop(process: subprocess.Popen) -> None:
    """The shell and what it started. Killed alone, it leaves its program running — which on Windows
    still holds the output, so that the answer waited for the program to end by itself."""
    try:
        if os.name == "nt":
            subprocess.run([rf"{_SYSTEM}\taskkill.exe", "/T", "/F", "/PID", str(process.pid)],
                           capture_output=True, creationflags=NO_WINDOW, timeout=10)
        else:
            os.killpg(process.pid, signal.SIGKILL)  # start_new_session: the group is the command's
    except (OSError, subprocess.TimeoutExpired):
        pass
    process.kill()
    try:
        process.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        pass  # something that got away from the group holds the output: no waiting for it


def _text(said: bytes) -> str:
    other = "utf-8"
    if os.name == "nt":  # a command PowerShell can't parse never gets to the line that sets UTF-8
        other = "oem" if b"ParserError" in said else "mbcs"
    lines = []
    for line in said.splitlines(keepends=True):
        try:
            lines.append(line.decode("utf-8"))
        except UnicodeDecodeError:
            lines.append(line.decode(other, errors="replace"))
    return "".join(lines).replace("\r\n", "\n").replace("\r", "\n")
