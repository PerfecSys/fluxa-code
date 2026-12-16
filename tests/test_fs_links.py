"""Links in the open folder: deleting, renaming or moving one is about the link, never about what it
points to; the tree and the search don't go into a linked folder — it is shown as a link, and a
link to a folder above it would never end (backend/routers/fs.py, backend/routers/git.py)."""

import os
import subprocess
import sys

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import config_store
from routers import fs, git


@pytest.fixture
def ws(tmp_path, monkeypatch):
    monkeypatch.setattr(config_store, "CONFIG_PATH", tmp_path / "config.json")
    monkeypatch.setattr(config_store, "_pinned_root", None)
    root = tmp_path / "ws"
    (root / "dados").mkdir(parents=True)
    (root / "dados" / "clientes.csv").write_text("nome;cidade\nana;recife\n", encoding="utf-8")
    config_store.save_config({"workspaceRoot": str(root), "language": "pt-BR"})
    app = FastAPI()
    app.include_router(fs.router, prefix="/api")
    app.include_router(git.router, prefix="/api")
    return TestClient(app), root


def link(at, target, folder=True):
    """A link made as the system makes them: on Windows a folder's is a junction (a symbolic link
    needs a permission there that not everyone has)."""
    if sys.platform == "win32" and folder:
        import _winapi
        _winapi.CreateJunction(str(target), str(at))
        return
    try:
        os.symlink(target, at, target_is_directory=folder)
    except OSError:
        pytest.skip("no permission to make a symbolic link here")


def node(tree, name):
    return next((n for n in tree["children"] if n["label"] == name), None)


def test_deleting_a_link_keeps_what_it_points_to(ws):
    client, root = ws
    link(root / "atalho", root / "dados")
    assert client.delete("/api/fs/file", params={"path": "atalho"}).status_code == 200
    assert not os.path.lexists(root / "atalho")
    assert (root / "dados" / "clientes.csv").read_text(encoding="utf-8").startswith("nome")


def test_deleting_a_link_to_a_file_keeps_the_file(ws):
    client, root = ws
    link(root / "c.csv", root / "dados" / "clientes.csv", folder=False)
    assert client.delete("/api/fs/file", params={"path": "c.csv"}).status_code == 200
    assert not os.path.lexists(root / "c.csv")
    assert (root / "dados" / "clientes.csv").is_file()


def test_a_broken_link_and_one_that_points_outside_can_be_deleted(ws, tmp_path):
    client, root = ws
    outside = tmp_path / "fora"
    outside.mkdir()
    (outside / "x.txt").write_text("x")
    gone = tmp_path / "sumiu"
    gone.mkdir()
    link(root / "para-fora", outside)
    link(root / "quebrado", gone)
    gone.rmdir()
    for name in ("para-fora", "quebrado"):
        res = client.delete("/api/fs/file", params={"path": name})
        assert res.status_code == 200, (name, res.text)
        assert not os.path.lexists(root / name)
    assert (outside / "x.txt").is_file()


def test_deleting_a_folder_with_a_link_inside_keeps_what_it_points_to(ws):
    client, root = ws
    (root / "velha").mkdir()
    link(root / "velha" / "atalho", root / "dados")
    assert client.delete("/api/fs/file", params={"path": "velha"}).status_code == 200
    assert not (root / "velha").exists()
    assert (root / "dados" / "clientes.csv").is_file()


def test_renaming_and_moving_a_link_keeps_what_it_points_to(ws):
    client, root = ws
    link(root / "atalho", root / "dados")
    (root / "outra").mkdir()
    assert client.post("/api/fs/rename", params={"path": "atalho"}, json={"newPath": "novo"}).status_code == 200
    assert client.post("/api/fs/rename", params={"path": "novo"}, json={"newPath": "outra/novo"}).status_code == 200
    assert (root / "dados" / "clientes.csv").is_file()
    assert fs.is_link(root / "outra" / "novo") and (root / "outra" / "novo" / "clientes.csv").is_file()
    assert not os.path.lexists(root / "atalho") and not os.path.lexists(root / "novo")


