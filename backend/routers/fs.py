"""Read-only-for-the-agent, read/write-for-the-human filesystem access.

All paths are relative to the currently configured workspace root and are
resolved + checked to stay inside it before touching disk.
"""

import ast
import hashlib
import json
import mimetypes
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

import ruff_tools
import symbols as symbols_module

from config_store import load_config
from text_files import ENCODING_NAMES, ENCODINGS, decode, searchable
from wsl_utils import NO_WINDOW, list_distros, wsl_target
from i18n import http_error, t

router = APIRouter(prefix="/fs", tags=["fs"])

IGNORED_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", "env",
    "dist", "build", ".pytest_cache", ".ruff_cache", ".mypy_cache",
    ".idea", ".vscode", ".DS_Store",
}
DEFAULT_MAX_READ_BYTES = 2_000_000


def _max_read_bytes() -> int:
    """Editor/search size ceiling, configurable in Settings (maxFileSizeKB)."""
    kb = load_config().get("maxFileSizeKB")
    try:
        kb = int(kb)
    except (TypeError, ValueError):
        return DEFAULT_MAX_READ_BYTES
    return kb * 1000 if kb > 0 else DEFAULT_MAX_READ_BYTES


def _workspace_root() -> Path:
    root = load_config().get("workspaceRoot") or ""
    if not root:
        raise http_error(400, "fs.noFolder")
    path = Path(root).expanduser().resolve()
    if not path.is_dir():
        raise http_error(400, "fs.folderMissing", path=path)
    return path


def _resolve_within_root(relative_path: str) -> Path:
    root = _workspace_root()
    try:
        candidate = (root / relative_path.lstrip("/")).resolve()
    except (OSError, RuntimeError):  # a link that goes round in circles
        raise http_error(400, "fs.badPath") from None
    if candidate != root and root not in candidate.parents:
        raise http_error(400, "fs.outsideFolder")
    return candidate


def _entry_within_root(relative_path: str) -> Path:
    """The entry with that name, for what acts on the entry and not on what it holds (delete,
    rename, move): a link stays the link, whatever it points to — only the folder it is in is
    resolved, and has to be inside the open one."""
    given = Path(relative_path.lstrip("/"))
    if given.name in ("", ".."):  # the open folder itself, or a way up
        return _resolve_within_root(relative_path)
    return _resolve_within_root(given.parent.as_posix()) / given.name


# A Linux link seen from Windows (\\wsl.localhost\…): neither a file nor a folder there, and Python
# doesn't take it for a link.
_LX_SYMLINK = 0xA000001D


def is_link(path: Path) -> bool:
    """A symbolic link, or a Windows junction — broken or not."""
    if path.is_symlink() or path.is_junction():
        return True
    if os.name != "nt":
        return False
    try:
        return path.lstat().st_reparse_tag == _LX_SYMLINK
    except OSError:
        return False


def _listed(folder: Path) -> list[tuple[os.DirEntry, str]]:
    """What the editor shows of a folder, folders first, each with its kind: "dir", "file",
    "link-dir" or "link" (a link to a file, a broken one). Whoever walks the project goes into
    "dir" alone: what a link points to is either in the project already or outside it, and a link
    to a folder above it has no end."""
    found = []
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.name in IGNORED_DIRS or entry.name.startswith("."):
                    continue
                try:
                    if entry.is_symlink() or entry.is_junction():
                        kind = "link-dir" if entry.is_dir() else "link"
                    elif os.name == "nt" and entry.stat(follow_symlinks=False).st_reparse_tag == _LX_SYMLINK:
                        kind = "link"  # where it leads, Windows doesn't know
                    else:
                        kind = "dir" if entry.is_dir() else "file"
                except OSError:  # a link in circles
                    kind = "link"
                found.append((entry, kind))
    except OSError:
        return []
    return sorted(found, key=lambda f: (f[1] not in ("dir", "link-dir"), f[0].name.lower()))


def _link_target(link: Path, root: Path) -> str | None:
    """Where a link to a folder leads, as the tree names it — None when it is outside the open
    folder (what is there can't be opened here)."""
    try:
        target = link.resolve()
        return target.relative_to(root).as_posix() if target != root else ""
    except (OSError, RuntimeError, ValueError):
        return None


