"""This machine's hands (backend/hands.py): what an assistant that runs on the company's server
does to the project here — inside its folder, and in its terminal."""

import os
import subprocess
from pathlib import Path

import pytest

import hands


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "loja"
    (root / "app").mkdir(parents=True)
    (root / "app" / "pedidos.py").write_text("def frete(total):\n    return 0 if total > 200 else 19.9\n", encoding="utf-8")
    (root / "README.md").write_text("# Loja\n", encoding="utf-8")
    (tmp_path / "fora.txt").write_text("segredo", encoding="utf-8")
    return root.resolve()


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def test_reading_gives_numbered_lines_and_says_what_is_left(project):
    assert hands.run(project, "ler", {"arquivo": "app/pedidos.py"}) == \
        "     1\tdef frete(total):\n     2\t    return 0 if total > 200 else 19.9"
    assert hands.run(project, "ler", {"arquivo": "app/pedidos.py", "linha": 2, "linhas": 1}) == \
        "     2\t    return 0 if total > 200 else 19.9"
    assert hands.run(project, "ler", {"arquivo": "app/pedidos.py", "linhas": 1}).endswith("… 1 more line(s)")
    with pytest.raises(hands.Refused, match="doesn't exist"):
        hands.run(project, "ler", {"arquivo": "app/nada.py"})


@pytest.mark.parametrize("name", ["../fora.txt", "app/../../fora.txt", "/etc/passwd"])
def test_nothing_outside_the_projects_folder(project, name):
    for tool, args in (("ler", {}), ("editar", {"de": "a", "para": "b"}), ("escrever", {"conteudo": "x"})):
        with pytest.raises(hands.Refused, match="outside the project's folder"):
            hands.run(project, tool, {"arquivo": name, **args})
    assert (project.parent / "fora.txt").read_text(encoding="utf-8") == "segredo"


def test_an_edit_wants_the_exact_text_once(project):
    file = project / "app" / "pedidos.py"
    assert hands.run(project, "editar", {"arquivo": "app/pedidos.py", "de": "total > 200", "para": "total >= 200"}) \
        == "edited: app/pedidos.py (1 replacement(s))"
    assert "total >= 200" in file.read_text(encoding="utf-8")
    with pytest.raises(hands.Refused, match="isn't in the file"):
        hands.run(project, "editar", {"arquivo": "app/pedidos.py", "de": "total > 999", "para": "x"})
    with pytest.raises(hands.Refused, match="appears 2 times"):
        hands.run(project, "editar", {"arquivo": "app/pedidos.py", "de": "total", "para": "soma"})
    assert hands.run(project, "editar", {"arquivo": "app/pedidos.py", "de": "total", "para": "soma", "todas": True}) \
        == "edited: app/pedidos.py (2 replacement(s))"
    assert file.read_text(encoding="utf-8") == "def frete(soma):\n    return 0 if soma >= 200 else 19.9\n"


def test_an_edit_keeps_the_files_line_ends(project):
    file = project / "windows.txt"
    file.write_bytes(b"um\r\ndois\r\ntres\r\n")
    hands.run(project, "editar", {"arquivo": "windows.txt", "de": "um\ndois", "para": "um\n2"})  # as it was read: \n
    assert file.read_bytes() == b"um\r\n2\r\ntres\r\n"
    assert hands.run(project, "ler", {"arquivo": "windows.txt"}) == "     1\tum\n     2\t2\n     3\ttres"
    hands.run(project, "escrever", {"arquivo": "novo/unix.txt", "conteudo": "a\nb\n"})
    assert (project / "novo" / "unix.txt").read_bytes() == b"a\nb\n"  # no \r\n of this machine's own


def test_writing_makes_the_file_and_its_folders(project):
    assert hands.run(project, "escrever", {"arquivo": "tests/test_frete.py", "conteudo": "import app\n"}) \
        == "created: tests/test_frete.py (1 lines)"
    assert hands.run(project, "escrever", {"arquivo": "tests/test_frete.py", "conteudo": "a\nb\n"}) \
        == "replaced: tests/test_frete.py (2 lines)"


def test_the_projects_files_are_what_git_would_keep(project):
    (project / "node_modules" / "x").mkdir(parents=True)
    (project / "node_modules" / "x" / "index.js").write_text("x", encoding="utf-8")
    (project / "build").mkdir()
    (project / "build" / "saida.py").write_text("x", encoding="utf-8")
    # with no git: everything but the usual folders
    assert hands.run(project, "achar", {}) == "README.md\napp/pedidos.py\nbuild/saida.py"
    _git(project, "init", "-q")
    (project / ".gitignore").write_text("build/\nnode_modules/\n", encoding="utf-8")
    # with git: what it tracks or would — never what it ignores
    assert hands.run(project, "achar", {}) == ".gitignore\nREADME.md\napp/pedidos.py"
    assert hands.run(project, "achar", {"padrao": "**/*.py"}) == "app/pedidos.py"
    assert hands.run(project, "achar", {"padrao": "*.py"}) == "no files"  # * doesn't cross folders
    assert hands.run(project, "achar", {"padrao": "app/*.py"}) == "app/pedidos.py"


