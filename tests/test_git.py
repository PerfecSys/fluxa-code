"""The Git panel's backend (backend/routers/git.py) against a real git in a temporary
repository: history, one commit's files and diff, branches, stash, amend and the
conflict flag in the status."""

import os
import shutil
import subprocess

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import config_store
from routers import fs, git


@pytest.fixture
def repo(tmp_path, monkeypatch):
    # No global/system config and no hooks: the test's git is the test's alone.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setattr(config_store, "CONFIG_PATH", tmp_path / "config.json")
    monkeypatch.setattr(config_store, "_pinned_root", None)
    root = tmp_path / "ws"
    root.mkdir()
    config_store.save_config({"workspaceRoot": str(root), "language": "pt-BR"})
    app = FastAPI()
    app.include_router(fs.router, prefix="/api")
    app.include_router(git.router, prefix="/api")

    def run(*args):
        return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout

    run("init", "-q", "-b", "main")
    run("config", "user.email", "t@example.com")
    run("config", "user.name", "Teste")
    run("config", "core.hooksPath", str(tmp_path / "no-hooks"))
    return TestClient(app), root, run


def commit(root, run, name, content, message):
    (root / name).write_text(content, encoding="utf-8", newline="\n")  # LF on Windows too
    run("add", "--", name)
    run("commit", "-q", "-m", message)


def test_log_of_an_empty_repo_is_empty_not_an_error(repo):
    client, root, run = repo
    assert client.get("/api/git/log").json() == {"commits": [], "hasMore": False}
    assert client.get("/api/git/branches").json()["current"] == "main"


def test_log_lists_commits_newest_first(repo):
    client, root, run = repo
    commit(root, run, "a.txt", "a\n", "primeiro")
    commit(root, run, "a.txt", "a2\n", "segundo")
    data = client.get("/api/git/log", params={"skip": 0, "limit": 50}).json()
    assert data["hasMore"] is False
    assert [c["subject"] for c in data["commits"]] == ["segundo", "primeiro"]
    top = data["commits"][0]
    assert top["author"] == "Teste" and top["refs"] == "HEAD -> main"
    assert len(top["hash"]) == 40 and top["hash"].startswith(top["short"])
    assert top["date"].startswith("20") and "T" in top["date"]
    # one page at a time
    page = client.get("/api/git/log", params={"limit": 1}).json()
    assert page["hasMore"] is True and len(page["commits"]) == 1


def test_show_lists_the_files_with_their_counts_and_the_diff_of_one(repo):
    client, root, run = repo
    commit(root, run, "a.txt", "a\n", "primeiro")
    (root / "a.txt").write_text("a2\nmais\n", encoding="utf-8", newline="\n")
    (root / "novo.txt").write_text("novo\n", encoding="utf-8", newline="\n")
    run("add", ".")
    run("commit", "-q", "-m", "segundo\n\ncom um corpo")
    head = client.get("/api/git/log").json()["commits"][0]["hash"]
    data = client.get("/api/git/show", params={"hash": head}).json()
    assert data["subject"] == "segundo" and data["body"] == "com um corpo"
    files = {f["path"]: f for f in data["files"]}
    assert files["a.txt"]["status"] == "M" and (files["a.txt"]["additions"], files["a.txt"]["deletions"]) == (2, 1)
    assert files["novo.txt"]["status"] == "A" and files["novo.txt"]["additions"] == 1
    diff = client.get("/api/git/show-diff", params={"hash": head, "path": "a.txt"}).json()["diff"]
    assert "-a\n" in diff and "+a2\n" in diff and "@@" in diff
    assert client.get("/api/git/show", params={"hash": "zz"}).status_code == 400
    assert client.get("/api/git/show", params={"hash": "--help"}).status_code == 400


def test_branches_are_created_switched_and_flagged(repo):
    client, root, run = repo
    commit(root, run, "a.txt", "a\n", "primeiro")
    res = client.post("/api/git/branch", json={"name": "feat", "checkout": True})
    assert res.status_code == 200, res.text
    data = client.get("/api/git/branches").json()
    assert data["current"] == "feat" and data["detached"] is False
    assert {b["name"]: b["current"] for b in data["local"]} == {"feat": True, "main": False}
    assert client.post("/api/git/checkout", json={"branch": "main"}).status_code == 200
    assert client.get("/api/git/branches").json()["current"] == "main"
    assert client.get("/api/git/status").json()["branch"] == "main"
    assert client.post("/api/git/branch", json={"name": "lado", "checkout": False}).status_code == 200
    assert client.get("/api/git/branches").json()["current"] == "main"


