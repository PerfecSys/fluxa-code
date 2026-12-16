"""The README's screenshots: docs/screenshots/{editor,git,conflicts,settings}.png here and
docs/screenshots/document.png in the extensions' repository (fluxa-code-plugins, beside this one,
or where FLUXA_CODE_PLUGINS says). The editor in its dark theme, in English (both READMEs show
the same files), on a sample project with a little git history.

    uv run python scripts/screenshots.py

Linux only. The server runs in a user namespace of its own (unshare: no sudo) where the project is
/home/ana/notes-app, the machine is "notes" and the terminal's prompt is ana's: no path, user or
machine of whoever takes them ends up in a picture. The browser (Playwright's Chromium) stays
outside. Each picture is checked for those before it is saved — still look at them.
"""

import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
PLUGINS = Path(os.environ.get("FLUXA_CODE_PLUGINS") or ROOT.parent / "fluxa-code-plugins").resolve()
OUT = ROOT / "docs" / "screenshots"
SIZE = {"width": 1400, "height": 900}
SHOWN_PLUGINS = "claude-code,lm-studio,documentos,bancos,leitura"
AUTHOR = {"GIT_AUTHOR_NAME": "Ana Souza", "GIT_AUTHOR_EMAIL": "ana@example.com",
          "GIT_COMMITTER_NAME": "Ana Souza", "GIT_COMMITTER_EMAIL": "ana@example.com"}
# what must not show in a picture: this machine's, whoever runs the script
SECRETS = {Path.home().name, socket.gethostname(), "/tmp", "pytest", "claude-1000"}

MODELS = '''"""The notes a user keeps: a title, the text and the tags that group them."""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Note:
    id: int
    title: str
    body: str = ""
    tags: list[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)

    def summary(self, width: int = 60) -> str:
        """The first line of the body, cut to `width` characters."""
        first = self.body.strip().splitlines()[0] if self.body.strip() else ""
        return first if len(first) <= width else first[: width - 1] + "…"

    def has_tag(self, tag: str) -> bool:
        return tag.casefold() in (t.casefold() for t in self.tags)


class NoteStore:
    """Notes in memory, by id. A real app would keep them in SQLite."""

    def __init__(self) -> None:
        self._notes: dict[int, Note] = {}
        self._next_id = 1

    def add(self, title: str, body: str = "", tags: list[str] | None = None) -> Note:
        note = Note(self._next_id, title, body, tags or [])
        self._notes[note.id] = note
        self._next_id += 1
        return note

    def get(self, note_id: int) -> Note | None:
        return self._notes.get(note_id)

    def remove(self, note_id: int) -> bool:
        return self._notes.pop(note_id, None) is not None

    def with_tag(self, tag: str) -> list[Note]:
        return [n for n in self._notes.values() if n.has_tag(tag)]

    def count(self) -> int:
        return len(self._notes)
'''

API = '''"""The notes over HTTP."""

from fastapi import FastAPI, HTTPException

from .models import NoteStore

app = FastAPI(title="Notes")
store = NoteStore()


@app.post("/notes")
def create_note(title: str, body: str = "", tags: list[str] | None = None):
    note = store.add(title, body, tags)
    return {"id": note.id}


@app.get("/notes")
def list_notes(tag: str | None = None):
    notes = store.with_tag(tag) if tag else list(store._notes.values())
    return [{"id": n.id, "title": n.title, "summary": n.summary()} for n in notes]


@app.delete("/notes/{note_id}")
def delete_note(note_id: int):
    if not store.remove(note_id):
        raise HTTPException(404, "No such note")
    return {"deleted": note_id}
'''

API_CHANGE = ('@app.delete("/notes/{note_id}")', '''@app.get("/notes/{note_id}")
def get_note(note_id: int):
    note = store.get(note_id)
    if not note:
        raise HTTPException(404, "No such note")
    return {"id": note.id, "title": note.title, "body": note.body, "tags": note.tags}


@app.delete("/notes/{note_id}")''')

ROADMAP = """# Roadmap

## Next

1. **Search** by tag and by text, with the results highlighted.
2. **Sync** between devices through the API.
3. A **dark theme** for the page.

## Later

- Share a note by link.
- Attach images to a note.
"""

FILES = {
    "notes_app/__init__.py": '"""Notes: a small API to keep notes."""\n',
    "notes_app/models.py": MODELS,
    "notes_app/api.py": API,
    "docs/roadmap.md": ROADMAP,
    "README.md": "# Notes\n\nA small API to keep notes, with tags.\n\n    uvicorn notes_app.api:app --reload\n",
    "app.js": "const list = document.querySelector('#notes');\n\nexport async function load(tag) {\n"
              "  const answer = await fetch(tag ? `/notes?tag=${tag}` : '/notes');\n"
              "  list.replaceChildren(...(await answer.json()).map((n) => {\n"
              "    const item = document.createElement('li');\n    item.textContent = n.title;\n"
              "    return item;\n  }));\n}\n",
    "schema.sql": "CREATE TABLE notes (\n  id INTEGER PRIMARY KEY,\n  title TEXT NOT NULL,\n  body TEXT,\n"
                  "  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP\n);\n\nCREATE TABLE tags (\n"
                  "  note_id INTEGER REFERENCES notes (id),\n  tag TEXT NOT NULL\n);\n",
}


