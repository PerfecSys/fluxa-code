"""Git integration for the open workspace.

Commands run with `git -C <root>` on native workspaces; on a WSL workspace
(Windows build) they run INSIDE the distro via wsl.exe, like the terminal and
run_command — a Windows git.exe on a \\\\wsl.localhost path would be slow and
disagree about line endings/permissions.
"""

import hashlib
import os
import re
import subprocess
import threading
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from routers.fs import (_entry_within_root, _resolve_within_root, _workspace_root, decode_text, is_link,
                        remove_entry)
from wsl_utils import NO_WINDOW, wsl_target
from i18n import http_error, t

router = APIRouter(prefix="/git", tags=["git"])

GIT_TIMEOUT = 30
# fetch/pull/push talk to the network; give them room without letting a dead
# remote hold the git lock forever.
NETWORK_TIMEOUT = 120

# A clone of a big repository downloads for a while.
CLONE_TIMEOUT = 600

# Never let a remote operation sit waiting for credentials the browser can't
# type: fail fast and surface the error in the panel instead. Nor for an editor:
# a merge/pull/continue takes the message git prepared (GIT_EDITOR=true).
_GIT_ENV = {
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_SSH_COMMAND": "ssh -oBatchMode=yes",
    "GIT_EDITOR": "true",
}

# Serialize every git invocation: a `git status` triggered by a UI refresh
# grabs .git/index.lock (opportunistic index refresh) and makes a concurrent
# `git commit` fail with "Unable to create index.lock". The
# --no-optional-locks flag reduces that, the lock removes it entirely.
_GIT_LOCK = threading.Lock()


def _run_git(*args: str, timeout: int = GIT_TIMEOUT, cwd: Path | None = None) -> tuple[int, str, str]:
    """Run git in the workspace — or in `cwd` (a clone has no workspace yet)."""
    root = cwd if cwd is not None else _workspace_root()
    wsl = wsl_target(str(root))
    env = None
    if wsl:
        distro, linux_path = wsl
        # Env vars set on wsl.exe don't cross into the distro; `env` does.
        pairs = [f"{k}={v}" for k, v in _GIT_ENV.items()]
        cmd = ["wsl.exe", "-d", distro, "--cd", linux_path, "-e", "env", *pairs,
               "git", "--no-optional-locks", *args]
    else:
        cmd = ["git", "--no-optional-locks", "-C", str(root), *args]
        env = {**os.environ, **_GIT_ENV}
    try:
        with _GIT_LOCK:
            proc = subprocess.run(cmd, capture_output=True, timeout=timeout, env=env,
                                  creationflags=NO_WINDOW)
    except FileNotFoundError:
        raise http_error(400, "git.missing")
    except subprocess.TimeoutExpired:
        raise http_error(408, "git.timeout")
    return (
        proc.returncode,
        proc.stdout.decode(errors="replace"),
        proc.stderr.decode(errors="replace"),
    )


# Porcelain pairs of an unmerged path (git status --porcelain, "unmerged" table).
CONFLICT_CODES = {"DD", "AU", "UD", "UA", "DU", "AA", "UU"}

# The pseudo-ref git keeps while an operation waits for the user (conflicts to
# resolve, or a `--continue`), and the operation's name for the panel.
_OPERATIONS = (("MERGE_HEAD", "merge"), ("REBASE_HEAD", "rebase"),
               ("CHERRY_PICK_HEAD", "cherry-pick"), ("REVERT_HEAD", "revert"))

_HASH_RE = re.compile(r"^[0-9a-f]{4,40}$")

# One record per commit: fields split by US (0x1f), records by RS (0x1e) — a
# subject may hold any printable character, these two it can't.
_LOG_FORMAT = "%H%x1f%h%x1f%an%x1f%aI%x1f%D%x1f%s%x1e"


def _ensure_inside_root(path: str) -> None:
    """Reuse the fs traversal guard so git endpoints can't touch paths
    outside the workspace."""
    _resolve_within_root(path)


def _operation() -> tuple[str | None, str | None]:
    """(operation, what it brings in) — ("merge", "feat") while a merge of
    feat waits; (None, None) when nothing is in progress."""
    for ref, name in _OPERATIONS:
        code, _, _ = _run_git("rev-parse", "-q", "--verify", ref)
        if code != 0:
            continue
        head = None
        code, out, _ = _run_git("for-each-ref", "--points-at", ref, "--format=%(refname:short)",
                                "refs/heads", "refs/remotes")
        if code == 0:
            head = next((line for line in out.splitlines() if line.strip()), None)
        if not head:
            code, out, _ = _run_git("rev-parse", "--short", ref)
            head = out.strip() if code == 0 else None
        return name, head
    return None, None