def test_an_invalid_branch_name_is_refused(repo):
    client, root, run = repo
    commit(root, run, "a.txt", "a\n", "primeiro")
    for bad in ("com espaço", "-x", "a..b", ""):
        res = client.post("/api/git/branch", json={"name": bad})
        assert res.status_code == 400, bad
        assert res.json()["detail"] == "Nome de branch inválido."
    assert client.post("/api/git/checkout", json={"branch": "-f"}).status_code == 400


def test_a_remote_branch_is_checked_out_tracking_it(repo, tmp_path):
    client, root, run = repo
    commit(root, run, "a.txt", "a\n", "primeiro")
    bare = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    run("remote", "add", "origin", str(bare))
    run("push", "-q", "-u", "origin", "main")
    run("branch", "feat")
    run("push", "-q", "origin", "feat")
    run("branch", "-D", "feat")
    data = client.get("/api/git/branches").json()
    assert data["remote"] == ["origin/feat", "origin/main"]
    assert [b["name"] for b in data["local"]] == ["main"]
    assert data["local"][0]["upstream"] == "origin/main"
    assert client.post("/api/git/checkout", json={"branch": "origin/feat"}).status_code == 200
    data = client.get("/api/git/branches").json()
    assert data["current"] == "feat"
    feat = next(b for b in data["local"] if b["name"] == "feat")
    assert feat["upstream"] == "origin/feat"


def test_stash_puts_the_changes_away_and_brings_them_back(repo):
    client, root, run = repo
    commit(root, run, "a.txt", "a\n", "primeiro")
    (root / "a.txt").write_text("mudou\n", encoding="utf-8", newline="\n")
    (root / "solto.txt").write_text("novo\n", encoding="utf-8", newline="\n")
    assert client.get("/api/git/status").json()["stashes"] == 0
    assert client.post("/api/git/stash", json={"message": "guardado"}).status_code == 200
    status = client.get("/api/git/status").json()
    assert status["stashes"] == 1 and status["files"] == []
    assert (root / "a.txt").read_text(encoding="utf-8") == "a\n" and not (root / "solto.txt").exists()
    assert client.post("/api/git/stash-pop").status_code == 200
    status = client.get("/api/git/status").json()
    assert status["stashes"] == 0
    assert {f["path"] for f in status["files"]} == {"a.txt", "solto.txt"}
    assert (root / "a.txt").read_text(encoding="utf-8") == "mudou\n"
    assert client.post("/api/git/stash-pop").status_code == 400


def test_amend_rewrites_the_last_commit(repo):
    client, root, run = repo
    commit(root, run, "a.txt", "a\n", "primeiro")
    commit(root, run, "a.txt", "a2\n", "mensgem errada")
    res = client.post("/api/git/commit", json={"message": "mensagem certa", "amend": True})
    assert res.status_code == 200, res.text
    commits = client.get("/api/git/log").json()["commits"]
    assert [c["subject"] for c in commits] == ["mensagem certa", "primeiro"]
    # an empty message is still refused, amend or not
    assert client.post("/api/git/commit", json={"message": " ", "amend": True}).status_code == 400
    # a plain commit with nothing staged is git's own error
    assert client.post("/api/git/commit", json={"message": "nada"}).status_code == 400


def test_a_failed_merge_shows_up_as_conflicts(repo):
    client, root, run = repo
    commit(root, run, "a.txt", "linha\n", "primeiro")
    run("checkout", "-q", "-b", "outro")
    commit(root, run, "a.txt", "do outro\n", "no outro")
    run("checkout", "-q", "main")
    commit(root, run, "a.txt", "do main\n", "no main")
    merge = subprocess.run(["git", "-C", str(root), "merge", "outro"], capture_output=True, text=True)
    assert merge.returncode != 0
    status = client.get("/api/git/status").json()
    assert status["conflicts"] is True
    assert [(f["path"], f["x"], f["y"]) for f in status["files"]] == [("a.txt", "U", "U")]
    run("merge", "--abort")
    assert client.get("/api/git/status").json()["conflicts"] is False


def test_a_detached_head_has_no_branch(repo):
    client, root, run = repo
    commit(root, run, "a.txt", "a\n", "primeiro")
    commit(root, run, "a.txt", "a2\n", "segundo")
    run("checkout", "-q", "HEAD~1")
    status = client.get("/api/git/status").json()
    assert status["branch"] is None and status["detached"] is True
    data = client.get("/api/git/branches").json()
    assert data["current"] is None and data["detached"] is True


def diverge(root, run):
    """main and outro both change a.txt after a common commit → a merge conflicts."""
    commit(root, run, "a.txt", "linha\n", "primeiro")
    run("checkout", "-q", "-b", "outro")
    commit(root, run, "a.txt", "do outro\n", "no outro")
    run("checkout", "-q", "main")
    commit(root, run, "a.txt", "do main\n", "no main")


