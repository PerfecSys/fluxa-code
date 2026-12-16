"""Working on WSL folders from the Windows build.

Windows reaches WSL files natively through the \\\\wsl.localhost\\<distro>\\…
UNC share (the old \\\\wsl$ alias also works), so the regular filesystem
endpoints need nothing special. What DOES need routing is anything that runs
a process "in" the workspace — the integrated terminal and run_command must
execute inside the distro via wsl.exe, not on the Windows side.
"""

import os
import re
import subprocess

# Windows: every bare subprocess from the --windowed exe flashes a console
# window (the git status polling turned that into a strobe). Pass this as
# creationflags on ALL child processes; 0 is a harmless no-op elsewhere.
NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

WSL_UNC_RE = re.compile(
    r"^[/\\]{2}wsl(?:\.localhost|\$)[/\\]([^/\\]+)([/\\].*)?$",
    re.IGNORECASE,
)


def wsl_target(path: str) -> tuple[str, str] | None:
    """(distro, linux_path) when `path` is a WSL UNC path, else None.
    Accepts / or \\ separators: //wsl.localhost/Ubuntu/home/x → ("Ubuntu", "/home/x")."""
    match = WSL_UNC_RE.match(str(path or ""))
    if not match:
        return None
    linux_path = (match.group(2) or "/").replace("\\", "/")
    return match.group(1), (linux_path or "/")


def list_distros() -> list[str]:
    """Installed WSL distro names (Windows only; [] elsewhere or on failure)."""
    if os.name != "nt":
        return []
    try:
        out = subprocess.run(
            ["wsl.exe", "-l", "-q"], capture_output=True, timeout=10,
            creationflags=NO_WINDOW,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    # wsl.exe prints UTF-16-LE; tolerate plain output just in case.
    text = out.decode("utf-16-le", errors="ignore") if b"\x00" in out else out.decode(errors="ignore")
    return [line.strip() for line in text.splitlines() if line.strip()]