def test_a_name_taken_by_a_broken_link_is_taken(ws, tmp_path):
    client, root = ws
    gone = tmp_path / "sumiu"
    gone.mkdir()
    link(root / "quebrado", gone)
    gone.rmdir()
    (root / "a.txt").write_text("a")
    res = client.post("/api/fs/rename", params={"path": "a.txt"}, json={"newPath": "quebrado"})
    assert res.status_code == 409
    assert (root / "a.txt").read_text() == "a" and os.path.lexists(root / "quebrado")


def test_what_is_refused_stays_refused(ws, tmp_path):
    client, root = ws
    (tmp_path / "fora.txt").write_text("x")
    (tmp_path / "fora").mkdir()
    (tmp_path / "fora" / "y.txt").write_text("y")
    link(root / "para-fora", tmp_path / "fora")
    for path in ("../fora.txt", "para-fora/y.txt", "dados/../../fora.txt", "dados/../..", ".."):
        assert client.delete("/api/fs/file", params={"path": path}).status_code == 400, path
        assert client.post("/api/fs/rename", params={"path": path}, json={"newPath": "x"}).status_code == 400, path
        assert client.post("/api/fs/rename", params={"path": "dados"}, json={"newPath": path}).status_code in (400, 409), path
    for path in ("", "/", ".", "dados/.."):
        res = client.delete("/api/fs/file", params={"path": path})
        assert res.status_code == 400 and "pasta aberta" in res.json()["detail"], path
        assert client.post("/api/fs/rename", params={"path": path}, json={"newPath": "x"}).status_code == 400, path
    assert (tmp_path / "fora.txt").is_file() and (tmp_path / "fora" / "y.txt").is_file()
    assert (root / "dados" / "clientes.csv").is_file()
    # a folder into itself, as ever
    res = client.post("/api/fs/rename", params={"path": "dados"}, json={"newPath": "dados/dentro"})
    assert res.status_code == 400 and (root / "dados" / "clientes.csv").is_file()


def test_the_tree_shows_a_linked_folder_and_does_not_go_into_it(ws, tmp_path):
    client, root = ws
    (tmp_path / "fora").mkdir()
    (tmp_path / "fora" / "y.txt").write_text("y")
    link(root / "atalho", root / "dados")
    link(root / "para-fora", tmp_path / "fora")
    link(root / "dados" / "volta", root)     # a link to a folder above it…
    link(root / "dados" / "volta2", root)    # …and another: each would be walked through the other
    tree = client.get("/api/fs/tree").json()["tree"]
    inside, outside = node(tree, "atalho"), node(tree, "para-fora")
    assert inside["link"] == "dir" and inside["target"] == "dados" and "children" not in inside
    assert outside["link"] == "dir" and outside["target"] is None and "children" not in outside
    folder = node(tree, "dados")
    assert "link" not in folder
    assert [n["label"] for n in folder["children"]] == ["volta", "volta2", "clientes.csv"]  # folders first
    # and the stamp the editor polls ends too
    assert client.post("/api/fs/stat", json={"paths": []}).json()["tree"]


def test_a_link_to_itself_breaks_nothing(ws):
    client, root = ws
    if sys.platform == "win32":
        pytest.skip("Windows makes no link to itself")
    os.symlink("eu", root / "eu")
    assert node(client.get("/api/fs/tree").json()["tree"], "eu")
    assert client.get("/api/fs/file", params={"path": "eu"}).status_code in (400, 404)
    assert client.post("/api/fs/stat", json={"paths": ["eu"]}).json()["files"] == {"eu": None}
    assert client.delete("/api/fs/file", params={"path": "eu"}).status_code == 200


def test_the_search_finds_each_file_once_and_never_outside(ws, tmp_path):
    client, root = ws
    (tmp_path / "fora").mkdir()
    (tmp_path / "fora" / "y.txt").write_text("recife também")
    link(root / "atalho", root / "dados")
    link(root / "para-fora", tmp_path / "fora")
    link(root / "dados" / "volta", root)
    link(root / "dados" / "volta2", root)
    found = client.get("/api/fs/search", params={"q": "recife"}).json()["results"]
    assert [r["path"] for r in found] == ["dados/clientes.csv"]