def test_a_merge_with_conflicts_is_reported_not_an_error(repo):
    client, root, run = repo
    diverge(root, run)
    assert client.get("/api/git/status").json()["operation"] is None
    res = client.post("/api/git/merge", json={"branch": "outro"})
    assert res.status_code == 200, res.text
    assert res.json()["conflicts"] is True and res.json()["paths"] == ["a.txt"]
    status = client.get("/api/git/status").json()
    assert status["operation"] == "merge" and status["operationHead"] == "outro"
    assert status["conflictPaths"] == ["a.txt"] and status["conflicts"] is True
    text = (root / "a.txt").read_text(encoding="utf-8")
    assert "<<<<<<< HEAD" in text and ">>>>>>> outro" in text
    # continuing with the conflict still there is refused
    res = client.post("/api/git/operation-continue")
    assert res.status_code == 400 and "conflito" in res.json()["detail"]
    # abort puts the tree back
    assert client.post("/api/git/operation-abort").json()["operation"] == "merge"
    status = client.get("/api/git/status").json()
    assert status["operation"] is None and status["files"] == []
    assert (root / "a.txt").read_text(encoding="utf-8") == "do main\n"
    assert client.post("/api/git/operation-abort").status_code == 400


def test_a_resolved_merge_is_finished_with_continue(repo):
    client, root, run = repo
    diverge(root, run)
    client.post("/api/git/merge", json={"branch": "outro"})
    (root / "a.txt").write_text("dos dois\n", encoding="utf-8", newline="\n")
    assert client.post("/api/git/stage", json={"paths": ["a.txt"]}).status_code == 200
    status = client.get("/api/git/status").json()
    assert status["operation"] == "merge" and status["conflictPaths"] == []
    res = client.post("/api/git/operation-continue")
    assert res.status_code == 200, res.text
    assert client.get("/api/git/status").json()["operation"] is None
    commits = client.get("/api/git/log").json()["commits"]
    assert commits[0]["subject"] == "Merge branch 'outro'"
    assert (root / "a.txt").read_text(encoding="utf-8") == "dos dois\n"


def test_a_merge_without_conflicts_just_happens(repo):
    client, root, run = repo
    commit(root, run, "a.txt", "a\n", "primeiro")
    run("checkout", "-q", "-b", "outro")
    commit(root, run, "b.txt", "b\n", "no outro")
    run("checkout", "-q", "main")
    res = client.post("/api/git/merge", json={"branch": "outro"})
    assert res.status_code == 200 and res.json()["conflicts"] is False
    assert (root / "b.txt").exists()
    assert client.post("/api/git/merge", json={"branch": "nada"}).status_code == 400


def test_pull_reports_divergence_and_merges_on_request(repo, tmp_path):
    client, root, run = repo
    commit(root, run, "a.txt", "linha\n", "primeiro")
    bare = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    run("remote", "add", "origin", str(bare))
    run("push", "-q", "-u", "origin", "main")
    # the remote moves on (another clone pushes), and so does the local branch
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", "-b", "main", str(bare), str(other)], check=True)
    o = lambda *a: subprocess.run(["git", "-C", str(other), *a], check=True, capture_output=True)
    o("config", "user.email", "o@example.com"); o("config", "user.name", "Outro")
    (other / "a.txt").write_text("do remoto\n", encoding="utf-8", newline="\n")
    o("commit", "-q", "-am", "no remoto"); o("push", "-q")
    commit(root, run, "a.txt", "do local\n", "no local")
    run("fetch", "-q")
    res = client.post("/api/git/pull")
    assert res.status_code == 409, res.text
    res = client.post("/api/git/pull", json={"merge": True})
    assert res.status_code == 200 and res.json()["conflicts"] is True
    status = client.get("/api/git/status").json()
    assert status["operation"] == "merge" and status["operationHead"] == "origin/main"
    assert client.post("/api/git/operation-abort").status_code == 200


def test_blame_names_the_commit_of_each_line(repo):
    client, root, run = repo
    commit(root, run, "a.txt", "um\ndois\n", "primeiro")
    commit(root, run, "a.txt", "um\ndois\ntrês\n", "segundo")
    (root / "a.txt").write_text("um\ndois\ntrês\nquatro\n", encoding="utf-8", newline="\n")
    data = client.get("/api/git/blame", params={"path": "a.txt"}).json()
    assert len(data["lines"]) == 4
    first, second, _, fourth = data["lines"]
    assert data["lines"][1] == first and second != fourth
    assert data["commits"][first]["summary"] == "primeiro" and data["commits"][first]["author"] == "Teste"
    assert data["commits"][first]["email"] == "t@example.com" and data["commits"][first]["time"] > 0
    assert data["commits"][data["lines"][2]]["summary"] == "segundo"
    assert data["commits"][fourth]["uncommitted"] is True
    assert client.get("/api/git/blame", params={"path": "nada.txt"}).status_code == 400