def _conflicted_paths() -> list[str]:
    code, out, _ = _run_git("diff", "--name-only", "--diff-filter=U", "-z")
    return _split_nul(out) if code == 0 else []


def _stamp() -> str | None:
    """What git sees in the workspace, hashed, in one process: the commit and the branch, how far
    it is from its upstream, the stashes, and each file that changed or is staged. None: no
    repository here."""
    code, out, _ = _run_git("status", "--porcelain=v2", "--branch", "--show-stash", "-z")
    return hashlib.md5(out.encode()).hexdigest() if code == 0 else None


@router.get("/stamp")
def stamp():
    """Polled by the editor: another stamp than the last status' one, and git changed outside it
    (a terminal, an assistant, another program)."""
    return {"stamp": _stamp()}


@router.get("/status")
def status():
    stamped = _stamp()  # before the rest: what changes meanwhile shows up in the next poll
    # -z: each name as it is, NUL-terminated (without it, accents and quotes come escaped)
    code, out, err = _run_git("status", "--porcelain", "-b", "-z")
    if code != 0:
        # 128 + "not a git repository" is the normal "no repo here" case.
        if "not a git repository" in err.lower():
            return {"isRepo": False, "branch": None, "files": [], "stamp": None}
        raise HTTPException(400, err.strip() or t("git.failed", command="git status"))

    branch = None
    upstream = None
    detached = False
    ahead = behind = 0
    files = []
    entries = iter(_split_nul(out))
    for line in entries:
        if line.startswith("## "):
            # "## main...origin/main [ahead 1, behind 2]" | "## No commits yet on main"
            head = line[3:]
            if head.startswith("No commits yet on "):
                branch = head.removeprefix("No commits yet on ")
            elif head.startswith("HEAD (no branch)"):
                detached = True
            else:
                branch = head.split("...")[0].split(" ")[0]
                _, _, tracking = head.partition("...")
                if tracking:
                    upstream = tracking.split(" [")[0]
                    counts = re.search(r"\[([^\]]+)\]", tracking)
                    if counts:
                        for part in counts.group(1).split(","):
                            part = part.strip()
                            if part.startswith("ahead "):
                                ahead = int(part.removeprefix("ahead "))
                            elif part.startswith("behind "):
                                behind = int(part.removeprefix("behind "))
            continue
        if len(line) < 4:
            continue
        x, y, path = line[0], line[1], line[3:]
        if x in "RC" or y in "RC":  # renamed or copied: the next entry is where it came from
            next(entries, None)
        files.append({"path": path, "x": x, "y": y})

    code, remotes, _ = _run_git("remote")
    has_remote = code == 0 and bool(remotes.strip())
    code, stashes, _ = _run_git("stash", "list")
    operation, operation_head = _operation()
    conflicts = [f["path"] for f in files if f["x"] + f["y"] in CONFLICT_CODES]
    return {
        "isRepo": True, "branch": branch, "detached": detached, "files": files,
        "upstream": upstream, "ahead": ahead, "behind": behind,
        "hasRemote": has_remote,
        "conflicts": bool(conflicts),
        "conflictPaths": conflicts,
        # "merge" | "rebase" | "cherry-pick" | "revert" while one waits for the user
        "operation": operation,
        "operationHead": operation_head,
        "stashes": len(stashes.splitlines()) if code == 0 else 0,
        "stamp": stamped,
    }


@router.get("/diff")
def diff(path: str = Query(...), staged: bool = Query(False)):
    """Unified diff of one file. Untracked files come back as {isNew, content}
    so the frontend renders them as an all-added diff. A link is its own (git keeps where it
    points to), wherever that is."""
    _entry_within_root(path)
    code, out, _ = _run_git("status", "--porcelain", "--", path)
    if code == 0 and out.startswith("??"):
        entry = _entry_within_root(path)
        try:
            # what git keeps of a link is where it points to
            content = os.readlink(entry) if is_link(entry) else decode_text(_resolve_within_root(path).read_bytes())[0]
        except OSError:
            content = None
        return {"isNew": True, "content": content if content is not None else t("git.unreadable")}
    args = ["diff", "--no-color"]
    if staged:
        args.append("--cached")
    else:
        args.append("HEAD")
    code, out, err = _run_git(*args, "--", path)
    if code not in (0, 1):
        raise HTTPException(400, err.strip() or t("git.failed", command="git diff"))
    return {"isNew": False, "diff": out}


