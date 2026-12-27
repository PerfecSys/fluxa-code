"""Opening the editor from Explorer or a terminal (`cfx .`): one folder per window,
and what a path opens."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

import config_store
import windows_shell
import launch
from launch import clean, launch_target


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(config_store, "CONFIG_PATH", tmp_path / "config.json")
    monkeypatch.setattr(config_store, "_pinned_root", None)
    return tmp_path


def test_a_pinned_window_keeps_its_folder_when_another_window_opens_one(store):
    mine, other = store / "mine", store / "other"
    mine.mkdir()
    other.mkdir()
    config_store.pin_workspace("")
    config_store.open_workspace(str(mine))

    # another window (another process) writes the shared file
    data = json.loads(config_store.CONFIG_PATH.read_text(encoding="utf-8"))
    config_store.CONFIG_PATH.write_text(json.dumps({**data, "workspaceRoot": str(other)}), encoding="utf-8")

    assert config_store.load_config()["workspaceRoot"] == str(mine.resolve())
    config_store.save_config({"autoSave": True})  # other settings still go to the file
    assert config_store.load_config()["autoSave"] is True


def test_opening_a_folder_records_it_first_in_the_recent_ones(store):
    a, b = store / "a", store / "b"
    a.mkdir()
    b.mkdir()
    config_store.open_workspace(str(a))
    config = config_store.open_workspace(str(b))

    assert config["workspaceRoot"] == str(b.resolve())
    assert config["recentFolders"][:2] == [str(b.resolve()), str(a.resolve())]
    with pytest.raises(ValueError):
        config_store.open_workspace(str(store / "missing"))


def test_a_folder_opens_as_the_workspace(tmp_path):
    assert launch_target(str(tmp_path)) == (str(tmp_path.resolve()), None)
    assert launch_target(f'"{tmp_path}"') == (str(tmp_path.resolve()), None)  # quoted, as Explorer passes it
    assert launch_target(str(tmp_path / "missing")) is None


def test_a_file_opens_the_book_or_repository_around_it(tmp_path, monkeypatch):
    # livro.yaml: the project file a plugin declares (the Livro's projectMarkers)
    monkeypatch.setattr(launch.plugins, "project_markers", lambda: ("livro.yaml",))
    book = tmp_path / "livro"
    (book / "capitulos").mkdir(parents=True)
    (book / "livro.yaml").write_text("titulo: x\n", encoding="utf-8")
    chapter = book / "capitulos" / "01-um.md"
    chapter.write_text("# Um\n", encoding="utf-8")
    loose = tmp_path / "solto" / "nota.txt"
    loose.parent.mkdir()
    loose.write_text("x", encoding="utf-8")

    assert launch_target(str(chapter)) == (str(book.resolve()), "capitulos/01-um.md")
    assert launch_target(str(loose)) == (str(loose.parent.resolve()), "nota.txt")


def test_the_explorer_menu_is_only_for_the_windows_exe():
    assert windows_shell.status() == {"supported": False, "enabled": False}


def test_the_terminal_command_is_only_for_the_windows_exe():
    assert windows_shell.command_status() == {"supported": False, "enabled": False, "command": "cfx"}


def test_the_launchers_folder_goes_once_at_the_end_of_path_and_leaves_it_alone():
    folder = Path(r"C:\x\bin")
    assert windows_shell.with_dir(r"C:\a;C:\x\bin\;C:\b", folder) == r"C:\a;C:\b;C:\x\bin"
    assert windows_shell.with_dir("", folder) == r"C:\x\bin"
    assert windows_shell.without_dir(r"C:\a;C:\x\bin;;C:\b", folder) == r"C:\a;C:\b"


def test_a_drive_root_stays_a_root():
    assert clean('C:"') == "C:\\"  # Windows reads "C:\" as C:"
    assert clean('"C:\\proj"') == "C:\\proj"


def test_cedit_cmd_opens_the_full_path_without_waiting():
    script = windows_shell.cmd_script(r"D:\100%\FluxaCode.exe")
    assert 'set "exe=D:\\100%%\\FluxaCode.exe"' in script
    assert 'start "" "%exe%" "%~f1"' in script
    assert script.endswith("\r\n")


def test_cedit_cmd_stays_ascii_for_a_user_with_an_accent(monkeypatch):
    # cmd reads a batch file in the console's code page: 437 has no ã
    monkeypatch.setenv("LOCALAPPDATA", r"C:\Users\João\AppData\Local")
    script = windows_shell.cmd_script(r"C:\Users\João\AppData\Local\Programs\Fluxa Code\FluxaCode.exe")
    assert 'set "exe=%LOCALAPPDATA%\\Programs\\Fluxa Code\\FluxaCode.exe"' in script
    assert script.isascii()


def _run_cedit(store, cwd, *args):
    """The POSIX launcher against a fake wslpath and a fake exe that writes down its
    arguments."""
    if os.name == "nt":
        pytest.skip("the POSIX launcher runs in WSL or Git Bash, not from Windows' Python")
    bin_dir, out = store / "bin", store / "args.txt"
    bin_dir.mkdir(exist_ok=True)
    out.unlink(missing_ok=True)
    (bin_dir / "wslpath").write_text(
        '#!/bin/sh\ncase "$1" in -u) printf "%s\\n" "$2";; -aw) printf "W:%s\\n" "$(realpath "$2")";; esac\n')
    exe = store / "FluxaCode.exe"
    exe.write_text(f'#!/bin/sh\nprintf "%s\\n" "$#" "$@" > "{out}.tmp" && mv "{out}.tmp" "{out}"\n')
    cfx = bin_dir / "cfx"
    cfx.write_text(windows_shell.sh_script(str(exe)))
    for path in (bin_dir / "wslpath", exe, cfx):
        path.chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    done = subprocess.run([str(cfx), *args], cwd=cwd, env=env, capture_output=True, text=True)
    if done.returncode == 0:
        deadline = time.monotonic() + 5
        while not out.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
    return done, out.read_text().splitlines()[1:] if out.exists() else None


def test_cedit_dot_opens_the_current_folder_as_a_windows_path(store):
    project = store / "projeto"
    project.mkdir()
    done, args = _run_cedit(store, project, ".")
    assert done.returncode == 0
    assert args == [f"W:{project}"]


def test_cedit_alone_opens_the_last_folder_and_a_missing_path_is_an_error(store):
    done, args = _run_cedit(store, store)
    assert (done.returncode, args) == (0, [])
    done, args = _run_cedit(store, store, "nada.txt")
    assert done.returncode == 1 and "cfx: nada.txt:" in done.stderr and args is None


def test_cedit_takes_a_name_with_a_dash_as_a_name(store):
    (store / "-x").mkdir()
    done, args = _run_cedit(store, store, "-x")
    assert done.returncode == 0 and args == [f"W:{store}/-x"]


def test_the_launchers_say_which_exe_they_start(store, monkeypatch):
    monkeypatch.setattr(windows_shell, "_bin_dir", lambda: store)
    exe = r"C:\Users\O'Brien\Fluxa Code\FluxaCode.exe"
    (store / "cfx").write_text(windows_shell.sh_script(exe), encoding="utf-8")
    assert windows_shell._command_exe() == exe


@pytest.mark.parametrize("system, said", [("pt_BR.UTF-8", "Não achei um navegador"), ("en_US.UTF-8", "No browser was found")])
def test_without_a_browser_the_editor_says_so_and_ends(tmp_path, system, said):
    """A Linux without Chrome and without a default browser: the server used to wait for a
    window that never opened, saying nothing."""
    env = {k: v for k, v in os.environ.items() if k != "CONFIG_PATH"}
    env |= {"APPDATA": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path), "LC_ALL": system, "PYTHONIOENCODING": "utf-8"}
    code = ("import sys, webbrowser; sys.modules['webview'] = None; "
            "import desktop; desktop._find_browser = lambda: None; "
            "webbrowser.open = lambda url: False; desktop._open_window('http://127.0.0.1:1/')")
    root = Path(__file__).resolve().parent.parent
    done = subprocess.run([sys.executable, "-c", code], cwd=root, env=env, capture_output=True,
                          encoding="utf-8", timeout=60)
    assert done.returncode == 1 and said in done.stderr


def test_closing_the_window_ends_what_the_plugins_started(tmp_path):
    """The window closed: os._exit skips the server's lifespan, and with it the plugins'
    shutdown — Claude Code's and Codex's processes (a session of their own, on Linux) stayed."""
    env = {k: v for k, v in os.environ.items() if k != "CONFIG_PATH"}
    env |= {"APPDATA": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path)}
    marker = tmp_path / "shut-down"
    code = ("import sys; sys.modules['webview'] = None; import desktop, plugins; "
            "desktop._open_window = lambda url: None; "
            f"plugins.shutdown = lambda: open({str(marker)!r}, 'w').close(); desktop.main()")
    root = Path(__file__).resolve().parent.parent
    done = subprocess.run([sys.executable, "-c", code], cwd=root, env=env, capture_output=True,
                          text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert marker.exists()


def test_the_first_start_takes_the_data_of_the_code_editor(tmp_path):
    """Fluxa Code was Code Editor: its first start copies the old data folder (config,
    extensions, the connections' key) — not the log — and the old one stays for the old exe.
    Later starts leave the new folder alone."""
    old = tmp_path / "CodeEditor"
    (old / "plugins" / "livro").mkdir(parents=True)
    (old / "config.json").write_text('{"language": "en"}', encoding="utf-8")
    (old / "desktop.log").write_text("old log", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "CONFIG_PATH"}
    env |= {"APPDATA": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path)}
    start = [sys.executable, "-c", "import desktop"]  # what runs before the window: no window
    root = Path(__file__).resolve().parent.parent
    subprocess.run(start, cwd=root, env=env, check=True, capture_output=True, timeout=60)
    new = tmp_path / "FluxaCode"
    assert (new / "config.json").read_text(encoding="utf-8") == '{"language": "en"}'
    assert (new / "plugins" / "livro").is_dir() and not (new / "desktop.log").exists()
    assert (old / "config.json").exists()
    (new / "config.json").write_text("{}", encoding="utf-8")
    subprocess.run(start, cwd=root, env=env, check=True, capture_output=True, timeout=60)
    assert (new / "config.json").read_text(encoding="utf-8") == "{}"


@pytest.fixture
def installed(tmp_path):
    """The launchers as install.sh writes them, with an editor that only notes what it was given."""
    root = Path(__file__).resolve().parent.parent
    script = (root / "install.sh").read_text(encoding="utf-8")
    body, call, _ = script.rpartition("\nmain ")
    assert call, "install.sh no longer ends by calling main"
    app = tmp_path / "data" / "fluxa-code" / "current"
    (app / ".venv" / "bin").mkdir(parents=True)
    (app / ".venv" / "bin" / "python").write_text(f'#!/bin/sh\nshift\nprintf "%s\\n" "$@" > "{tmp_path}/args"\n')
    (app / ".venv" / "bin" / "python").chmod(0o755)
    env = {**os.environ, "HOME": str(tmp_path), "XDG_DATA_HOME": str(tmp_path / "data"),
           "XDG_CONFIG_HOME": str(tmp_path / "config"), "LANG": "C"}
    subprocess.run(["sh", "-c", body + "\ninstall_launchers"], env=env, check=True, capture_output=True, timeout=30)

    def opens(*args: str, cwd=tmp_path) -> tuple[int, list[str]]:
        noted = tmp_path / "args"
        noted.unlink(missing_ok=True)
        done = subprocess.run([str(tmp_path / ".local" / "bin" / "cfx"), *args], env=env, cwd=cwd,
                              capture_output=True, text=True, timeout=30)
        deadline = time.time() + 5
        while done.returncode == 0 and not noted.exists() and time.time() < deadline:
            time.sleep(0.05)  # cfx lets the terminal go before the editor starts
        time.sleep(0.05)
        return done.returncode, noted.read_text().split("\n")[:-1] if noted.exists() else []

    return tmp_path / "data" / "applications", opens


@pytest.mark.skipif(os.name == "nt", reason="the Linux package's launchers")
def test_linux_opens_the_companys_links_with_the_editor(installed):
    menu, opens = installed
    entry = (menu / "fluxa-code-link.desktop").read_text()
    assert "MimeType=x-scheme-handler/fluxa-code;" in entry and "NoDisplay=true" in entry and "/cfx\" %u" in entry
    link = "fluxa-code://ligar?cofre=https%3A%2F%2Fcofre.empresa.com"
    assert opens(link) == (0, [link])
    assert opens(link, "--integrate", "") == (0, [link])  # nothing else that came with it
    assert opens("nada.txt")[0] == 1  # what isn't a link is still a path
    assert opens(".") == (0, [str(menu.parent.parent)])
