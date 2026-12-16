"""FluxaCode.exe through PyInstaller — the same for scripts/build_windows.sh (WSL driving the
Windows Python, in its copy on C:) and for the release workflow (a Windows runner).

Run by the Windows Python that has uv.lock's packages (with its windows-build group: PyInstaller),
from a folder holding backend/, frontend/ and desktop.py (no extension: each person installs theirs).
Writes app_identity.json there and the result to dist-novo/<name>(.exe).

    python scripts/pyinstaller_windows.py --name FluxaCode --title "Fluxa Code" --command cfx --version 1.0.0 [--onedir]
"""

import argparse
import json
import sysconfig
from pathlib import Path

import PyInstaller.__main__
import winpty

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--name", required=True, help="the exe's name, which is also its data folder's")
ap.add_argument("--title", required=True, help="the window's and the Explorer menu's")
ap.add_argument("--command", required=True, help="the terminal command (cfx)")
ap.add_argument("--version", required=True)
ap.add_argument("--onedir", action="store_true", help="a folder (the installer's) instead of a single exe")
args = ap.parse_args()

identity = {"name": args.name, "title": args.title, "command": args.command, "version": args.version}
Path("app_identity.json").write_text(json.dumps(identity) + "\n", encoding="utf-8")

# pywinpty ships its own ConPTY console host (OpenConsole.exe) and the winpty fallback agent as
# .exe files inside the wheel; PyInstaller's hooks collect the DLLs but skip the EXEs — without
# them the pseudo console dies right after spawn ("Pty is closed") and the terminal breaks.
winpty_dir = Path(winpty.__file__).parent
# The ruff pip package is just a launcher around ruff.exe in Scripts; PyInstaller doesn't
# collect it, so it goes next to the exe (backend/ruff_tools.py reads it from sys._MEIPASS).
ruff = Path(sysconfig.get_path("scripts")) / "ruff.exe"

PyInstaller.__main__.run([
    "--noconfirm", "--clean", "--onedir" if args.onedir else "--onefile", "--windowed",
    "--name", args.name,
    "--icon", r"frontend\assets\icon.ico",
    "--paths", "backend",
    "--add-data", "frontend;frontend",
    "--add-data", "app_identity.json;.",
    "--add-binary", f"{winpty_dir / 'OpenConsole.exe'};winpty",
    "--add-binary", f"{winpty_dir / 'winpty-agent.exe'};winpty",
    "--add-binary", f"{ruff};.",
    "--distpath", "dist-novo",
    "desktop.py",
])