class PathsBody(BaseModel):
    paths: list[str]


@router.post("/stage")
def stage(body: PathsBody):
    for p in body.paths:
        _ensure_inside_root(p)
    code, _, err = _run_git("add", "--", *body.paths)
    if code != 0:
        raise HTTPException(400, err.strip() or t("git.failed", command="git add"))
    return {"ok": True}


@router.post("/unstage")
def unstage(body: PathsBody):
    for p in body.paths:
        _ensure_inside_root(p)
    code, _, err = _run_git("reset", "HEAD", "--", *body.paths)
    # `git reset` on a repo without commits exits 128; try the initial-commit form.
    if code != 0:
        code, _, err = _run_git("rm", "--cached", "-r", "--", *body.paths)
    if code != 0:
        raise HTTPException(400, err.strip() or t("git.failed", command="git reset"))
    return {"ok": True}


@router.post("/discard")
def discard(body: PathsBody):
    """Restore files to HEAD (tracked) or delete them (untracked) — a link, never what it points to."""
    for p in body.paths:
        _entry_within_root(p)
    tracked = []
    for p in body.paths:
        code, out, _ = _run_git("status", "--porcelain", "--", p)
        if code == 0 and out.startswith("??"):
            entry = _entry_within_root(p)
            if is_link(entry) or entry.is_file():
                try:
                    remove_entry(entry)
                except OSError as err:
                    raise http_error(400, "fs.deleteFailed", error=err) from None
        else:
            tracked.append(p)
    if tracked:
        code, _, err = _run_git("checkout", "HEAD", "--", *tracked)
        if code != 0:
            raise HTTPException(400, err.strip() or t("git.failed", command="git checkout"))
    return {"ok": True}


class CommitBody(BaseModel):
    message: str
    amend: bool = False


@router.post("/commit")
def commit(body: CommitBody):
    message = body.message.strip()
    if not message:
        raise http_error(400, "git.emptyMessage")
    # --amend with nothing staged only rewrites the message; git allows it.
    args = ["commit", "--amend", "-m", message] if body.amend else ["commit", "-m", message]
    code, out, err = _run_git(*args)
    if code != 0:
        raise HTTPException(400, (err + out).strip() or t("git.failed", command="git commit"))
    return {"ok": True, "output": out.strip()}


@router.post("/fetch")
def fetch():
    code, _, err = _run_git("fetch", "--prune", timeout=NETWORK_TIMEOUT)
    if code != 0:
        raise HTTPException(400, err.strip() or t("git.failed", command="git fetch"))
    return {"ok": True}


class PullBody(BaseModel):
    merge: bool = False


def _after_merge(code: int, out: str, err: str, command: str) -> dict:
    """What a merge-like command left: done, or conflicts for the user to
    resolve (200 with conflicts=true — the panel opens them), else the error."""
    if code == 0:
        return {"ok": True, "conflicts": False, "output": out.strip()}
    conflicts = _conflicted_paths()
    if conflicts:
        return {"ok": False, "conflicts": True, "paths": conflicts, "output": (out + err).strip()}
    raise HTTPException(400, (err + out).strip() or t("git.failed", command=command))


@router.post("/pull")
def pull(body: PullBody | None = None):
    """Fast-forward by default; a divergent branch comes back as 409 so the
    panel can offer a pull that merges (merge=true), whose conflicts the
    editor then resolves."""
    merge = bool(body and body.merge)
    args = ["pull", "--no-rebase", "--no-edit"] if merge else ["pull", "--ff-only"]
    code, out, err = _run_git(*args, timeout=NETWORK_TIMEOUT)
    if merge:
        return _after_merge(code, out, err, "git pull")
    if code != 0:
        msg = (err + out).strip()
        if "fast-forward" in msg.lower() or "divergent" in msg.lower():
            raise http_error(409, "git.diverged")
        raise HTTPException(400, msg or t("git.failed", command="git pull"))
    return {"ok": True, "conflicts": False, "output": out.strip()}


@router.post("/push")
def push():
    code, out, err = _run_git("push", timeout=NETWORK_TIMEOUT)
    if code != 0 and "no upstream" in err.lower():
        # First push of this branch: create the upstream on origin.
        code, out, err = _run_git("push", "-u", "origin", "HEAD", timeout=NETWORK_TIMEOUT)
    if code != 0:
        raise HTTPException(400, (err + out).strip() or t("git.failed", command="git push"))
    # git push reports the summary on stderr.
    return {"ok": True, "output": (err or out).strip()}