def _build_tree(path: Path, root: Path) -> dict:
    # as_posix: the frontend treats ids as "/"-separated everywhere, so tree
    # ids must not carry Windows backslashes.
    rel = path.relative_to(root).as_posix() if path != root else ""
    children = []
    for entry, kind in _listed(path):
        if kind == "dir":
            children.append(_build_tree(Path(entry.path), root))
            continue
        node = {"id": f"{rel}/{entry.name}" if rel else entry.name, "label": entry.name}
        if kind == "link-dir":
            node.update(link="dir", target=_link_target(Path(entry.path), root))
        elif kind == "link":
            node["link"] = "file"
        children.append(node)
    return {"id": rel, "label": path.name or root.name, "children": children}


@router.get("/tree")
def get_tree():
    """The tree, and the stamp of the folders it was read from (the stamp first: a change while
    reading shows as one) — what the window compares the next looks with (POST /stat)."""
    root = _workspace_root()
    stamp = _tree_stamp(root)
    tree = _build_tree(root, root)
    return {"root": str(root), "tree": tree, "stamp": stamp}


def _places() -> list[dict]:
    """Quick-access shortcuts for the folder picker: home, and on Windows the
    WSL distros (so the .exe can open Linux projects like VS Code Remote-WSL)."""
    places = [{"label": "Home", "path": Path.home().as_posix()}]
    for distro in list_distros():
        places.append({
            "label": f"WSL: {distro}",
            "path": f"//wsl.localhost/{distro}/home",
        })
    return places


@router.get("/browse")
def browse(path: str = Query("")):
    """List subdirectories of an absolute path, for the 'Open folder' picker.
    Defaults to the home directory when no path is given. Paths use forward
    slashes in both directions (Windows APIs accept them, and the frontend
    splits on "/")."""
    import vault  # here: vault.py takes open_url from this module

    if fixed := vault.fixed_workspace():  # one folder alone: the rest of the machine isn't shown
        raise http_error(403, "vault.folderFixed", path=fixed)
    target = Path(path).expanduser() if path else Path.home()
    try:
        target = target.resolve()
    except OSError:
        raise http_error(400, "fs.badPath")
    if not target.is_dir():
        raise http_error(400, "fs.notFolder", path=target.as_posix())

    dirs = []
    try:
        for entry in sorted(target.iterdir(), key=lambda p: p.name.lower()):
            if entry.name.startswith("."):
                continue
            try:
                if entry.is_dir():
                    dirs.append(entry.name)
            except OSError:
                continue
    except PermissionError:
        raise http_error(403, "fs.denied")

    parent = target.parent.as_posix() if target.parent != target else None
    return {"path": target.as_posix(), "parent": parent, "dirs": dirs, "places": _places()}


