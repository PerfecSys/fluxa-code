"""A command run for an assistant (backend/command_line.py): its accents, in each of Windows' shells
too, and the end of everything it started when its time is up."""

import os
import subprocess
import sys
import time

import pytest

import command_line
import config_store
import hands
from routers import exec as exec_router

windows = pytest.mark.skipif(os.name != "nt", reason="the code pages are Windows'")
# Long enough for the program to have started before its time is up: on GitHub's runner, opening the
# shell and Python took more than 1 s. PowerShell takes its time to open.
LIMIT = 3 if os.name != "nt" else 6


def _python(script: str) -> str:
    """`script`, of the folder it runs in, as each system's terminal would call it."""
    return f"& '{sys.executable}' {script}" if os.name == "nt" else f"'{sys.executable}' {script}; echo fim"


@pytest.fixture
def endless(tmp_path):
    """A program that doesn't end by itself, and whether it is still there."""
    (tmp_path / "servidor.py").write_text(
        "import time\nfor _ in range(600):\n    print('x', file=open('vivo.txt', 'a'), flush=True)\n    time.sleep(0.05)\n",
        encoding="utf-8")

    def running() -> bool:
        assert (tmp_path / "vivo.txt").exists(), f"the program didn't start in {LIMIT} s: nothing was proved"
        before = (tmp_path / "vivo.txt").stat().st_size
        time.sleep(0.5)
        return (tmp_path / "vivo.txt").stat().st_size > before
    return running


def test_past_its_time_nothing_of_it_is_left_running(tmp_path, endless):
    began = time.monotonic()
    with pytest.raises(hands.Refused, match=f"didn't finish in {LIMIT} s and was stopped"):
        hands.run(tmp_path.resolve(), "rodar", {"comando": _python("servidor.py"), "limite": LIMIT})
    assert time.monotonic() - began < LIMIT + 8  # not when the program ends: it would take 30 s
    assert not endless()


def test_the_same_for_a_command_of_this_machines_model(tmp_path, endless, monkeypatch):
    monkeypatch.setattr(config_store, "CONFIG_PATH", tmp_path / "config.json")
    config_store.save_config({"workspaceRoot": str(tmp_path)})
    monkeypatch.setattr(exec_router, "TIMEOUT_SECONDS", LIMIT)
    command = f'"{sys.executable}" servidor.py'
    assert exec_router.run_command(exec_router.ExecBody(command=command))["timedOut"] is True
    assert not endless()

    said = exec_router.run_command(exec_router.ExecBody(command="echo ação ✓&& exit 3"))
    assert said == {"exitCode": 3, "output": "ação ✓\n", "timedOut": False}


def test_accents_come_and_go_whole(tmp_path):
    root = tmp_path.resolve()
    (root / "maçã.txt").write_text("ação\n", encoding="utf-8")
    (root / "eco.py").write_text("import sys\nprint(ascii(sys.stdin.buffer.read().decode('utf-8').strip()))\n", encoding="utf-8")
    run = lambda command: hands.run(root, "rodar", {"comando": command})  # noqa: E731
    assert run("echo 'ação ✓'") == "ação ✓\n[exit code: 0]"
    assert "maçã.txt" in run("ls")
    # what is piped to a program: a commit's message, to git
    assert run("echo 'três ✓' | " + _python("eco.py")).startswith(ascii("três ✓"))
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
    assert hands.run(root, "achar", {"padrao": "*.txt"}) == "maçã.txt"


@windows
def test_what_isnt_utf_8_is_read_in_windows_own_encoding(tmp_path):
    root = tmp_path.resolve()
    (root / "diz.py").write_text("print('ação')\n", encoding="utf-8")
    (root / "misto.py").write_text("import sys\nsys.stdout.buffer.write('é\\r\\n'.encode() + 'ã\\r\\n'.encode('mbcs'))\n", encoding="utf-8")
    run = lambda command: hands.run(root, "rodar", {"comando": command})  # noqa: E731
    assert run(_python("diz.py")) == "ação\n[exit code: 0]"  # a Python that writes to a pipe
    assert run(_python("misto.py")) == "é\nã\n[exit code: 0]"
    # PowerShell 5.1 can't even parse it, and says so in the old code page: ç is in all the West's, ã isn't in the US's
    assert "+ ls preço && ls" in run("ls preço && ls")


@windows
def test_the_command_is_the_one_asked_for(tmp_path):
    """How each shell is told to speak UTF-8 changes neither how it ends nor what is quoted."""
    root = tmp_path.resolve()
    for command, code in (("exit 3", 3), ("ls nada", 1), ("Write-Error x; echo ok", 0), ("cmd /c exit 0", 0)):
        assert hands.run(root, "rodar", {"comando": command}).endswith(f"[exit code: {code}]"), command

    def cmd(command):
        done = command_line.run(30, merged=True, cwd=str(root), **command_line.system(command))
        return done.returncode, done.stdout
    assert cmd("exit 3") == (3, "")
    assert cmd("echo um&& echo \"a > b & c ! ^\"&& cmd /c exit 4") == (4, 'um\n"a > b & c ! ^"\n')
    (root / "chcp.bat").write_text("@echo do projeto\n", encoding="utf-8")  # nor is the project's folder looked in
    (root / "cmd.bat").write_text("@echo do projeto\n", encoding="utf-8")
    assert cmd("echo um") == (0, "um\n")
