# Fluxa Code: development

*Leia em [português](development.pt-BR.md).*

## Extensions

An extension is a folder with a `plugin.json` — plain ES JavaScript and, if you want, Python:

```json
{
  "id": "my-extension",
  "name": "My extension",
  "version": "1.0.0",
  "frontend": "index.js",
  "styles": ["style.css"],
  "backend": "backend.py",
  "fluxaCode": ">=1.0",
  "requires": ["documentos>=1.0"]
}
```

- `fluxaCode` says which versions of the editor the extension works with (`">=1.0"`, `">=1.0, <2"`), and
  each item of `requires` which versions of that extension (`"documentos"` alone: any). An extension
  for another version of the editor doesn't install; one whose requirement is too old doesn't load,
  and Extensions says why.
- `index.js` exports `activate(ctx)` and registers what it adds: sidebar tabs, editors for a file
  type, palette commands, buttons in the editor's header, panels beside it and what to do when a file
  opens (the full list is in `frontend/plugins.js`). `ctx.app` gives the open folder, the files,
  `openFile`, `toast`, `prompt`, `confirm`…
- its page runs under the editor's rules (`PAGES`, in `backend/guard.py`): scripts come from the extension's
  own folder — none written in the HTML, no `eval`, none from another site — and what it needs from the
  internet, its `backend.py` asks for.
- `"claude": "folder"` in `plugin.json` points at a Claude Code plugin (`.claude-plugin/plugin.json`
  and `skills/<name>/SKILL.md`) that goes to the editor's Claude Code with `--plugin-dir` — as the
  Databases' skills do.
- `backend.py` exposes a FastAPI `router`, served at `/api/plugins/<id>/`; the extension's files live
  at `/plugins/<id>/`. An `agent_tools()` in the backend gives tools to the assistants (the editor's own
  MCP server, `backend/routers/mcp.py`; see `backend/plugins.py`): read-only ones run at once, the
  others ask in the panel.
- An assistant in the right-hand column: `ctx.registerAssistant` (Claude Code, Codex, LM Studio) — the switch
  at its top lists them; the pieces they share are the editor's (`frontend/components/assistant`:
  `renderMarkdown`, `DiffView`). A backend's `shutdown()` runs when the editor closes.
- A panel under a file's editor: `ctx.registerEditorPanel` (the databases' results);
  `ctx.app.editorState()` gives the code editor's text, cursor and selection.
