"""What the editor's core asks the filesystem router beyond reading and writing text: a file's
bytes (the image it shows), what changed on disk (mtime + the tree's stamp), the symbols of a
file, and Python through ruff (backend/routers/fs.py, backend/symbols.py)."""

import os
import subprocess
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import config_store
import ruff_tools
import symbols
from routers import fs


@pytest.fixture
def ws(tmp_path, monkeypatch):
    monkeypatch.setattr(config_store, "CONFIG_PATH", tmp_path / "config.json")
    monkeypatch.setattr(config_store, "_pinned_root", None)
    root = tmp_path / "ws"
    root.mkdir()
    config_store.save_config({"workspaceRoot": str(root), "language": "pt-BR"})
    app = FastAPI()
    app.include_router(fs.router, prefix="/api")
    return TestClient(app), root


PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"


def test_raw_serves_the_bytes_with_the_media_type(ws):
    client, root = ws
    (root / "logo.png").write_bytes(PNG)
    res = client.get("/api/fs/raw", params={"path": "logo.png"})
    assert res.status_code == 200
    assert res.headers["content-type"] == "image/png"
    assert res.content == PNG
    assert client.get("/api/fs/raw", params={"path": "nada.png"}).status_code == 404
    assert client.get("/api/fs/raw", params={"path": "../fora.png"}).status_code == 400


def test_a_file_comes_with_its_mtime_and_saving_updates_it(ws):
    client, root = ws
    (root / "a.py").write_text("x = 1\n")
    got = client.get("/api/fs/file", params={"path": "a.py"}).json()
    assert got["mtime"] == (root / "a.py").stat().st_mtime_ns // 1_000_000
    time.sleep(0.02)
    saved = client.put("/api/fs/file", params={"path": "a.py"}, json={"content": "x = 2\n"}).json()
    assert saved["mtime"] >= got["mtime"]
    assert saved["mtime"] == (root / "a.py").stat().st_mtime_ns // 1_000_000


def test_stat_reports_each_file_and_notices_the_tree_changing(ws):
    client, root = ws
    (root / "a.py").write_text("x = 1\n")
    first = client.post("/api/fs/stat", json={"paths": ["a.py", "gone.py", "../x"]}).json()
    assert first["files"]["a.py"] == (root / "a.py").stat().st_mtime_ns // 1_000_000
    assert first["files"]["gone.py"] is None and first["files"]["../x"] is None
    # a new file in a folder changes the folder — and the stamp
    time.sleep(0.02)
    (root / "b.py").write_text("")
    os.utime(root, None)
    second = client.post("/api/fs/stat", json={"paths": []}).json()
    assert second["tree"] != first["tree"]
    # the same tree, the same stamp
    assert client.post("/api/fs/stat", json={"paths": []}).json()["tree"] == second["tree"]


def test_the_tree_comes_with_the_stamp_it_was_read_at(ws):
    """The window compares its looks at the disk with the stamp of the tree on screen — not with
    its first look, which may come after a change made right after the folder opened."""
    client, root = ws
    (root / "a.py").write_text("x = 1\n")
    tree = client.get("/api/fs/tree").json()
    assert tree["stamp"] == client.post("/api/fs/stat", json={"paths": []}).json()["tree"]
    time.sleep(0.02)
    (root / "novo.py").write_text("")
    os.utime(root, None)
    assert client.post("/api/fs/stat", json={"paths": []}).json()["tree"] != tree["stamp"]


def test_python_symbols_by_the_syntax_tree():
    code = "class A:\n    def m(self):\n        pass\n\nasync def f():\n    pass\n\nif True:\n    def g(): pass\n"
    got = symbols.symbols(code, "python")
    assert [(s["name"], s["kind"], s["line"], s["detail"]) for s in got] == [
        ("A", "class", 1, ""), ("m", "method", 2, "A"), ("f", "function", 5, ""), ("g", "function", 9, ""),
    ]
    # a file that doesn't parse still lists what the lines say
    broken = symbols.symbols("def ok():\n  pass\ndef broken(:\n", "python")
    assert [s["name"] for s in broken] == ["ok", "broken"]


def test_symbols_of_the_other_languages():
    js = "export class Panel {\n  render() {\n  }\n}\nconst go = async (x) => x;\nfunction* gen() {}\nif (a) {\n"
    assert [(s["name"], s["kind"]) for s in symbols.symbols(js, "javascript")] == [
        ("Panel", "class"), ("render", "method"), ("go", "function"), ("gen", "function")]
    md = "# Título\n\ntexto\n\n## Sub ##\n"
    assert [(s["name"], s["detail"]) for s in symbols.symbols(md, "markdown")] == [("Título", "h1"), ("Sub", "h2")]
    sql = "create or replace procedure sch.p_x as begin null; end;\nCREATE TABLE IF NOT EXISTS t (a int);\n"
    assert [(s["name"], s["kind"]) for s in symbols.symbols(sql, "sql")] == [("sch.p_x", "procedure"), ("t", "table")]
    yaml = "titulo: x\ncolunas:\n  - nome: a\n  - nome: b\nconexao: loja\n"
    assert [s["name"] for s in symbols.symbols(yaml, "yaml")] == ["titulo", "colunas", "a", "b", "conexao"]
    java = "public class A {\n    public static void main(String[] args) {\n    }\n    if (x) {\n}\n"
    assert [(s["name"], s["kind"]) for s in symbols.symbols(java, "text/x-java")] == [("A", "class"), ("main", "function")]
    assert symbols.symbols("{}", "application/json") == []