@router.post("/init")
def init():
    code, _, err = _run_git("init")
    if code != 0:
        raise HTTPException(400, err.strip() or t("git.failed", command="git init"))
    return {"ok": True}


def _no_commits(err: str) -> bool:
    low = err.lower()
    return ("does not have any commits yet" in low or "bad default revision" in low
            or "unknown revision" in low)


@router.get("/log")
def log(skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=500)):
    """A page of the history, newest first. One commit past the page tells
    whether there is more."""
    code, out, err = _run_git("log", f"--format={_LOG_FORMAT}", f"--skip={skip}",
                              f"--max-count={limit + 1}")
    if code != 0:
        if _no_commits(err):
            return {"commits": [], "hasMore": False}
        raise HTTPException(400, err.strip() or t("git.failed", command="git log"))
    commits = []
    for record in out.split("\x1e"):
        fields = record.strip("\n").split("\x1f")
        if len(fields) < 6:
            continue
        full, short, author, date, refs, subject = fields[:6]
        commits.append({"hash": full, "short": short, "author": author, "date": date,
                        "subject": subject, "refs": refs})
    return {"commits": commits[:limit], "hasMore": len(commits) > limit}


def _check_hash(hash: str) -> None:
    if not _HASH_RE.match(hash):
        raise http_error(400, "git.badHash")


def _split_nul(out: str) -> list[str]:
    parts = out.split("\0")
    if parts and parts[-1] == "":
        parts.pop()
    return parts


@router.get("/show")
def show(hash: str = Query(...)):
    """One commit: its message and the files it touched, with +/- counts."""
    _check_hash(hash)
    fmt = "%H%x1f%h%x1f%an%x1f%aI%x1f%s%x1f%b"
    code, out, err = _run_git("show", "-s", f"--format={fmt}", hash)
    if code != 0:
        raise HTTPException(400, err.strip() or t("git.failed", command="git show"))
    fields = out.rstrip("\n").split("\x1f")
    if len(fields) < 6:
        raise HTTPException(400, t("git.failed", command="git show"))
    full, short, author, date, subject, body = fields[0], fields[1], fields[2], fields[3], fields[4], "\x1f".join(fields[5:])

    # -z: "A\0path\0" per file, renames/copies "R100\0old\0new\0".
    code, out, err = _run_git("show", "--no-color", "--format=", "--name-status", "-M", "--root", "-z", hash)
    if code != 0:
        raise HTTPException(400, err.strip() or t("git.failed", command="git show"))
    files = []
    tokens = _split_nul(out)
    i = 0
    while i < len(tokens):
        status = tokens[i]
        letter = status[:1]
        if letter in ("R", "C") and i + 2 < len(tokens):
            files.append({"path": tokens[i + 2], "status": letter, "from": tokens[i + 1],
                          "additions": None, "deletions": None})
            i += 3
        elif i + 1 < len(tokens):
            files.append({"path": tokens[i + 1], "status": letter, "additions": None, "deletions": None})
            i += 2
        else:
            break

    # -z numstat: "adds\tdels\tpath\0"; for a rename "adds\tdels\t\0old\0new\0"; "-" is binary.
    code, out, _ = _run_git("show", "--no-color", "--format=", "--numstat", "-M", "--root", "-z", hash)
    counts = {}
    if code == 0:
        tokens = _split_nul(out)
        i = 0
        while i < len(tokens):
            adds, _, rest = tokens[i].partition("\t")
            dels, _, path = rest.partition("\t")
            if path == "" and i + 2 < len(tokens):
                path = tokens[i + 2]
                i += 3
            else:
                i += 1
            counts[path] = (int(adds) if adds.isdigit() else None, int(dels) if dels.isdigit() else None)
    for f in files:
        if f["path"] in counts:
            f["additions"], f["deletions"] = counts[f["path"]]

    return {"hash": full, "short": short, "author": author, "date": date,
            "subject": subject, "body": body.strip("\n"), "files": files}


@router.get("/show-diff")
def show_diff(hash: str = Query(...), path: str = Query(...)):
    """The unified diff one commit made to one file."""
    _check_hash(hash)
    _ensure_inside_root(path)
    code, out, err = _run_git("show", "--no-color", "--format=", "-M", "--root", hash, "--", path)
    if code != 0:
        raise HTTPException(400, err.strip() or t("git.failed", command="git show"))
    return {"diff": out}