def git(project: Path, *args: str, ago: int = 0) -> None:
    when = f"@{int(time.time()) - ago} +0000"
    env = {**os.environ, **AUTHOR, "GIT_CONFIG_GLOBAL": str(project.parent / ".gitconfig"),
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}
    subprocess.run(["git", *args], cwd=project, env=env, check=True, capture_output=True)


def make_project(ana: Path) -> Path:
    """ana's home: the project with its history, a change not committed, a branch to merge."""
    project = ana / "notes-app"
    (ana / ".gitconfig").write_text("[user]\n\tname = Ana Souza\n\temail = ana@example.com\n"
                                    "[init]\n\tdefaultBranch = main\n", encoding="utf-8")
    # the terminal's bash -i: ana at notes, wherever it is run (inside, everyone is "root")
    prompt = "PS1='\\[\\e[1;32m\\]ana@notes\\[\\e[0m\\]:\\[\\e[1;34m\\]\\w\\[\\e[0m\\]$ '\n"
    for rc in (".bashrc", ".bash_profile"):
        (ana / rc).write_text(prompt, encoding="utf-8")
    for name, text in FILES.items():
        path = project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    models = project / "notes_app" / "models.py"
    with_case = MODELS.replace("return tag.casefold() in (t.casefold() for t in self.tags)", "return tag in self.tags")
    git(project, "init", "-q")
    models.write_text(with_case.split("\n    def count")[0], encoding="utf-8")
    git(project, "add", "-A")
    git(project, "commit", "-qm", "Initial notes service", ago=60 * 60 * 26)
    models.write_text(with_case, encoding="utf-8")
    git(project, "commit", "-qam", "Count the notes", ago=60 * 60 * 3)
    models.write_text(MODELS, encoding="utf-8")
    git(project, "commit", "-qam", "Compare tags without case", ago=60 * 4)
    # a branch from before that commit, changing the same line: the merge stops on it
    git(project, "checkout", "-qb", "feature/tags", "HEAD~1")
    models.write_text(with_case.replace("return tag in self.tags",
                                        "return tag.strip().lower() in (t.lower() for t in self.tags)"),
                      encoding="utf-8")
    git(project, "commit", "-qam", "Ignore spaces around a tag", ago=60 * 2)
    git(project, "checkout", "-q", "main")
    (project / "notes_app/api.py").write_text(API.replace(*API_CHANGE), encoding="utf-8")
    return project


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_server(casa: Path, port: int, token: str, log) -> subprocess.Popen:
    """The editor's server where /home is `casa` (with ana's home, and the real one where the
    repositories and the venv are) and the machine is "notes"."""
    real = Path.home()
    (casa / real.name).mkdir(exist_ok=True)
    config = Path("/home/ana/.config/fluxa-code")
    env = {**os.environ, "HOME": "/home/ana", "USER": "ana", "LOGNAME": "ana", "SHELL": "/bin/bash",
           "CE_TOKEN": token, "CONFIG_PATH": str(config / "config.json"),
           "CE_PLUGINS_DIR": str(config / "plugins"), "CE_MANAGED": str(config / "managed.json"),
           "CE_BUILTIN_PLUGINS_DIR": str(PLUGINS / "plugins"), "CE_BUILTIN_PLUGINS": SHOWN_PLUGINS,
           "CLAUDE_CONFIG_DIR": "/home/ana/.claude", "GIT_CONFIG_GLOBAL": "/home/ana/.gitconfig",
           "GIT_CONFIG_NOSYSTEM": "1", **AUTHOR}
    script = ('mount --rbind "$REAL" "$CASA/$NAME" && mount --rbind "$CASA" /home && hostname notes && '
              'cd /home/ana && exec "$PY" -m uvicorn main:app --app-dir "$BACKEND" --host 127.0.0.1 --port "$PORT"')
    env.update(REAL=str(real), CASA=str(casa), NAME=real.name, PY=sys.executable,
               BACKEND=str(ROOT / "backend"), PORT=str(port))
    return subprocess.Popen(["unshare", "-r", "-m", "-u", "--", "sh", "-c", script],
                            env=env, stdout=log, stderr=subprocess.STDOUT)


def wait_up(url: str, token: str) -> None:
    deadline = time.time() + 30
    while time.time() < deadline:
        try:
            if httpx.get(f"{url}/api/config", headers={"Authorization": f"Bearer {token}"}, timeout=2).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.3)
    raise RuntimeError("the editor's server didn't come up")


def shot(page: Page, path: Path) -> None:
    """The picture, once nothing of this machine's is on the page."""
    text = page.evaluate("document.body.innerText")
    found = [s for s in SECRETS if s and s in text]
    if found:
        raise RuntimeError(f"{path.name}: the page shows {found}")
    page.wait_for_timeout(400)
    path.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(path))
    print("saved", path.relative_to(path.parents[2]))


