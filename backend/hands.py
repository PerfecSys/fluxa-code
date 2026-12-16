"""This machine's hands, for assistants that run somewhere else (remote.py).

With the assistants on the company's server, the project stays here — the folder open in the
editor, and its terminal. What an assistant would do with tools of its own (read a file, edit
it, run the tests) it asks of this machine instead, one call at a time:

    run(root, "ler", {"arquivo": "loja/pedidos.py"})  →  the numbered lines

`root` is the workspace as the editor sees it: a folder of this machine, or — on Windows — a
WSL distro's (a \\\\wsl.localhost\\<distro>\\… path). Files are read and written through that
path either way; a command runs where the project lives: inside the distro (wsl.exe) for a WSL
folder, in bash on Linux and macOS, in PowerShell for a Windows folder.

Nothing leaves the folder: a path that points outside it is refused. A command is another
matter — it is the person's terminal, which is why the assistant's panel asks before each one.
The names of the tools and of their arguments are the wire's (the server's maquina plugin). What
a call answers is read by the assistant, whatever language the person writes in: it is in English,
as the tools' descriptions are, so that it is the person's language the assistant answers in.
"""

import os
import platform
import re
import socket
import subprocess
from pathlib import Path, PurePosixPath
from typing import Any

import command_line
from text_files import ENCODING_NAMES, decode, searchable
from wsl_utils import wsl_target

MAX = 30_000            # characters of an answer: the rest is cut, and said so
MAX_FILE = 2_000_000    # bytes of a file read whole
FOUND = 300             # files or lines listed
LISTED = 20_000         # files looked at, in a folder with no git to say which are the project's
SKIPPED = {".git", "node_modules", "__pycache__", ".venv", "venv", ".gradle", ".idea"}
# what an assistant has to know of it: the rest, it writes as for any other PowerShell
POWERSHELL = ("Windows PowerShell 5.1 (no && or ||; Get-Content reads UTF-8 only with -Encoding UTF8; "
              "change files with the editing tools, not with it)")
CHANGES = ("editar", "escrever", "rodar")  # what changes the project or runs in it: the person's yes first (remote.py)


class Refused(Exception):
    """What the assistant reads when a call doesn't go through."""


def about(root: Path) -> dict[str, str]:
    """What the assistants are told of this machine: its name, its system, the project's
    folder as its terminal sees it, and which terminal that is."""
    wsl = wsl_target(str(root))
    if wsl:
        return {"maquina": socket.gethostname(), "sistema": f"Windows, with WSL ({wsl[0]})",
                "pasta": wsl[1], "terminal": f"bash, in the WSL distro {wsl[0]}"}
    if os.name == "nt":
        return {"maquina": socket.gethostname(), "sistema": f"Windows {platform.release()}",
                "pasta": str(root), "terminal": POWERSHELL}
    inside = "microsoft" in platform.release().lower()
    return {"maquina": socket.gethostname(), "sistema": f"{platform.system()}{' (WSL2)' if inside else ''}",
            "pasta": str(root), "terminal": "bash"}


def _command(root: Path, command: str) -> dict[str, Any]:
    wsl = wsl_target(str(root))
    if wsl:  # cmd.exe can't even cd into a UNC path, and the project's tooling is the distro's
        return {"args": ["wsl.exe", "-d", wsl[0], "--cd", wsl[1], "-e", "bash", "-lc", command]}
    if os.name == "nt":
        return {**command_line.powershell(command), "cwd": str(root)}
    return {"args": ["bash", "-lc", command], "cwd": str(root)}


def _shell(root: Path, command: str, limit: float) -> subprocess.CompletedProcess:
    return command_line.run(limit, **_command(root, command))


def _inside(root: Path, name: str) -> Path:
    target = (root / str(name)).resolve()
    if target != root and root not in target.parents:
        raise Refused(f"{name} is outside the project's folder")
    return target


def _bytes(target: Path, name: str) -> bytes:
    if not target.is_file():
        raise Refused(f"{name} doesn't exist")
    if target.stat().st_size > MAX_FILE:
        raise Refused(f"{name} is too large to read whole: search it, or read a part of it with a command")
    return target.read_bytes()


def _text(target: Path, name: str) -> str:
    raw = _bytes(target, name)
    text, _ = decode(raw)  # the line ends as they are in the file
    return raw.decode("utf-8", errors="replace") if text is None else text


def _write(target: Path, name: str, text: str, encoding: str) -> None:
    """In the encoding the file is in — a Windows-1252 CSV stays Windows-1252 — and with the line
    ends as they came, none of Windows' own."""
    try:
        raw = text.encode(encoding)
    except UnicodeEncodeError as error:
        raise Refused(f"{name} is in {ENCODING_NAMES[encoding]}, which has no \"{text[error.start:error.end]}\": "
                      "write it without that character, or ask the person to convert the file to UTF-8") from None
    target.write_bytes(raw)


