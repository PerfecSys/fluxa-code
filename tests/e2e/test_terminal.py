"""The integrated terminal: what happens when its shell ends (Unix: the PTY of
backend/routers/terminal.py)."""

import os
import time
from pathlib import Path

import pytest

from conftest import reload, wait_for

pytestmark = pytest.mark.skipif(os.name == "nt" or not Path("/proc/self/stat").exists(), reason="reads /proc")
SERVER_ENV = {"SHELL": "/bin/sh"}  # no one's own prompt or plugins
ENDED = "[sessão do terminal encerrada]"


def _cpu(pid: int) -> float:
    """Seconds of processor the process used so far."""
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(") ", 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")


def _ptys(pid: int) -> int:
    """The terminals the process holds open."""
    found = 0
    for fd in Path(f"/proc/{pid}/fd").iterdir():
        try:
            found += os.readlink(fd).endswith("ptmx")
        except OSError:
            pass  # closed meanwhile
    return found


def _shown(page, text: str) -> None:
    page.wait_for_function("(text) => [...document.querySelectorAll('.ce-terminal-body:not(.ce-terminal-body-hidden) .xterm-rows')]"
                           ".some((rows) => rows.innerText.replace(/\\u00a0/g, ' ').includes(text))", arg=text)


def _open(page) -> None:
    page.keyboard.press("Control+`")
    page.wait_for_selector(".ce-terminal-body .xterm-rows")
    page.keyboard.type("echo pronto-$((40+2))\n")
    _shown(page, "pronto-42")


def test_a_shell_that_exits_ends_its_session_and_leaves_the_server_at_rest(page, server):
    _open(page)
    page.keyboard.type("exit\n")
    _shown(page, ENDED)
    wait_for(lambda: _ptys(server.proc.pid) == 0)
    wait_for(lambda: not Path(f"/proc/{server.proc.pid}/task/{server.proc.pid}/children").read_text().split())
    before = _cpu(server.proc.pid)
    time.sleep(1)
    assert _cpu(server.proc.pid) - before < 0.5  # it read the ended PTY again and again: a whole core


def test_running_a_file_after_the_shell_ended_opens_another_session(page, server):
    (server.root / "ola.sh").write_text("echo rodou-$((1+1))\n", encoding="utf-8")
    reload(page)
    page.click("text=ola.sh")
    page.wait_for_selector(".CodeMirror")
    _open(page)
    page.keyboard.type("exit\n")
    _shown(page, ENDED)
    page.click(".CodeMirror")
    page.keyboard.press("F5")
    _shown(page, "rodou-2")
    assert page.locator(".ce-terminal-tab").count() == 2  # the ended one stays, to be read


def test_f5_runs_the_file_wherever_the_shell_is(page, server):
    folder = server.root / "minha pasta"
    folder.mkdir()
    (folder / "d'água.sh").write_text("echo daqui-$((2+3))-$(basename \"$PWD\")\n", encoding="utf-8")
    reload(page)
    page.locator(".ce-sidebar >> text='minha pasta'").first.click()
    page.locator(".ce-sidebar >> text=\"d'água.sh\"").first.click()
    page.wait_for_selector(".CodeMirror")
    _open(page)
    page.keyboard.type("cd /\n")
    page.click(".CodeMirror")
    page.keyboard.press("F5")
    _shown(page, "daqui-5-/")  # it runs where the shell is, as typed there


def test_f5_with_the_terminal_closed_opens_it_and_runs(page, server):
    (server.root / "primeiro.sh").write_text("echo primeira-$((3+4))\n", encoding="utf-8")
    reload(page)
    page.locator(".ce-sidebar >> text='primeiro.sh'").first.click()
    page.wait_for_selector(".CodeMirror")
    page.keyboard.press("F5")
    _shown(page, "primeira-7")
    assert page.locator(".ce-terminal-tab").count() == 1


def test_the_shell_a_command_is_written_for_is_the_one_that_will_run(page, server):
    """Before the terminal opens too: what the server starts for each choice, in each kind of folder."""
    ask = """async (chosen) => (await import("/components/terminal/TerminalPanel.js")).terminals.activeShell(chosen)"""

    def kinds(offered: list[str], *chosen: str) -> list[str]:
        page.unroute("**/api/terminal/shells")
        page.route("**/api/terminal/shells", lambda route: route.fulfill(json={"shells": [{"id": i, "label": i} for i in offered]}))
        return [page.evaluate(ask, c)["kind"] for c in chosen]

    windows = ["powershell.exe", "pwsh.exe", "cmd.exe"]
    # a folder of Windows: PowerShell unless another was chosen ("wsl" is another folder's)
    assert kinds(windows, "", "cmd.exe", "pwsh.exe", "wsl") == ["powershell", "cmd", "powershell", "powershell"]
    # a WSL folder: bash in the distro, unless a shell of Windows was chosen
    assert kinds(["wsl", *windows], "", "wsl", "cmd.exe", "gone.exe") == ["posix", "posix", "cmd", "powershell"]
    assert kinds(["/usr/bin/zsh", "/bin/bash"], "", "/bin/bash", "cmd.exe") == ["posix"] * 3


def test_the_command_that_runs_a_file_in_each_shell(page, server):
    """The shells of Windows included: components/terminal/runFile.js writes the command, asked here directly."""
    def command(root: str, path: str, kind: str, manifest: str | None = None) -> str | None:
        return page.evaluate("""async (args) => (await import("/components/terminal/runFile.js")).runCommand(args)""",
                             {"root": root, "path": path, "kind": kind, "manifest": manifest})
    win, wsl, home = "C:/Users/Ana Lu/proj", "//wsl.localhost/Ubuntu/home/ana/proj", "/home/ana/proj"
    assert command(win, "src/a.py", "powershell") == r"python 'C:\Users\Ana Lu\proj\src\a.py'"
    assert command(win, "d'água $x.py", "powershell") == r"python 'C:\Users\Ana Lu\proj\d''água $x.py'"
    assert command(win, "d’água.py", "powershell") == r"python 'C:\Users\Ana Lu\proj\d’’água.py'"  # a quote there too
    assert command(win, "d'água.py", "cmd") == r'''python "C:\Users\Ana Lu\proj\d'água.py"'''
    assert command(win, "a.bat", "powershell") == r"& 'C:\Users\Ana Lu\proj\a.bat'"
    assert command(win, "a.bat", "cmd") == r'''"C:\Users\Ana Lu\proj\a.bat"'''
    assert command(win, "a.ps1", "cmd") == r'''powershell -ExecutionPolicy Bypass -File "C:\Users\Ana Lu\proj\a.ps1"'''
    assert command("C:\\proj\\", "a.js", "cmd") == r'''node "C:\proj\a.js"'''
    # a WSL folder: the distro's own path inside it, the share's from a Windows shell
    assert command(wsl, "src/a.py", "posix") == "python3 '/home/ana/proj/src/a.py'"
    assert command("//wsl$/Ubuntu/home/ana/proj", "a.sh", "posix") == "bash '/home/ana/proj/a.sh'"
    assert command(wsl, "src/a.py", "powershell") == r"python '\\wsl.localhost\Ubuntu\home\ana\proj\src\a.py'"
    # Linux and the Mac: what the shell would read inside the name stays the name
    assert command(home, "d'água $(x) `y`.py", "posix") == r"python3 '/home/ana/proj/d'\''água $(x) `y`.py'"
    assert command(home, "a.py", "powershell") == "python '/home/ana/proj/a.py'"
    assert command(home, "a.bat", "posix") is None and command(home, "a.xyz", "posix") is None
    # Rust runs by its project
    assert command(win, "src/main.rs", "powershell", "Cargo.toml") == r"cargo run --manifest-path 'C:\Users\Ana Lu\proj\Cargo.toml'"
    assert command(home, "main.rs", "posix") == "cargo run"


def test_rust_runs_by_the_nearest_project(page, server):
    for name in ("rust/app/src", "rust/solto"):
        (server.root / name).mkdir(parents=True)
    (server.root / "rust/Cargo.toml").write_text("[workspace]\n", encoding="utf-8")
    (server.root / "rust/app/Cargo.toml").write_text("[package]\n", encoding="utf-8")
    nearest = """async (path) => (await import("/components/terminal/runFile.js")).cargoManifest(path)"""
    assert page.evaluate(nearest, "rust/app/src/main.rs") == "rust/app/Cargo.toml"
    assert page.evaluate(nearest, "rust/solto/main.rs") == "rust/Cargo.toml"
    assert page.evaluate(nearest, "main.rs") is None


def test_f5_after_a_save_that_failed_runs_nothing(page, server):
    """What runs is the file on disk: not saved, it would be the old one."""
    (server.root / "velho.sh").write_text("echo velho-$((1+1))\n", encoding="utf-8")
    reload(page)
    page.locator(".ce-sidebar >> text='velho.sh'").first.click()
    page.wait_for_selector(".CodeMirror")
    page.evaluate("document.querySelector('.CodeMirror').CodeMirror.setValue('echo novo-$((2+2))\\n')")
    page.route("**/api/fs/file?path=velho.sh", lambda route: route.fulfill(status=507, json={"detail": "Disco cheio"})
               if route.request.method == "PUT" else route.continue_())
    page.click(".CodeMirror")
    page.keyboard.press("F5")
    page.wait_for_selector("[class*=toast]:has-text('Disco cheio')")
    page.wait_for_timeout(1500)
    assert page.locator(".ce-terminal-tab").count() == 0  # no terminal opened, nothing ran
    assert (server.root / "velho.sh").read_text(encoding="utf-8") == "echo velho-$((1+1))\n"
    page.unroute("**/api/fs/file?path=velho.sh")
    page.keyboard.press("F5")
    _shown(page, "novo-4")


def test_a_changed_shortcut_closes_the_terminal_from_inside_it(page, server):
    """Ctrl+J is a character for the shell (a line feed): xterm kept it, and only the first press,
    from the code, worked."""
    keys = {"terminal": "Ctrl+J", "new-terminal": "Ctrl+Alt+K"}
    assert page.request.put("/api/config", data={"keybindings": keys}).ok
    try:
        reload(page)
        page.keyboard.press("Control+j")
        page.wait_for_selector(".ce-terminal-body .xterm-rows")
        page.keyboard.type("echo pronto-$((40+2))\n")  # the focus is in the shell
        _shown(page, "pronto-42")
        page.keyboard.press("Control+Alt+k")
        page.wait_for_function("document.querySelectorAll('.ce-terminal-tab').length === 2")
        page.keyboard.type("echo segundo-$((40+3))\n")
        _shown(page, "segundo-43")
        page.keyboard.press("Control+p")  # any other key stays the shell's
        page.wait_for_timeout(300)
        assert page.locator(".ce-quickopen").count() == 0
        page.keyboard.press("Control+j")
        page.wait_for_selector(".ce-terminal-region.ce-terminal-hidden", state="attached")
        page.keyboard.press("Control+j")
        page.wait_for_selector(".ce-terminal-region:not(.ce-terminal-hidden)")
    finally:
        page.request.put("/api/config", data={"keybindings": {}})