def test_symbols_endpoint(ws):
    client, _ = ws
    got = client.post("/api/fs/symbols", json={"code": "def f():\n    pass\n", "language": "python"}).json()
    assert got == {"symbols": [{"name": "f", "kind": "function", "line": 1, "detail": ""}]}


needs_ruff = pytest.mark.skipif(ruff_tools.ruff_bin() is None, reason="ruff is not installed")


@needs_ruff
def test_python_lint_and_format_go_through_ruff(ws):
    client, _ = ws
    diags = client.post("/api/fs/lint", json={"code": "import os\nprint(x)\n", "language": "python"}).json()["diagnostics"]
    assert [(d["line"], d["severity"]) for d in diags] == [(1, "warning"), (2, "error")]
    assert "F401" in diags[0]["message"]
    formatted = client.post("/api/fs/format", json={"code": "x=1\n", "language": "python"}).json()["formatted"]
    assert formatted == "x = 1\n"
    bad = client.post("/api/fs/format", json={"code": "def (:\n", "language": "python"})
    assert bad.status_code == 400 and "Python" in bad.json()["detail"]


def test_without_ruff_pyflakes_still_lints(ws, monkeypatch):
    client, _ = ws
    monkeypatch.setattr(ruff_tools, "lint", lambda code: None)
    diags = client.post("/api/fs/lint", json={"code": "import os\n", "language": "python"}).json()["diagnostics"]
    assert diags and "os" in diags[0]["message"]


def test_the_search_leaves_out_what_git_ignores_unless_asked(ws):
    client, root = ws
    for name, text in {"app.py": "achar\n", "gerado/saida.txt": "achar\n", "debug.log": "achar\n",
                       ".gitignore": "gerado/\n*.log\n"}.items():
        (root / name).parent.mkdir(exist_ok=True)
        (root / name).write_text(text)
    found = lambda **kw: sorted(r["path"] for r in client.get("/api/fs/search", params={"q": "achar", **kw}).json()["results"])
    # no repository: nothing is ignored
    assert found() == ["app.py", "debug.log", "gerado/saida.txt"]
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    got = client.get("/api/fs/search", params={"q": "achar"}).json()
    assert sorted(r["path"] for r in got["results"]) == ["app.py"] and got["skipped"] == 2
    assert found(ignored="true") == ["app.py", "debug.log", "gerado/saida.txt"]


def _tells_case_apart(folder) -> bool:
    probe = folder / "caixa.tmp"
    probe.write_text("")
    try:
        return not (folder / "CAIXA.TMP").exists()
    finally:
        probe.unlink()


def test_renaming_only_the_case_isnt_a_name_taken(ws):
    """Windows and macOS: `nota.txt` to `Nota.txt` said «O destino já existe» — the disk finds the
    new name, and it is the file itself."""
    client, root = ws
    (root / "nota.txt").write_text("a", encoding="utf-8")
    (root / "pasta").mkdir()
    res = client.post("/api/fs/rename", params={"path": "nota.txt"}, json={"newPath": "Nota.txt"})
    assert res.status_code == 200, res.text
    res = client.post("/api/fs/rename", params={"path": "pasta"}, json={"newPath": "Pasta"})
    assert res.status_code == 200, res.text  # Windows took it for a move into itself
    assert sorted(p.name for p in root.iterdir()) == ["Nota.txt", "Pasta"]
    assert (root / "Nota.txt").read_text(encoding="utf-8") == "a"
    res = client.post("/api/fs/rename", params={"path": "Pasta"}, json={"newPath": "Pasta/dentro"})
    assert res.status_code == 400  # a folder into itself is still refused


def test_a_disk_that_sees_the_case_keeps_two_names_two_files(ws):
    client, root = ws
    if not _tells_case_apart(root):
        pytest.skip("this disk doesn't tell nota.txt from Nota.txt")
    (root / "nota.txt").write_text("a", encoding="utf-8")
    (root / "Nota.txt").write_text("b", encoding="utf-8")
    res = client.post("/api/fs/rename", params={"path": "nota.txt"}, json={"newPath": "Nota.txt"})
    assert res.status_code == 409
    assert (root / "nota.txt").read_text(encoding="utf-8") == "a"
    assert (root / "Nota.txt").read_text(encoding="utf-8") == "b"


def test_a_case_insensitive_disk_renames_the_case(ws, monkeypatch):
    """Here, on a disk that tells them apart, what Windows answers: the new name exists, and is
    the same entry."""
    client, root = ws
    (root / "nota.txt").write_text("a", encoding="utf-8")
    real_lexists, real_lstat = os.path.lexists, os.lstat

    def folded(path):
        path = str(path)
        if path.endswith("Nota.txt"):
            return path[: -len("Nota.txt")] + "nota.txt"
        return path

    monkeypatch.setattr(os.path, "lexists", lambda p: real_lexists(folded(p)))
    monkeypatch.setattr(os, "lstat", lambda p, *a, **k: real_lstat(folded(p), *a, **k))
    res = client.post("/api/fs/rename", params={"path": "nota.txt"}, json={"newPath": "Nota.txt"})
    monkeypatch.undo()
    assert res.status_code == 200, res.text
    assert [p.name for p in root.iterdir()] == ["Nota.txt"]