def test_clone_creates_the_folder_beside_the_others(repo, tmp_path):
    client, root, run = repo
    commit(root, run, "a.txt", "a\n", "primeiro")
    parent = tmp_path / "projetos"
    parent.mkdir()
    res = client.post("/api/git/clone", json={"url": str(root), "parent": str(parent)})
    assert res.status_code == 200, res.text
    assert res.json()["path"] == (parent / "ws").as_posix()
    assert (parent / "ws" / "a.txt").read_text(encoding="utf-8") == "a\n"
    # again: the folder exists
    assert client.post("/api/git/clone", json={"url": str(root), "parent": str(parent)}).status_code == 400
    res = client.post("/api/git/clone", json={"url": str(root), "parent": str(parent), "name": "copia"})
    assert res.status_code == 200 and (parent / "copia" / ".git").is_dir()
    assert client.post("/api/git/clone", json={"url": "-x", "parent": str(parent)}).status_code == 400
    assert client.post("/api/git/clone", json={"url": str(root), "parent": str(parent), "name": "../x"}).status_code == 400
    assert client.post("/api/git/clone", json={"url": str(root), "parent": str(tmp_path / "nao")}).status_code == 400
    assert git.repo_name("git@github.com:user/repo.git") == "repo"
    assert git.repo_name("https://github.com/user/repo/") == "repo"
    assert git.repo_name("C:/proj/meu-repo") == "meu-repo"


def test_status_gives_the_names_as_they_are(repo):
    """Accents, spaces, quotes, an arrow in the name: git writes some of them escaped ("a\\303…")
    for a terminal, and the panel needs the name itself, to open, stage and discard by it."""
    client, root, run = repo
    arrow = "a -> b.txt" if os.name != "nt" else "a - b.txt"  # Windows takes no > in a name
    commit(root, run, "maçã.txt", "um\n", "primeiro")
    commit(root, run, "velho nome.txt", "o mesmo texto, para o git ver que só mudou de nome\n", "segundo")
    (root / "maçã.txt").write_text("dois\n", encoding="utf-8")
    (root / "ação nova.txt").write_text("x\n", encoding="utf-8")
    (root / arrow).write_text("x\n", encoding="utf-8")
    run("mv", "velho nome.txt", "nome é novo.txt")

    files = {f["path"]: f["x"] + f["y"] for f in client.get("/api/git/status").json()["files"]}
    assert files == {"maçã.txt": " M", "ação nova.txt": "??", arrow: "??", "nome é novo.txt": "R "}
    assert "+dois" in client.get("/api/git/diff", params={"path": "maçã.txt"}).json()["diff"]

    assert client.post("/api/git/discard", json={"paths": [arrow]}).status_code == 200
    assert not (root / arrow).exists()
    everything = [f["path"] for f in client.get("/api/git/status").json()["files"]]
    assert client.post("/api/git/stage", json={"paths": everything}).status_code == 200  # "stage all"
    assert client.post("/api/git/commit", json={"message": "com acento"}).status_code == 200
    assert client.get("/api/git/status").json()["files"] == []
    assert client.get("/api/git/status").json()["branch"] == "main"


def test_the_stamp_changes_with_what_git_sees(repo, tmp_path):
    client, root, run = repo
    stamp = lambda: client.get("/api/git/stamp").json()["stamp"]  # noqa: E731
    seen = [stamp()]

    def changed():
        seen.append(stamp())
        assert seen[-1] not in seen[:-1]
        assert client.get("/api/git/status").json()["stamp"] == seen[-1] == stamp()

    commit(root, run, "a.txt", "um\n", "primeiro")
    changed()
    (root / "a.txt").write_text("dois\n", encoding="utf-8", newline="\n")
    changed()
    run("add", "a.txt")
    changed()
    run("stash", "-q")
    changed()
    run("checkout", "-qb", "outro")
    changed()
    run("commit", "-q", "--amend", "-m", "outro texto")  # same files, same branch
    changed()


def test_a_folder_without_git_has_no_stamp(repo):
    client, root, _run = repo
    shutil.rmtree(root / ".git")
    assert client.get("/api/git/stamp").json() == {"stamp": None}
    assert client.get("/api/git/status").json()["stamp"] is None