def test_searching_gives_file_line_and_text(project):
    assert hands.run(project, "buscar", {"expressao": r"total\s*>"}) == \
        "app/pedidos.py:2:    return 0 if total > 200 else 19.9"
    assert hands.run(project, "buscar", {"expressao": "LOJA", "sem_caixa": True}) == "README.md:1:# Loja"
    assert hands.run(project, "buscar", {"expressao": "frete", "padrao": "*.md"}) == "nothing found"
    with pytest.raises(hands.Refused, match="invalid regular expression"):
        hands.run(project, "buscar", {"expressao": "("})


def test_a_command_runs_in_the_projects_folder_and_tells_how_it_ended(project):
    fails, where = "ls app; echo erro >&2; exit 3", "pwd"
    if os.name == "nt":  # a Windows folder's terminal is PowerShell
        fails, where = "ls -Name app; [Console]::Error.WriteLine('erro'); exit 3", "(pwd).Path"
    assert hands.run(project, "rodar", {"comando": fails}) == "pedidos.py\nerro\n[exit code: 3]"
    assert hands.run(project, "rodar", {"comando": where}).splitlines()[0] == str(project)
    with pytest.raises(hands.Refused, match="didn't finish in 1 s"):
        hands.run(project, "rodar", {"comando": "sleep 5", "limite": 1})


def test_what_is_missing_or_unknown_is_said(project):
    with pytest.raises(hands.Refused, match="is missing 'arquivo'"):
        hands.run(project, "ler", {})
    with pytest.raises(hands.Refused, match="has no tool apagar_tudo"):
        hands.run(project, "apagar_tudo", {})


def test_a_long_answer_is_cut_and_says_so(project):
    (project / "grande.txt").write_text("x" * 50 + "\n" + "linha\n" * 20_000, encoding="utf-8")
    answer = hands.run(project, "ler", {"arquivo": "grande.txt", "linhas": 20_000})
    assert len(answer) < hands.MAX + 100 and "… cut: the answer had" in answer


def test_a_wsl_folder_opened_from_windows_runs_in_its_distro():
    root = Path("//wsl.localhost/Ubuntu/home/ana/loja")
    assert hands._command(root, "python3 -m unittest") == {
        "args": ["wsl.exe", "-d", "Ubuntu", "--cd", "/home/ana/loja", "-e", "bash", "-lc", "python3 -m unittest"]}
    told = hands.about(root)
    assert told["pasta"] == "/home/ana/loja" and told["sistema"] == "Windows, with WSL (Ubuntu)"
    assert told["terminal"] == "bash, in the WSL distro Ubuntu"


# ---- a file in Windows' Latin (what Excel and older Windows programs save in Portuguese) ----

def test_a_windows_1252_file_is_read_found_and_edited_in_its_encoding(project):
    file = project / "clientes.csv"
    file.write_bytes("Código;Observação\r\n1;São João\r\n2;Ação\r\n".encode("cp1252"))
    assert "São João" in hands.run(project, "ler", {"arquivo": "clientes.csv"})
    assert hands.run(project, "cru", {"arquivo": "clientes.csv"}) == "Código;Observação\r\n1;São João\r\n2;Ação\r\n"
    assert hands.run(project, "buscar", {"expressao": "João"}) == "clientes.csv:2:1;São João"
    hands.run(project, "editar", {"arquivo": "clientes.csv", "de": "1;São João", "para": "1;São José"})
    assert file.read_bytes() == "Código;Observação\r\n1;São José\r\n2;Ação\r\n".encode("cp1252")
    hands.run(project, "escrever", {"arquivo": "clientes.csv", "conteudo": "Código\r\n3;Pão\r\n"})
    assert file.read_bytes() == "Código\r\n3;Pão\r\n".encode("cp1252")


def test_a_character_the_files_encoding_lacks_is_refused_and_the_file_kept(project):
    file = project / "c.csv"
    file.write_bytes("Ação\n".encode("cp1252"))
    for tool, args in (("editar", {"de": "Ação", "para": "Ação ✓"}), ("escrever", {"conteudo": "Ação ✓\n"})):
        with pytest.raises(hands.Refused, match="Windows-1252.*✓"):
            hands.run(project, tool, {"arquivo": "c.csv", **args})
    assert file.read_bytes() == "Ação\n".encode("cp1252")


def test_a_binary_file_is_not_edited(project):
    file = project / "logo.png"
    file.write_bytes(b"\x89PNG\x00\x01abc\xff")
    with pytest.raises(hands.Refused, match="isn't a text file"):
        hands.run(project, "editar", {"arquivo": "logo.png", "de": "abc", "para": "abd"})
    assert file.read_bytes() == b"\x89PNG\x00\x01abc\xff"


def test_the_search_does_not_follow_a_link_out_of_the_project(project):
    try:
        (project / "atalho.txt").symlink_to(project.parent / "fora.txt")
    except OSError:
        pytest.skip("no permission to make a symbolic link here")
    _git(project, "init", "-q")
    assert hands.run(project, "buscar", {"expressao": "segredo"}) == "nothing found"
