"""Python lint and formatting through the `ruff` binary.

The editor's /api/lint and /api/format (backend/routers/fs.py) call this module for
Python files: `lint()` returns diagnostics in the same dict shape the pyflakes path
produces, `format_code()` returns the whole document reformatted. Ruff is a single
native executable, so both are a subprocess with the code on stdin — nothing is
written to disk and no ruff.toml of the workspace is consulted beyond what ruff
finds by itself (`--stdin-filename editor.py` keeps the paths stable).

Where the binary comes from:
  - packaged exe: scripts/build_windows.sh adds ruff.exe next to the exe
    (`--add-binary ...ruff.exe;.`), so it lives in sys._MEIPASS;
  - dev / Linux install: the `ruff` pip package (pyproject.toml) ships the
    binary in the venv's bin/Scripts, and exposes
    `ruff.__main__.find_ruff_bin()` to locate it;
  - last resort: whatever `ruff` is on PATH.

When no binary exists `lint()` returns None (the caller falls back to pyflakes) and
`format_code()` raises RuffError.
"""

import json
import os
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from wsl_utils import NO_WINDOW

_EXE = "ruff.exe" if os.name == "nt" else "ruff"
_TIMEOUT = 10
# Fed to --select: syntax errors (E9) and pyflakes' rules (F) — what the
# pyflakes path reported, so the editor's warnings don't change character.
_RULES = "E9,F"
# F-rules that are really errors (code that will raise NameError at runtime).
_ERROR_CODES = {"F821", "F822", "F823"}


class RuffError(Exception):
    """ruff could not format the code (unavailable, or the code doesn't parse)."""


@lru_cache(maxsize=1)
def ruff_bin() -> str | None:
    """Path of the ruff executable, or None when none is installed."""
    candidates: list[Path | str | None] = []
    if getattr(sys, "frozen", False):
        candidates.append(Path(getattr(sys, "_MEIPASS", "")) / _EXE)
    try:
        from ruff.__main__ import find_ruff_bin
        candidates.append(find_ruff_bin())
    except (ImportError, FileNotFoundError):
        pass
    candidates.append(Path(sys.executable).parent / _EXE)
    candidates.append(shutil.which("ruff"))
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(candidate)
    return None


def _run(args: list[str], code: str) -> subprocess.CompletedProcess | None:
    """Run ruff with `code` on stdin; None on timeout or when it can't be spawned."""
    binary = ruff_bin()
    if not binary:
        return None
    try:
        return subprocess.run(
            [binary, *args], input=code, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=_TIMEOUT,
            creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def _is_syntax_error(code: str | None) -> bool:
    # Older ruff reports syntax errors with code null; 0.9+ uses "invalid-syntax".
    return code is None or code == "invalid-syntax" or code.startswith("E9")


def lint(code: str) -> list[dict] | None:
    """Diagnostics [{line, col, message, severity}] (1-based), or None when ruff is
    unavailable or failed — the caller then falls back to pyflakes."""
    proc = _run([
        "check", "--quiet", "--no-cache", "--no-fix", "--output-format", "json",
        "--select", _RULES, "--stdin-filename", "editor.py", "-",
    ], code)
    # 0 = clean, 1 = findings; anything else is ruff itself failing.
    if proc is None or proc.returncode not in (0, 1):
        return None
    try:
        findings = json.loads(proc.stdout or "[]")
    except ValueError:
        return None
    diagnostics = []
    for item in findings:
        rule = item.get("code")
        location = item.get("location") or {}
        message = item.get("message") or ""
        if _is_syntax_error(rule):
            severity = "error"
        else:
            message = f"{message} ({rule})"
            severity = "error" if rule in _ERROR_CODES else "warning"
        diagnostics.append({
            "line": int(location.get("row") or 1),
            "col": int(location.get("column") or 1),
            "message": message,
            "severity": severity,
        })
    return diagnostics


def _clean_format_error(stderr: str) -> str:
    """'error: Failed to parse editor.py:1:7: msg' → '1:7: msg'."""
    line = next((ln.strip() for ln in stderr.splitlines() if ln.strip()), "")
    for noise in ("error: ", "Failed to parse ", "editor.py:"):
        if line.startswith(noise):
            line = line[len(noise):]
    return line or "ruff não conseguiu formatar o código"


def format_code(code: str, *, line_length: int | None = None) -> str:
    """The whole document reformatted by `ruff format`. Raises RuffError when ruff
    is unavailable or the code doesn't parse (message: 'line:col: reason')."""
    if not ruff_bin():
        raise RuffError("ruff não está disponível")
    # No --quiet here: it would also silence the parse error we want to show.
    args = ["format", "--no-cache", "--stdin-filename", "editor.py"]
    if line_length:
        args += ["--line-length", str(int(line_length))]
    proc = _run([*args, "-"], code)
    if proc is None:
        raise RuffError("ruff não respondeu")
    if proc.returncode != 0:
        raise RuffError(_clean_format_error(proc.stderr))
    return proc.stdout