def signed_in(route) -> None:
    """The Claude Code panel as it opens for someone signed in: this machine's account never shows."""
    route.fulfill(json={"claude": True, "path": "/usr/local/bin/claude", "wsl": None, "version": "2.1.0 (Claude Code)",
                        "auth": {"loggedIn": True, "email": None, "plan": None, "method": None}})


def open_file(page: Page, name: str) -> None:
    page.locator(f".ce-filetree-body >> text={name}").first.click()
    page.wait_for_timeout(500)


def main() -> None:
    if sys.platform != "linux":
        sys.exit("Linux only (the server runs in a user namespace)")
    base = Path(tempfile.mkdtemp(prefix="fluxa-shots-"))
    casa = base / "casa"
    ana = casa / "ana"
    config = ana / ".config" / "fluxa-code"
    config.mkdir(parents=True)
    (ana / ".claude").mkdir()
    project = make_project(ana)
    (config / "config.json").write_text(json.dumps({
        "workspaceRoot": "/home/ana/notes-app", "recentFolders": ["/home/ana/notes-app"], "language": "en",
        "theme": "dark", "checkUpdates": False}), encoding="utf-8")
    (config / "ui-storage.json").write_text(json.dumps({"ce-show-assistant": "true"}), encoding="utf-8")
    port, token = free_port(), secrets.token_urlsafe(16)
    url = f"http://127.0.0.1:{port}"
    log = (base / "server.log").open("w")
    server = start_server(casa, port, token, log)
    try:
        wait_up(url, token)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport=SIZE, base_url=url, locale="en-US")
            page.route("**/api/plugins/claude-code/available", signed_in)
            page.goto(f"{url}/?token={token}")
            page.wait_for_selector(".ce-sidebar-tab")
            page.wait_for_timeout(1500)
            try:
                scenes(page, project, ana)
            except Exception:
                # what the window showed when it went wrong (SHOTS_FAILURE: where to keep it)
                page.screenshot(path=os.environ.get("SHOTS_FAILURE") or "screenshots-failure.png")
                raise
            browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        log.close()
        if os.environ.get("SHOTS_LOG"):
            shutil.copy(base / "server.log", os.environ["SHOTS_LOG"])
        shutil.rmtree(base, ignore_errors=True)


def scenes(page: Page, project: Path, ana: Path) -> None:
    # the editor: the tree, a Python file, the terminal, the Claude Code panel
    open_file(page, "notes_app")
    open_file(page, "api.py")
    open_file(page, "models.py")
    page.keyboard.press("Control+`")
    page.wait_for_selector(".xterm")
    page.wait_for_timeout(1500)
    page.locator(".CodeMirror").first.click()
    page.evaluate("""() => { const cm = document.querySelector('.CodeMirror').CodeMirror;
        cm.setCursor({ line: 17, ch: 8 }); cm.scrollTo(null, 0); }""")
    shot(page, OUT / "editor.png")

    # Git: the change with its diff, and the history
    page.keyboard.press("Control+`")
    page.keyboard.press("Control+Shift+G")
    page.wait_for_timeout(800)
    page.locator(".ce-git-file", has_text="api.py").first.click()
    page.wait_for_timeout(800)
    shot(page, OUT / "git.png")

    # a document in the visual editor (the extensions' Documentos)
    page.locator(".ce-sidebar-tab").first.click()
    open_file(page, "docs")
    open_file(page, "roadmap.md")
    page.evaluate("localStorage.setItem('ce-book-paper', 'dark')")  # the page in the dark, too
    page.get_by_role("button", name="Visual", exact=True).click()
    page.wait_for_selector(".ProseMirror", timeout=10000)
    page.wait_for_timeout(1000)
    shot(page, PLUGINS / "docs" / "screenshots" / "document.png")

    # Settings
    page.keyboard.press("Control+,")
    page.wait_for_selector(".ce-settings")
    page.wait_for_function("!document.querySelector('.ce-settings').innerText.includes('…')", timeout=10000)
    shot(page, OUT / "settings.png")
    page.keyboard.press("Escape")

    # a merge with a conflict, resolved in the editor
    merge = subprocess.run(["git", "merge", "-q", "feature/tags"], check=False, cwd=project, capture_output=True,
                           env={**os.environ, **AUTHOR, "GIT_CONFIG_GLOBAL": str(ana / ".gitconfig"),
                                "GIT_CONFIG_NOSYSTEM": "1"})
    if merge.returncode == 0:
        raise RuntimeError("the merge went through: there is no conflict to show")
    page.reload()
    page.wait_for_selector(".ce-sidebar-tab")
    page.wait_for_timeout(1500)
    page.keyboard.press("Control+Shift+G")
    page.wait_for_timeout(800)
    page.locator(".ce-tab", has_text="models.py").first.click()
    page.wait_for_timeout(1000)
    page.evaluate("""() => { const cm = document.querySelector('.ce-editor-group-active .CodeMirror').CodeMirror;
        const line = cm.getValue().split('\\n').findIndex((l) => l.startsWith('<<<<<<<'));
        cm.scrollTo(null, Math.max(0, cm.heightAtLine(line, 'local') - 420)); }""")
    shot(page, OUT / "conflicts.png")


if __name__ == "__main__":
    main()
