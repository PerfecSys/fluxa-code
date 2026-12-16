"""What `FluxaCode.exe <path>` opens — the Explorer menu passes a folder or a file.

A folder is the workspace. A file opens the project around it — the nearest folder
up with a .git or a plugin's project file, like a book's livro.yaml (else the file's
own folder) — and the file itself.
"""

import re
from pathlib import Path

import plugins


def clean(arg: str) -> str:
    """The path as typed. Windows reads `"C:\\"` as `C:"` (\\" is a quote): a drive's
    root comes back as `C:`, which would be the current folder on C:."""
    path = arg.strip().strip('"')
    return path + "\\" if re.fullmatch(r"[A-Za-z]:", path) else path


def launch_target(arg: str) -> tuple[str, str | None] | None:
    """(workspace folder, file to open relative to it | None), or None if `arg`
    isn't an existing folder or file."""
    try:
        path = Path(clean(arg)).expanduser().resolve()
    except (OSError, ValueError):
        return None
    if path.is_dir():
        return str(path), None
    if not path.is_file():
        return None
    markers = (".git", *plugins.project_markers())
    root = next((p for p in path.parents if any((p / m).exists() for m in markers)), path.parent)
    return str(root), path.relative_to(root).as_posix()