def _parse_track(track: str) -> tuple[int, int]:
    ahead = behind = 0
    for part in track.strip("[]").split(","):
        part = part.strip()
        if part.startswith("ahead "):
            ahead = int(part.removeprefix("ahead "))
        elif part.startswith("behind "):
            behind = int(part.removeprefix("behind "))
    return ahead, behind


@router.get("/branches")
def branches():
    # for-each-ref writes %xx (two hex digits) for a raw byte, unlike log's %x1f.
    fmt = "%(refname)%1f%(upstream:short)%1f%(upstream:track)%1f%(HEAD)"
    code, out, err = _run_git("for-each-ref", f"--format={fmt}", "refs/heads", "refs/remotes")
    if code != 0:
        raise HTTPException(400, err.strip() or t("git.failed", command="git for-each-ref"))
    local, remote = [], []
    current = None
    for line in out.splitlines():
        fields = line.split("\x1f")
        if len(fields) < 4:
            continue
        ref, upstream, track, head = fields[:4]
        if ref.startswith("refs/heads/"):
            name = ref.removeprefix("refs/heads/")
            ahead, behind = _parse_track(track)
            is_current = head.strip() == "*"
            if is_current:
                current = name
            local.append({"name": name, "upstream": upstream or None, "ahead": ahead,
                          "behind": behind, "current": is_current})
        elif ref.startswith("refs/remotes/"):
            name = ref.removeprefix("refs/remotes/")
            if not name.endswith("/HEAD"):
                remote.append(name)
    # An unborn branch (no commits yet) has no ref but HEAD still names it.
    code, out, _ = _run_git("symbolic-ref", "--short", "-q", "HEAD")
    detached = code != 0
    if current is None and not detached:
        current = out.strip() or None
    return {"current": None if detached else current, "detached": detached,
            "local": local, "remote": remote}


def _check_branch_name(name: str) -> None:
    code, _, _ = _run_git("check-ref-format", "--branch", name)
    if code != 0 or name.startswith("-"):
        raise http_error(400, "git.badBranch")


class CheckoutBody(BaseModel):
    branch: str


@router.post("/checkout")
def checkout(body: CheckoutBody):
    """Switch to a branch. A remote branch ("origin/x") becomes a local "x"
    tracking it; a bare name that only the remote has is git's own DWIM."""
    name = body.branch.strip()
    _check_branch_name(name)
    code, _, _ = _run_git("rev-parse", "--verify", "-q", f"refs/remotes/{name}")
    is_remote = code == 0
    code, _, _ = _run_git("rev-parse", "--verify", "-q", f"refs/heads/{name}")
    is_local = code == 0
    if is_remote and not is_local:
        local = name.split("/", 1)[1] if "/" in name else name
        code, _, _ = _run_git("rev-parse", "--verify", "-q", f"refs/heads/{local}")
        if code == 0:
            code, out, err = _run_git("checkout", local, "--")
        else:
            code, out, err = _run_git("checkout", "-b", local, "--track", name)
    else:
        code, out, err = _run_git("checkout", name, "--")
    if code != 0:
        raise HTTPException(400, (err + out).strip() or t("git.failed", command="git checkout"))
    # git checkout reports "Switched to branch" on stderr.
    return {"ok": True, "output": (err or out).strip()}


class BranchBody(BaseModel):
    name: str
    checkout: bool = True


@router.post("/branch")
def branch(body: BranchBody):
    name = body.name.strip()
    _check_branch_name(name)
    args = ["checkout", "-b", name] if body.checkout else ["branch", name]
    code, out, err = _run_git(*args)
    if code != 0:
        raise HTTPException(400, (err + out).strip() or t("git.failed", command="git branch"))
    return {"ok": True, "output": (err or out).strip()}


class StashBody(BaseModel):
    message: str | None = None


@router.post("/stash")
def stash(body: StashBody | None = None):
    args = ["stash", "push", "-u"]
    message = (body.message or "").strip() if body else ""
    if message:
        args += ["-m", message]
    code, out, err = _run_git(*args)
    if code != 0:
        raise HTTPException(400, (err + out).strip() or t("git.failed", command="git stash"))
    return {"ok": True, "output": out.strip()}


@router.post("/stash-pop")
def stash_pop():
    """A conflict comes back as 400 with git's message; git keeps the stash."""
    code, out, err = _run_git("stash", "pop")
    if code != 0:
        raise HTTPException(400, (err + out).strip() or t("git.failed", command="git stash pop"))
    return {"ok": True, "output": out.strip()}