def test_discarding_a_new_link_in_the_git_panel_keeps_what_it_points_to(ws):
    client, root = ws
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    link(root / "c.csv", root / "dados" / "clientes.csv", folder=False)
    shown = client.get("/api/git/diff", params={"path": "c.csv"}).json()
    assert shown["isNew"] and shown["content"].endswith("clientes.csv")  # what git keeps of a link: where it points
    assert client.post("/api/git/discard", json={"paths": ["c.csv"]}).status_code == 200
    assert not os.path.lexists(root / "c.csv")
    assert (root / "dados" / "clientes.csv").is_file()


def test_a_failure_to_delete_says_why(ws, monkeypatch):
    client, root = ws
    monkeypatch.setattr(fs.shutil, "rmtree", lambda *a, **k: (_ for _ in ()).throw(PermissionError("em uso")))
    res = client.delete("/api/fs/file", params={"path": "dados"})
    assert res.status_code == 400 and "em uso" in res.json()["detail"]


# ---- a WSL folder open in the Windows program ----

def test_a_link_of_wsl_is_deleted_by_the_distro(ws, monkeypatch):
    """Windows sees a Linux link (\\\\wsl.localhost\\…) but can't delete it, nor a folder that has
    one: the distro's own rm does both, and removes the link alone."""
    client, root = ws
    (root / "a.txt").write_text("a")
    calls = []

    def run(args, **_):
        calls.append(args)
        os.rename(root / args[-1].rsplit("/", 1)[-1], root.parent / f"removed-{len(calls)}")
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(fs, "_in_wsl", lambda path: ("Ubuntu", f"/home/ana/ws/{path.name}"))
    monkeypatch.setattr(fs.subprocess, "run", run)
    assert client.delete("/api/fs/file", params={"path": "dados"}).status_code == 200
    assert calls == [["wsl.exe", "-d", "Ubuntu", "-e", "rm", "-rf", "--", "/home/ana/ws/dados"]]
    assert client.delete("/api/fs/file", params={"path": "a.txt"}).status_code == 200  # a file: Windows does it
    assert len(calls) == 1 and not (root / "a.txt").exists()


def test_a_folder_with_read_only_files_is_deleted(ws):
    """git's objects are read-only: Windows wouldn't delete a cloned repository's folder, halfway."""
    import stat
    client, root = ws
    (root / "clone" / ".git" / "objects").mkdir(parents=True)
    for file in (root / "clone" / ".git" / "objects" / "pack", root / "clone" / "leia.txt", root / "so-leitura.txt"):
        file.write_text("x")
        os.chmod(file, stat.S_IREAD)
    assert client.delete("/api/fs/file", params={"path": "clone"}).status_code == 200
    assert client.delete("/api/fs/file", params={"path": "so-leitura.txt"}).status_code == 200
    assert not (root / "clone").exists() and not (root / "so-leitura.txt").exists()


def test_a_linux_link_that_windows_cant_open_says_so(ws, monkeypatch):
    """A53: on Windows, a link of a WSL folder's is in the tree but doesn't open — "File not found"
    said nothing of why. linux_link asks the distro where it leads (only on Windows: here, as if)."""
    client, root = ws
    (root / "link.md").write_text("", encoding="utf-8")  # stands for what Windows can't read
    monkeypatch.setattr(fs.Path, "is_file", lambda self: False)
    monkeypatch.setattr(fs, "linux_link", lambda entry: "../comum/capa.md")
    res = client.get("/api/fs/file", params={"path": "link.md"})
    assert res.status_code == 415
    assert "link do Linux para ../comum/capa.md" in res.json()["detail"]
    monkeypatch.setattr(fs, "linux_link", lambda entry: "")
    assert "É um link do Linux:" in client.get("/api/fs/raw", params={"path": "link.md"}).json()["detail"]
    monkeypatch.setattr(fs, "linux_link", lambda entry: None)
    assert client.get("/api/fs/file", params={"path": "link.md"}).json()["detail"] == "Arquivo não encontrado."


@pytest.mark.skipif(sys.platform == "win32", reason="off Windows only (and a symlink there needs a permission)")
def test_linux_link_is_nothing_off_windows(tmp_path):
    (tmp_path / "a.txt").write_text("a")
    os.symlink(tmp_path / "a.txt", tmp_path / "b.txt")
    assert fs.linux_link(tmp_path / "b.txt") is None