def _pattern(glob: str) -> re.Pattern:
    """A glob over the project's paths: ** crosses folders, * and ? don't."""
    out, i = "", 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif glob.startswith("**", i):
            out, i = out + ".*", i + 2
        elif glob[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif glob[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(glob[i]), i + 1
    return re.compile(out)


def _files(root: Path) -> list[str]:
    """The project's files, relative to it: what git tracks or would (so nothing it ignores —
    a build's output, node_modules), or, with no git, everything but the usual folders."""
    try:
        listed = _shell(root, "git -c core.quotepath=off ls-files -co --exclude-standard", 30)
    except (OSError, subprocess.TimeoutExpired):
        listed = None
    if listed is not None and listed.returncode == 0:
        return sorted(line for line in listed.stdout.splitlines() if line)
    found: list[str] = []
    for folder, folders, names in os.walk(root):
        folders[:] = sorted(f for f in folders if f not in SKIPPED)
        base = Path(folder).relative_to(root)
        found += [(base / name).as_posix() for name in sorted(names)]
        if len(found) > LISTED:
            break
    return found


def _matching(root: Path, glob: Any) -> list[str]:
    glob = str(glob or "**/*").lstrip("/")
    matches = _pattern(glob).fullmatch
    return [name for name in _files(root) if matches(name)]


def _read(root: Path, args: dict[str, Any]) -> str:
    lines = _text(_inside(root, args["arquivo"]), args["arquivo"]).splitlines()
    first, count = max(1, int(args.get("linha") or 1)), max(1, int(args.get("linhas") or 2000))
    shown = lines[first - 1:first - 1 + count]
    left = len(lines) - (first - 1 + len(shown))
    return ("\n".join(f"{n:6d}\t{line}" for n, line in enumerate(shown, first)) or "(empty file)") \
        + (f"\n… {left} more line(s)" if left > 0 else "")


def _raw(root: Path, args: dict[str, Any]) -> str:
    """A file as it is — "" when there is none: what the panel compares a whole new text with."""
    target = _inside(root, args["arquivo"])
    return _text(target, args["arquivo"]) if target.exists() else ""


def _find(root: Path, args: dict[str, Any]) -> str:
    names = _matching(root, args.get("padrao"))
    if not names:
        return "no files"
    return "\n".join(names[:FOUND]) + (f"\n… {len(names) - FOUND} more" if len(names) > FOUND else "")


def _search(root: Path, args: dict[str, Any]) -> str:
    try:
        wanted = re.compile(args["expressao"], re.IGNORECASE if args.get("sem_caixa") else 0)
    except re.error as error:
        raise Refused(f"invalid regular expression: {error}") from None
    found: list[str] = []
    for name in _matching(root, args.get("padrao")):
        try:
            target = _inside(root, PurePosixPath(name))  # a link may lead out of it
            if target.stat().st_size > MAX_FILE:
                continue
            text = searchable(target.read_bytes())
        except (Refused, OSError, RuntimeError):
            continue
        if text is None:
            continue  # not a text file
        found += [f"{name}:{n}:{line[:300]}" for n, line in enumerate(text.splitlines(), 1) if wanted.search(line)]
        if len(found) > FOUND:
            return "\n".join(found[:FOUND]) + "\n… there are more: narrow the expression or the pattern"
    return "\n".join(found) or "nothing found"


def _edit(root: Path, args: dict[str, Any]) -> str:
    target = _inside(root, args["arquivo"])
    text, encoding = decode(_bytes(target, args["arquivo"]))
    if text is None:
        raise Refused(f"{args['arquivo']} isn't a text file")
    old, new, every = args["de"], args["para"], bool(args.get("todas"))
    windows = "\r\n" in text  # a file of Windows' line ends keeps them: the assistant writes \n, as it read
    if windows:
        text, old, new = (part.replace("\r\n", "\n") for part in (text, old, new))
    times = text.count(old) if old else 0
    if times == 0:
        raise Refused("the text in `de` isn't in the file exactly as written: read the file again")
    if times > 1 and not every:
        raise Refused(f"the text in `de` appears {times} times: add neighbouring lines to make it unique, or use `todas`")
    text = text.replace(old, new) if every else text.replace(old, new, 1)
    _write(target, args["arquivo"], text.replace("\n", "\r\n") if windows else text, encoding)
    return f"edited: {args['arquivo']} ({times if every else 1} replacement(s))"


def _write_whole(root: Path, args: dict[str, Any]) -> str:
    target = _inside(root, args["arquivo"])
    new = not target.exists()
    encoding = "utf-8" if new else decode(target.read_bytes())[1] or "utf-8"
    target.parent.mkdir(parents=True, exist_ok=True)
    _write(target, args["arquivo"], args["conteudo"], encoding)
    return f"{'created' if new else 'replaced'}: {args['arquivo']} ({len(args['conteudo'].splitlines())} lines)"


def _run(root: Path, args: dict[str, Any]) -> str:
    limit = min(600, max(1, int(args.get("limite") or 120)))
    try:
        done = _shell(root, args["comando"], limit)
    except subprocess.TimeoutExpired:
        raise Refused(f"the command didn't finish in {limit} s and was stopped") from None
    except OSError as error:
        raise Refused(f"this machine's terminal didn't open: {error}") from None
    return f"{done.stdout}{done.stderr}".rstrip("\n") + f"\n[exit code: {done.returncode}]"


_RUN = {"ler": _read, "cru": _raw, "achar": _find, "buscar": _search, "editar": _edit, "escrever": _write_whole,
        "rodar": _run}


def run(root: Path, tool: str, args: dict[str, Any]) -> str:
    """One call of an assistant, on this machine — its answer, or Refused with why not."""
    if tool not in _RUN:
        raise Refused(f"this machine has no tool {tool}")
    try:
        done = _RUN[tool](root, args if isinstance(args, dict) else {})
    except KeyError as missing:
        raise Refused(f"the call is missing {missing}") from None
    except (OSError, ValueError, TypeError) as error:
        raise Refused(f"{type(error).__name__}: {error}") from None
    if tool == "cru" or len(done) <= MAX:  # a file to compare with is the file, whole
        return done
    return done[:MAX] + f"\n… cut: the answer had {len(done)} characters"