- Another way to edit a file: `ctx.registerEditor` (Documents' visual editor). `ctx.app.editorInsert(text)`
  puts text at the cursor of whatever is on screen: the code editor, or the extension's own, when it
  fills `insertRef`.
- Before files close: `ctx.registerCloseGuard` can ask something and keep the tabs (the databases, with
  a transaction waiting for its commit).
- The code editor of a file type: `ctx.registerFormatter` (the *Format*), `ctx.registerCodeEditorExtension`
  (the file's CodeMirror, for autocomplete or keys), `ctx.registerCodeEditorMenu` (right-click items)
  and `ctx.registerSettingsSection` (a section in Settings; `ctx.app.openSettings(section)` opens it).
- **Where they live**: in `%APPDATA%\FluxaCode\plugins` (Windows) or `~/.config/FluxaCode/plugins` —
  the editor comes with none. *Settings → Extensions* (or *View → Extensions…*) turns each one on and
  off, installs from a `.zip` and opens that folder. The free ones (Documents, Reading, Bible,
  Databases, Claude Code, Codex, LM Studio) are in [fluxa-code-plugins](https://github.com/PerfecSys/fluxa-code-plugins), each version a `.zip`
  of its own; `./scripts/install_plugin.sh <id>` installs one from that repository beside this one.
- **Available** (*Settings → Extensions → Available*): what an extension source has for this editor —
  the company's Portal (Fluxa Enterprise), signed in with the person's own user; the newest version that
  fits the editor (its `fluxaCode`), installed with what it requires first, each `.zip` checked against
  its SHA-256. The keys stay beside the config, never the password; the protocol a source speaks is in
  `backend/plugin_sources.py`. With a project open and no extensions installed, the empty editor offers an **Extensions** button.
- A broken extension shows up with its error in *Extensions*; the editor keeps working.

## Running (desktop)

Build the executable (requires Python installed on Windows; run it from WSL):

```bash
./scripts/build_windows.sh
```

The exe lands in `C:\Users\<you>\fluxa-code-build\dist\FluxaCode.exe`. Double-click: it starts the
embedded server on a free port and opens the window (native WebView2; falls back to Edge/Chrome in app
mode if needed).

- The app's config: `%APPDATA%\FluxaCode\config.json` (log in `desktop.log` beside it). What the
  window keeps — open tabs, panel widths, the bars' buttons — lives in `ui-storage.json` beside it: the
  exe's WebView2 forgets its own storage on closing
- `./scripts/build_windows.sh teste` makes `FluxaCodeTeste.exe` beside it, with its own data folder
  (`%APPDATA%\FluxaCodeTeste`), its own entry in the Windows menu and the `cfx-teste` command: the
  editor as a new user gets it, without your extensions or your settings
- For the AI: open LM Studio and turn on the local server (port 1234)
- Debug: `FluxaCode.exe --server-only` starts only the server at `http://127.0.0.1:8123`
- **Windows menu**: in Settings, *Show "Open with Fluxa Code" in the Windows menu* — right-clicking a
  folder (or a file: it opens the project around it and the file) opens the editor there. Each window
  keeps its own folder. On Windows 11 it sits under *Show more options* (or Shift + right-click).
  `FluxaCode.exe <folder or file>` does the same from the command line.
- **`cfx .`**, like VS Code's `code .`: in Settings, *Open from the terminal with "cfx ."* puts
  `%LOCALAPPDATA%\FluxaCode\bin` on the user's PATH, with `cfx.cmd` (PowerShell, cmd) and `cfx`
  (WSL, Git Bash). In WSL the folder opens as `\\wsl.localhost\<distro>\…`, with the terminal inside
  the distro. `cfx` alone opens the last folder; `cfx file` opens its project and the file. It
  applies to terminals opened after turning it on (the test build uses `cfx-teste`).
- **A new version**: when the editor opens it asks GitHub for the latest release (switch it off in
  *Settings → General → Updates*); a newer one shows in the status bar, and a click opens the download page.

## Installers

Neither carries an extension: each person installs the ones they want.

**Windows** — `./scripts/build_windows.sh instalador` (needs `makensis` 3.09, the one GitHub uses:
Ubuntu 24.04's `sudo apt install nsis`; a newer Ubuntu has 3.10, which the build refuses — there,
open Ubuntu 24.04's `nsis` and `nsis-common` packages with `dpkg -x` and put their `usr/bin` first
in `PATH`, with `NSISDIR` at their `usr/share/nsis`) makes `dist\FluxaCode-Setup-<version>.exe`, from `scripts/windows_installer.nsi`:

- installs per user, without administrator, in `%LOCALAPPDATA%\Programs\Fluxa Code`, with a Start
  menu shortcut and an entry in *Installed apps*; the exe goes as a folder (onedir), which opens in
  ~1 s, against ~3 s for the single exe, which unpacks into `%TEMP%` every time
- check boxes for the desktop shortcut, the Explorer menu and `cfx` — the installer calls
  `FluxaCode.exe --integrate link,menu,command`, the same code as Settings; `link` always goes: it makes
  this editor the one that opens `fluxa-code://` links (HKCU, `backend/windows_shell.py`). The uninstaller
  turns them all off and keeps `%APPDATA%\FluxaCode` (config, extensions)
- with the editor open, it asks you to close it (in `/S`, silent, it exits with code 2 without touching anything)

**Linux** — `./scripts/build_linux.sh` makes `dist/fluxa-code-linux.tar.gz` and `dist/install.sh`,
which go side by side in a GitHub release. Whoever installs runs, without `sudo`:

```bash
curl -fsSL https://github.com/PerfecSys/fluxa-code/releases/latest/download/install.sh | sh
sh install.sh fluxa-code-linux.tar.gz   # from a package already downloaded
sh ~/.local/share/fluxa-code/current/install.sh --uninstall
```

The editor goes to `~/.local/share/fluxa-code`, each version in a folder and `current` pointing at
the active one (a failed update leaves the previous one); [uv](https://docs.astral.sh/uv/) (installed
if missing) puts Python 3.12 and the packages in a venv of its own — independent of the
distribution's Python. `cfx` goes to `~/.local/bin`, the editor enters the applications menu and opens the `fluxa-code://` links.
The window is Chrome, Chromium or Edge in app mode (without them, a tab of the default browser, and
the editor ends a few seconds after it is closed); the config
lives in `~/.config/FluxaCode` (log in `desktop.log` beside it). Running it again updates (with the
editor closed). `CE_PACKAGE_URL` changes where the package comes from. Tested on Ubuntu 22.04 and
Fedora 44 (clean containers) and with a window under WSLg.

## Publishing a version

The installers that people download are built by GitHub (`.github/workflows/release.yml`), from
the version's tag — never on a developer's computer:

1. The version in `pyproject.toml` (and `uv lock`) and what's new in it in `.github/release-notes.md`, in
   both languages, committed.
2. `git tag -a vX.Y.Z -m "Fluxa Code X.Y.Z"` and `git push origin vX.Y.Z` — the tag must match the
   version and be on a commit of `main`, or the run stops.
3. *Actions → Release* builds the Windows installer, signed by PerfecSys LLC, and the Linux package, checks
   each one (the packaged server answers, and only with the window's secret; `install.sh` installs the package;
   the installer installs, with every program signed, and uninstalls) and leaves a **draft** release with the files, their
   `SHA256SUMS.txt` (the Windows installer also as `FluxaCode-Setup.exe`, a name that is the same in every
   version, for a page to link to) and, in a public repository, an attestation of where they were built.
4. Before *Publish release*: download and install it; send the installer to
   [VirusTotal](https://www.virustotal.com) and put the link in the notes (there is a comment there
   saying where). A published release's files never change: a fix is a new version.
5. *Publish release* also takes the same files to
   [PerfecSys_FC_Releases](https://github.com/PerfecSys/PerfecSys_FC_Releases) (the
   `publish-public-release` job), after checking each one's sum and attestation. A release there is never
   replaced.

*Actions → Release → Run workflow*, on `main`, makes the same build without a release, signed too — the
files stay in the run's artifacts for 7 days, for a test. On another branch it stops at the signing. The notes
come from `.github/release-notes.md`.

**The signature** is Azure Artifact Signing's (account `PerfecSys`, profile `PerfecSys-Public`), made by
`scripts/windows_signatures.ps1`: what PyInstaller leaves unsigned, the uninstaller and the installer; what
comes signed by Microsoft or Python stays as it is. There is no password: Azure has to trust this repository's jobs in
GitHub's `release` environment, which takes only `main` and `v*` tags and holds the three Azure ids as variables
(`AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`). The `public-release` environment, for `v*` tags
only, holds `FC_RELEASES_TOKEN`, a token that only needs to write to PerfecSys_FC_Releases. An installer built on your
computer is not signed.

## Development

Dependencies are managed by [uv](https://docs.astral.sh/uv/):

```bash
uv sync --group dev                      # creates/updates the .venv (with the test tools)
uv run python desktop.py --server-only   # starts the server at http://127.0.0.1:8123
CE_BUILTIN_PLUGINS_DIR=../fluxa-code-plugins/plugins uv run python desktop.py --server-only   # with the free extensions
```

Open `http://localhost:8123` in the browser. The frontend has no build step — edit the files in
`frontend/` and reload the page.

Tests — the editor's in `tests/` (each extension's lives with it, in its repository); `tests/e2e` drives the editor
in a real browser (Playwright's Chromium: `uv run python -m playwright install chromium` once).
`scripts/check_i18n.py` checks that every message exists in both languages. GitHub Actions runs all of
it on each push (`.github/workflows/ci.yml`).

```bash
uv run pytest tests --ignore=tests/e2e -q    # the backend
uv run pytest tests/e2e -q                   # the editor in the browser
```

The README's screenshots come from `uv run python scripts/screenshots.py` (Linux): the editor in its
dark theme, on a sample project made for them.

`uv.lock` holds the versions of every build: the Linux package installs them with uv, and the
**Windows build** — `scripts/build_windows.sh` and the release workflow alike — exports them for
the Windows Python's pip (`uv export --group windows-build`, with PyInstaller and
`pywinpty`/`pywebview`, which only exist on that platform). The same Python (3.14.10, checked by
`build_windows.sh`) and the same makensis (3.09, checked by `windows_installer.nsi`) on both
sides; the local installer comes from the commit, as GitHub's, with the same LF line endings
(`.gitattributes`: GitHub's Windows checkout would otherwise make them CRLF).

The development server (`desktop.py --server-only`) has no secret unless `CE_TOKEN` gives one — then
open `http://127.0.0.1:8123/?token=<CE_TOKEN>`; the other two checks always hold.

## Layout

```
backend/           FastAPI: fs, search, git, exec, terminal (PTY/ConPTY), mcp (the extensions' tools for the
                   assistants), spell (checker), plugins (loads the extensions), version (the release check),
                   vault (the editor connected to the company's vault), guard (only the editor's window talks
                   to the server), access (signing in), remote and hands (the assistants on the company's
                   server), company (where the company's servers are), plugin_sources (where extensions come
                   from), restart (the button that opens the editor again)
frontend/          FluxaWay (pure ESM, no bundler) + vendored assets (CodeMirror, xterm, JSHint,
                   Prettier, pt-BR dictionary); plugins.js receives what the extensions register
tests/             the backend's tests; tests/e2e the editor in a browser (Playwright)
desktop.py         Desktop entry point: embedded uvicorn + native window
scripts/build_windows.sh     Build of FluxaCode.exe through PyInstaller (called from WSL); `instalador`: the NSIS setup
scripts/build_linux.sh       The Linux package (.tar.gz) that install.sh installs
install.sh                   The Linux installer (per user, no sudo)
scripts/install_plugin.sh    Installs an extension (a free one by its id, or a folder) into your extensions folder
scripts/vendor_dictionaries.py  Updates the spell checker's pt-BR dictionary (Python, no npm)
scripts/vendor_editor_libs.py  CodeMirror's addons and modes and Prettier (same)
```