class MergeBody(BaseModel):
    branch: str


@router.post("/merge")
def merge(body: MergeBody):
    """Merge a branch into the current one. Conflicts are not an error: the
    response lists them and the editor resolves them file by file."""
    name = body.branch.strip()
    _check_branch_name(name)
    code, out, err = _run_git("merge", "--no-edit", name)
    return _after_merge(code, out, err, "git merge")


def _current_operation() -> str:
    operation, _ = _operation()
    if not operation:
        raise http_error(400, "git.noOperation")
    return operation


@router.post("/operation-abort")
def operation_abort():
    """Undo the merge/rebase/cherry-pick/revert in progress: the tree goes
    back to how it was before it started."""
    operation = _current_operation()
    code, out, err = _run_git(operation, "--abort")
    if code != 0:
        raise HTTPException(400, (err + out).strip() or t("git.failed", command=f"git {operation} --abort"))
    return {"ok": True, "operation": operation}


@router.post("/operation-continue")
def operation_continue():
    """Finish the operation in progress once every conflict is resolved and
    staged (git refuses while unmerged paths remain)."""
    operation = _current_operation()
    if _conflicted_paths():
        raise http_error(400, "git.unresolved")
    code, out, err = _run_git(operation, "--continue")
    if code != 0:
        raise HTTPException(400, (err + out).strip() or t("git.failed", command=f"git {operation} --continue"))
    return {"ok": True, "operation": operation, "output": out.strip()}


_BLAME_HEADER = re.compile(r"^([0-9a-f]{40}) \d+ \d+(?: \d+)?$")
_BLAME_KEYS = {"author", "author-mail", "author-time", "summary"}
UNCOMMITTED = "0" * 40


@router.get("/blame")
def blame(path: str = Query(...)):
    """Who last changed each line of a file, as it is on disk: the commits
    once each, and one hash per line."""
    _ensure_inside_root(path)
    code, out, err = _run_git("blame", "--porcelain", "--", path)
    if code != 0:
        raise HTTPException(400, err.strip() or t("git.failed", command="git blame"))
    commits: dict[str, dict] = {}
    lines: list[str] = []
    current = None
    for line in out.split("\n"):
        if line.startswith("\t"):
            if current is not None:
                lines.append(current)
            continue
        match = _BLAME_HEADER.match(line)
        if match:
            current = match.group(1)
            commits.setdefault(current, {"short": current[:7], "uncommitted": current == UNCOMMITTED})
            continue
        key, _, value = line.partition(" ")
        if current is not None and key in _BLAME_KEYS:
            info = commits[current]
            if key == "author-time":
                info["time"] = int(value) if value.isdigit() else None
            elif key == "author-mail":
                info["email"] = value.strip("<>")
            else:
                info[key] = value
    return {"commits": commits, "lines": lines}


class CloneBody(BaseModel):
    url: str
    parent: str
    name: str | None = None


def repo_name(url: str) -> str:
    """The folder `git clone` would create: the last segment of the URL
    without .git — git@host:user/repo.git → repo."""
    tail = url.strip().rstrip("/\\")
    tail = re.split(r"[/\\:]", tail)[-1]
    if tail.endswith(".git"):
        tail = tail[:-4]
    return tail


@router.post("/clone")
def clone(body: CloneBody):
    """Clone a repository into a new folder under `parent`; the frontend then
    opens that folder. No workspace is needed (this is how one starts)."""
    import vault

    if fixed := vault.fixed_workspace():  # a clone is another folder to open
        raise http_error(403, "vault.folderFixed", path=fixed)
    url = body.url.strip()
    if not url or url.startswith("-"):
        raise http_error(400, "git.badUrl")
    parent = Path(body.parent.strip()).expanduser()
    if not body.parent.strip() or not parent.is_dir():
        raise http_error(400, "config.folderMissing", path=body.parent)
    name = (body.name or "").strip() or repo_name(url)
    if not name or name in (".", "..") or re.search(r"[/\\]", name) or name.startswith("-"):
        raise http_error(400, "git.badFolderName")
    target = parent / name
    if target.exists():
        raise http_error(400, "git.folderExists", path=target.as_posix())
    code, out, err = _run_git("clone", "--", url, name, cwd=parent, timeout=CLONE_TIMEOUT)
    if code != 0:
        raise HTTPException(400, (err + out).strip() or t("git.failed", command="git clone"))
    return {"ok": True, "path": target.as_posix()}