def linux_link(entry: Path) -> str | None:
    """Where a Linux link leads, seen from Windows (\\\\wsl.localhost\\…): the tree lists it, but
    Windows doesn't read through it — the distro says where it goes ("" when it doesn't). None:
    not such a link."""
    if os.name != "nt":
        return None
    try:
        if entry.lstat().st_reparse_tag != _LX_SYMLINK:
            return None
    except OSError:
        return None
    wsl = _in_wsl(entry)
    if not wsl:
        return ""
    try:
        done = subprocess.run(["wsl.exe", "-d", wsl[0], "-e", "readlink", "--", wsl[1]], capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=10, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip()


def _not_a_file(target: Path) -> HTTPException:
    """Why what the tree lists doesn't open: a Linux link on Windows says so, and where it leads."""
    leads = linux_link(target)
    if leads is None:
        return http_error(404, "fs.fileNotFound")
    return http_error(415, "fs.linuxLinkTo", target=leads) if leads else http_error(415, "fs.linuxLink")


@router.get("/file")
def read_file(path: str = Query(...)):
    target = _resolve_within_root(path)
    if not target.is_file():
        raise _not_a_file(target)
    limit = _max_read_bytes()
    if target.stat().st_size > limit:
        raise http_error(413, "fs.tooBig", kb=limit // 1000)
    mtime = _mtime(target)  # before the text: a change in between shows as one, instead of going unseen
    content, encoding = decode_text(target.read_bytes())
    if content is None:
        raise http_error(415, "fs.binary")
    return {"path": path, "content": content, "encoding": encoding, "mtime": mtime}


def _mtime(target: Path) -> int | None:
    """The file's modification time in ms — what the editor compares to notice a change made
    outside it (a terminal, Claude Code, another program)."""
    try:
        return target.stat().st_mtime_ns // 1_000_000
    except OSError:
        return None


# the editor's biggest image (the text limit is for what the editor edits)
MAX_RAW_BYTES = 200_000_000


@router.api_route("/raw", methods=["GET", "HEAD"])  # HEAD: the image view asks the size
def read_raw(path: str = Query(...)):
    """A file's bytes as they are, with its media type — the image the editor shows."""
    target = _resolve_within_root(path)
    if not target.is_file():
        raise _not_a_file(target)
    if target.stat().st_size > MAX_RAW_BYTES:
        raise http_error(413, "fs.tooBig", kb=MAX_RAW_BYTES // 1000)
    media_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
    return FileResponse(target, media_type=media_type, headers={"Cache-Control": "no-cache"})


class StatBody(BaseModel):
    paths: list[str] = []


def _tree_stamp(root: Path) -> str:
    """A hash of every folder's modification time (folders change when something is created,
    deleted or renamed in them): the same walk as the tree, without touching the files."""
    digest = hashlib.md5()

    def walk(folder: Path) -> None:
        try:
            st = folder.stat()
            entries = sorted(os.scandir(folder), key=lambda e: e.name)
        except OSError:
            return
        digest.update(f"{folder}:{st.st_mtime_ns}\n".encode(errors="replace"))
        for entry in entries:
            if entry.name in IGNORED_DIRS or entry.name.startswith("."):
                continue
            try:
                if entry.is_dir(follow_symlinks=False) and not entry.is_junction():
                    walk(Path(entry.path))
            except OSError:
                continue

    walk(root)
    return digest.hexdigest()


@router.post("/stat")
def stat_files(body: StatBody):
    """What changed on disk since the editor looked: each open file's mtime (null: gone) and
    the stamp of the folder tree. Polled by the editor while its window is in front."""
    root = _workspace_root()
    files = {}
    for path in body.paths:
        try:
            target = _resolve_within_root(path)
        except HTTPException:
            files[path] = None
            continue
        files[path] = _mtime(target) if target.is_file() else None
    return {"files": files, "tree": _tree_stamp(root)}


def decode_text(raw: bytes) -> tuple[str | None, str]:
    """A file's text and its encoding (text_files.py), with the line breaks as Python reads text
    (CRLF -> LF). (None, "") for a binary file."""
    text, encoding = decode(raw)
    return None if text is None else text.replace("\r\n", "\n").replace("\r", "\n"), encoding


class WriteFileBody(BaseModel):
    content: str
    encoding: str = "utf-8"  # the one it was read in: a Windows-1252 CSV stays Windows-1252
    # The version the text was made from — the mtime it was read with, null when it was seen gone.
    # With it, a file that changed since isn't written over; without it, it is written as it is.
    mtime: int | None = None


def _line_break(target: Path) -> str:
    """The line break a file already has — CRLF stays CRLF, LF stays LF, on any system (the
    text comes with LF only: decode_text). A new file gets LF."""
    try:
        return "\r\n" if b"\r\n" in target.read_bytes() else "\n"
    except OSError:
        return "\n"


@router.put("/file")
def write_file(body: WriteFileBody, path: str = Query(...)):
    """Save a file. 409 with `changed` and the disk's `mtime` when it isn't the version the text
    was made from anymore: nothing is written, and the person decides (frontend/app.js)."""
    target = _resolve_within_root(path)
    encoding = body.encoding if body.encoding in ENCODINGS else "utf-8"
    try:
        body.content.encode(encoding)
    except UnicodeEncodeError as err:
        raise http_error(400, "fs.cantEncode", encoding=ENCODING_NAMES[encoding],
                         char=body.content[err.start:err.end]) from None
    if "mtime" in body.model_fields_set:
        there = _mtime(target)
        if there is not None and there != body.mtime:  # gone: nothing to write over
            return JSONResponse({"detail": t("fs.changedOnDisk"), "changed": True, "mtime": there}, 409)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body.content.replace("\r\n", "\n"), encoding=encoding, newline=_line_break(target))
    except OSError as err:
        return JSONResponse({"detail": t("fs.saveFailed", error=err), "mtime": _mtime(target)}, 400)
    return {"path": path, "saved": True, "mtime": _mtime(target)}


class CreateBody(BaseModel):
    path: str
    type: str = "file"  # "file" | "dir"


@router.post("/create")
def create_entry(body: CreateBody):
    target = _resolve_within_root(body.path)
    if target.exists():
        raise http_error(409, "fs.exists")
    target.parent.mkdir(parents=True, exist_ok=True)
    if body.type == "dir":
        target.mkdir()
    else:
        target.touch()
    return {"path": body.path, "type": body.type, "created": True}


class RenameBody(BaseModel):
    newPath: str


def _only_the_case(src: Path, dst: Path) -> bool:
    """`a.txt` to `A.txt` on a disk that doesn't tell them apart (Windows, macOS): the name that
    "already exists" is the entry itself."""
    if src.parent != dst.parent or src.name == dst.name or src.name.casefold() != dst.name.casefold():
        return False
    try:
        return os.path.samestat(os.lstat(src), os.lstat(dst))
    except OSError:
        return False


@router.post("/rename")
def rename_entry(body: RenameBody, path: str = Query(...)):
    """Rename or move (drag & drop uses this too — a move is a rename to
    another directory)."""
    src = _entry_within_root(path)
    if src == _workspace_root():
        raise http_error(400, "fs.renameRoot")
    if not os.path.lexists(src):  # a broken link is there too
        raise http_error(404, "fs.notFound")
    dst = _entry_within_root(body.newPath)
    # by the text: on Windows a Path compares without the case, and `pasta` to `Pasta` is a rename
    if src.is_dir() and not is_link(src) and (str(dst) == str(src) or src in dst.parents):
        raise http_error(400, "fs.moveIntoItself")
    if os.path.lexists(dst) and not _only_the_case(src, dst):
        raise http_error(409, "fs.destinationExists")
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        src.rename(dst)
    except OSError as err:
        raise http_error(400, "fs.moveFailed", error=err)
    return {"path": body.newPath, "renamed": True}


def open_with_system(target: Path, *, reveal: bool = False) -> None:
    """A file or folder in the system's default app (PDF reader, Word, Explorer). reveal: the
    file manager at the file's folder, with the file selected where that is possible."""
    if os.name == "nt":
        if reveal:
            subprocess.Popen(["explorer", f"/select,{target}"], creationflags=NO_WINDOW)
            return
        os.startfile(target)  # noqa: S606 — the user's own file, their default app
        return
    opener = shutil.which("wslview") or shutil.which("xdg-open") or shutil.which("open")
    if not opener:
        raise http_error(501, "fs.openAt", path=target)
    if reveal and not target.is_dir():
        target = target.parent
    subprocess.Popen([opener, str(target)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=NO_WINDOW)


def open_url(url: str) -> None:
    """A web address in the system's browser."""
    if os.name == "nt":
        os.startfile(url)  # noqa: S606 — the default browser
        return
    opener = shutil.which("wslview") or shutil.which("xdg-open") or shutil.which("open")
    if not opener:
        raise http_error(501, "fs.openAt", path=url)
    subprocess.Popen([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)


class OpenBody(BaseModel):
    path: str
    reveal: bool = False  # the file manager at the file, not the file's program


@router.post("/open-external")
def open_external(body: OpenBody):
    """Open a workspace file with its default app (an exported PDF or .docx) — or, with reveal,
    show it in the file manager."""
    target = _resolve_within_root(body.path)
    if not target.exists():
        raise http_error(404, "fs.fileNotFound")
    open_with_system(target, reveal=body.reveal)
    return {"opened": True}


@router.post("/print-file")
def print_file(body: OpenBody):
    """A PDF, Word or Excel file to the printer by its own program — Windows' "print" verb;
    lp (CUPS) elsewhere. A program without that verb (Edge as the PDF reader) opens the file
    instead, to be printed from there: {"opened": True}."""
    target = _resolve_within_root(body.path)
    if not target.is_file():
        raise http_error(404, "fs.fileNotFound")
    if os.name == "nt":
        try:
            os.startfile(target, "print")  # noqa: S606 — the user's own file, their own program
        except OSError:
            os.startfile(target)  # noqa: S606
            return {"printed": False, "opened": True}
        return {"printed": True}
    lp = shutil.which("lp")
    if not lp:
        raise http_error(501, "fs.noPrinter")
    done = subprocess.run([lp, str(target)], capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
    if done.returncode != 0:
        raise HTTPException(400, (done.stderr or done.stdout).strip() or t("fs.printRefused"))
    return {"printed": True}


def _in_wsl(path: Path) -> tuple[str, str] | None:
    """(distro, path there) of a WSL folder's entry seen from Windows; None anywhere else."""
    return wsl_target(str(path)) if os.name == "nt" else None


def remove_entry(entry: Path) -> None:
    """Delete a file, a folder with what is in it, or a link — the link alone, never what it
    points to (so too for the links inside a folder). OSError when it doesn't go."""
    link = is_link(entry)
    folder = not link and entry.is_dir()
    if (link or folder) and (wsl := _in_wsl(entry)):
        # Windows sees the Linux links but doesn't delete them, nor a folder that has one
        try:
            done = subprocess.run(["wsl.exe", "-d", wsl[0], "-e", "rm", "-rf", "--", wsl[1]], capture_output=True,
                                  text=True, encoding="utf-8", errors="replace", timeout=300, creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            raise OSError(f"rm: {wsl[1]}: the distro took more than 5 minutes") from None
        if done.returncode != 0 or os.path.lexists(entry):
            raise OSError((done.stderr or done.stdout).strip() or f"rm: {wsl[1]}")
    elif folder:
        shutil.rmtree(entry, onexc=_writable_and_again)
    else:
        try:
            entry.unlink()
        except PermissionError:
            _writable_and_again(os.unlink, entry, None)


def _writable_and_again(function, path, _error) -> None:
    """Windows doesn't delete a read-only file (git's objects are): writable, and once more."""
    os.chmod(path, stat.S_IWRITE)
    function(path)


@router.delete("/file")
def delete_entry(path: str = Query(...)):
    target = _entry_within_root(path)
    if target == _workspace_root():
        raise http_error(400, "fs.deleteRoot")
    if not os.path.lexists(target):
        raise http_error(404, "fs.notFound")
    try:
        remove_entry(target)
    except OSError as err:
        raise http_error(400, "fs.deleteFailed", error=err) from None
    return {"path": path, "deleted": True}


MAX_SEARCH_RESULTS = 500
MAX_SEARCH_RESULTS_PER_FILE = 50
SNIPPET_RADIUS = 80


def _iter_workspace_files(root: Path):
    """Every file of the project, once: a link is skipped (_listed says why)."""
    stack = [root]
    while stack:
        for entry, kind in _listed(stack.pop()):
            if kind == "dir":
                stack.append(Path(entry.path))
            elif kind == "file" and entry.is_file():
                yield Path(entry.path)


def _snippet(line: str, start: int, end: int) -> tuple[str, int, int]:
    """Trim a long line to a window around the match; returns (text, start, end)
    with the offsets adjusted to the trimmed text."""
    begin = max(0, start - SNIPPET_RADIUS)
    finish = min(len(line), end + SNIPPET_RADIUS)
    return line[begin:finish], start - begin, end - begin


@router.get("/search")
def search_workspace(
    q: str = Query(..., min_length=1),
    case: bool = Query(False),
    regex: bool = Query(False),
    ignored: bool = Query(False),
):
    """Search file contents across the workspace. Returns one entry per match
    (path, 1-based line/col, and a snippet with match offsets), capped so a
    broad query can't melt the browser. What git ignores (.gitignore: a build, a
    virtualenv) stays out, as in VS Code — `ignored` brings it in; `skipped` says how
    many files stayed out."""
    root = _workspace_root()
    left_out = None if ignored else _git_ignored()
    pattern = q if regex else re.escape(q)
    try:
        rx = re.compile(pattern, 0 if case else re.IGNORECASE)
    except re.error as err:
        raise http_error(400, "fs.badRegex", error=err)

    results = []
    truncated = False
    skipped = 0
    max_bytes = _max_read_bytes()
    for path in _iter_workspace_files(root):
        if left_out:
            rel = path.relative_to(root).as_posix()
            if rel in left_out[0] or rel.startswith(left_out[1]):
                skipped += 1
                continue
        try:
            if path.stat().st_size > max_bytes:
                continue
            content = searchable(path.read_bytes())
        except OSError:
            continue
        if content is None:  # not a text file
            continue
        rel = path.relative_to(root).as_posix()
        per_file = 0
        for lineno, line in enumerate(content.splitlines(), 1):
            for match in rx.finditer(line):
                text, start, end = _snippet(line, match.start(), match.end())
                results.append({
                    "path": rel,
                    "line": lineno,
                    "col": match.start() + 1,
                    "text": text,
                    "start": start,
                    "end": end,
                })
                per_file += 1
                if per_file >= MAX_SEARCH_RESULTS_PER_FILE or len(results) >= MAX_SEARCH_RESULTS:
                    break
            if per_file >= MAX_SEARCH_RESULTS_PER_FILE or len(results) >= MAX_SEARCH_RESULTS:
                break
        if len(results) >= MAX_SEARCH_RESULTS:
            truncated = True
            break
    return {"results": results, "truncated": truncated, "skipped": skipped}


def _git_ignored() -> tuple[set[str], tuple[str, ...]] | None:
    """What git ignores in the workspace: its files, and its folders whole ("build/"). None
    outside a repository, or without git."""
    from routers.git import _run_git  # here: the git router imports this module
    try:
        code, out, _ = _run_git("ls-files", "--others", "--ignored", "--exclude-standard", "--directory", "-z")
    except HTTPException:
        return None
    if code != 0:
        return None
    names = [name for name in out.split("\0") if name]
    return {n for n in names if not n.endswith("/")}, tuple(n for n in names if n.endswith("/"))


class CheckSyntaxBody(BaseModel):
    code: str
    language: str = "python"


@router.post("/lint")
def lint(body: CheckSyntaxBody):
    """Inline diagnostics for the editor. Python: ruff (syntax + pyflakes' rules) — without
    it, a syntax error via ast, then pyflakes. YAML: PyYAML parse errors.
    JavaScript, CSS and JSON lint client-side (frontend/components/editor/linters.js)."""
    if body.language == "yaml":
        return {"diagnostics": _lint_yaml(body.code)}
    if body.language == "sql":
        return {"diagnostics": _lint_sql(body.code)}
    if body.language != "python":
        return {"diagnostics": []}
    # ruff when it is there (the exe brings it): syntax errors and pyflakes' rules, faster
    found = ruff_tools.lint(body.code)
    if found is not None:
        return {"diagnostics": found}
    try:
        ast.parse(body.code)
    except SyntaxError as err:
        return {"diagnostics": [{
            "line": err.lineno or 1,
            "col": err.offset or 1,
            "message": err.msg or "erro de sintaxe",
            "severity": "error",
        }]}

    diagnostics = []
    try:
        from pyflakes.api import check as pyflakes_check
        from pyflakes.reporter import Reporter

        class _Collector:
            def write(self, _text):  # pyflakes Reporter writes streams; we
                pass                 # collect via unexpectedError/flake below

        class _Report(Reporter):
            def __init__(self):
                super().__init__(_Collector(), _Collector())

            def flake(self, message):
                diagnostics.append({
                    "line": message.lineno,
                    "col": (message.col or 0) + 1,
                    "message": message.message % message.message_args,
                    "severity": "warning",
                })

        pyflakes_check(body.code, "editor.py", _Report())
    except ImportError:
        pass  # no pyflakes: just the syntax check above
    return {"diagnostics": diagnostics}


@router.post("/symbols")
def list_symbols(body: CheckSyntaxBody):
    """The declarations of a file (classes, functions, headings, keys…) for Go to symbol."""
    return {"symbols": symbols_module.symbols(body.code, body.language)}


class FormatBody(BaseModel):
    code: str
    language: str = "sql"


@router.post("/format")
def format_code(body: FormatBody):
    """Reformat a whole document. Python via ruff format, SQL via sqlparse (reindented,
    keywords in the configured case), JSON via json.dumps. Other languages: 400."""
    if body.language == "python":
        try:
            return {"formatted": ruff_tools.format_code(body.code)}
        except ruff_tools.RuffError as err:
            raise http_error(400, "fs.badPython", error=err)
    if body.language == "sql":
        import sqlparse
        cfg = load_config()
        kwargs = {
            "use_space_around_operators": True,
            "strip_whitespace": True,
        }
        case = cfg.get("sqlKeywordCase") or "upper"
        if case != "preserve":
            kwargs["keyword_case"] = case
        if (cfg.get("sqlFormatStyle") or "aligned") == "aligned":
            # The "river" style: keywords aligned on the right
            # (SELECT / FROM / WHERE end on the same column).
            kwargs["reindent_aligned"] = True
        else:
            kwargs["reindent"] = True
            kwargs["indent_width"] = int(cfg.get("sqlIndentWidth") or 4)
        formatted = sqlparse.format(body.code, **kwargs)
        return {"formatted": formatted.strip("\n") + "\n"}
    if body.language == "application/json":
        try:
            data = json.loads(body.code)
        except ValueError as err:
            raise http_error(400, "fs.badJson", error=err)
        return {"formatted": json.dumps(data, indent=2, ensure_ascii=False) + "\n"}
    raise http_error(400, "fs.noFormatter", language=body.language)


def _lint_sql(code: str) -> list[dict]:
    """Tokenize with sqlparse and flag Error tokens (unterminated strings and
    the like) plus unbalanced parentheses. sqlparse is non-validating, so this
    is a sanity pass, not a full SQL parser."""
    import sqlparse
    from sqlparse import tokens as T

    diagnostics = []
    line, col = 1, 1
    open_parens = []  # positions of the '(' still open
    for statement in sqlparse.parse(code):
        for tok in statement.flatten():
            if tok.ttype in T.Error:
                diagnostics.append({
                    "line": line, "col": col,
                    "message": f"Token inválido {tok.value[:20]!r} — aspas não fechadas?",
                    "severity": "error",
                })
            elif tok.ttype in T.Punctuation:
                if tok.value == "(":
                    open_parens.append((line, col))
                elif tok.value == ")":
                    if open_parens:
                        open_parens.pop()
                    else:
                        diagnostics.append({
                            "line": line, "col": col,
                            "message": "Parêntese fechado sem par.",
                            "severity": "error",
                        })
            # move the position past the token's text
            newlines = tok.value.count("\n")
            if newlines:
                line += newlines
                col = len(tok.value.rsplit("\n", 1)[-1]) + 1
            else:
                col += len(tok.value)
    for pline, pcol in open_parens:
        diagnostics.append({
            "line": pline, "col": pcol,
            "message": "Parêntese aberto sem fechamento.",
            "severity": "error",
        })
    return diagnostics


def _lint_yaml(code: str) -> list[dict]:
    """Parse errors from PyYAML (parsers stop at the first problem, so at
    most one diagnostic). Multi-document files are supported."""
    try:
        import yaml
    except ImportError:
        return []
    try:
        list(yaml.safe_load_all(code))
        return []
    except yaml.YAMLError as err:
        mark = getattr(err, "problem_mark", None)
        message = getattr(err, "problem", None) or str(err)
        context = getattr(err, "context", None)
        if context:
            message = f"{context} — {message}"
        return [{
            "line": mark.line + 1 if mark else 1,
            "col": mark.column + 1 if mark else 1,
            "message": message,
            "severity": "error",
        }]
