"""Run a shell command in the workspace root.

This endpoint is only ever reached after the human has explicitly approved a
command the agent proposed (or when the user triggers one from the UI). It runs
with the workspace folder as the working directory, captures combined output,
and enforces a timeout so a hung command can't block forever (command_line.py).
"""

import subprocess

from fastapi import APIRouter
from pydantic import BaseModel

import command_line
import vault
from routers.fs import _workspace_root
from wsl_utils import wsl_target
from i18n import http_error

router = APIRouter(prefix="/exec", tags=["exec"])

MAX_OUTPUT = 20_000
TIMEOUT_SECONDS = 120


class ExecBody(BaseModel):
    command: str


@router.post("")
def run_command(body: ExecBody):
    vault.require("terminal")  # a command at the person's request is a terminal by another door
    root = _workspace_root()
    command = body.command.strip()
    if not command:
        raise http_error(400, "exec.empty")

    wsl = wsl_target(str(root))
    if wsl:
        # WSL workspace: run inside the distro (cmd.exe can't even cd
        # into a UNC path, and the user expects Linux tooling anyway).
        distro, linux_path = wsl
        start = {"args": ["wsl.exe", "-d", distro, "--cd", linux_path, "-e", "bash", "-lc", command]}
    else:
        start = {**command_line.system(command), "cwd": str(root)}
    try:
        done = command_line.run(TIMEOUT_SECONDS, merged=True, **start)
    except subprocess.TimeoutExpired:
        return {"exitCode": None, "output": f"Command timed out after {TIMEOUT_SECONDS}s.", "timedOut": True}
    except OSError as err:
        raise http_error(500, "exec.startFailed", error=err)

    text = done.stdout
    if len(text) > MAX_OUTPUT:
        text = text[:MAX_OUTPUT] + "\n… (output truncated)"
    return {"exitCode": done.returncode, "output": text, "timedOut": False}
