# Fluxa Code

*Leia em [português](README.pt-BR.md).*

A light, local desktop code editor: a **FastAPI** backend and a **[FluxaWay](https://github.com/skysegbr/FluxaWay)** frontend (no JavaScript build step), packed into a single `FluxaCode.exe` for Windows, with an installer for Linux. The AI assistant is **your own Claude Code** or **your own Codex** (as in VS Code), or a local model in **LM Studio** — extensions, as are documents, databases and the Bible: the editor comes without them, and each person installs the ones they want ([fluxa-code-plugins](https://github.com/PerfecSys/fluxa-code-plugins)).

![The editor: the file tree, a Python file, the integrated terminal and the Claude Code panel](docs/screenshots/editor.png)

## Features

- **Editor** (CodeMirror): syntax highlighting for ~25 languages (Python, JavaScript/TypeScript, HTML,
  CSS, SQL, YAML, TOML, INI, PowerShell, PHP, Lua, Go, Rust, Java, C#…), autocomplete (the file's
  words + keywords), **inline lint** (Python through ruff — or pyflakes —, JavaScript and CSS
  through the parsers Format uses, JSON, YAML, SQL), **Format** (`Shift+Alt+F`: Python by ruff,
  JavaScript/TypeScript/CSS/HTML by Prettier, SQL, JSON), several tabs, a session that persists;
  **multiple cursors** (`Ctrl+D` next occurrence, `Ctrl+Shift+L` all of them, `Ctrl+Alt+↑↓`, `Alt`/`Ctrl` + click), move (`Alt+↑↓`), copy
  (`Shift+Alt+↑↓`) and delete (`Ctrl+Shift+K`) lines, **code folding** (the arrow in the gutter,
  `Ctrl+Shift+[` `]`, Edit → Fold all), **find and replace** in the file (`Ctrl+F` / `Ctrl+H`: case,
  whole word, regular expression, every match marked in the text and on the scrollbar), `Ctrl+G` goes
  to a line, **Go to symbol** (`Ctrl+Shift+O`: functions, classes, headings, keys, SQL objects…), the
  cursor's line highlighted, trailing spaces marked and column rulers (Settings → Editor); **split
  editor** (`Ctrl+\`, or *Open to the side* in a tab's right-click menu; `Ctrl+1`, `Ctrl+2` switch
  groups); tabs drag between groups, pin, and have a menu (close the others, those to the right, copy
  path); **snippets** by Tab (`def`, `class`, `for`, `fn`, `sel`… in Python, JavaScript/TypeScript,
  HTML, CSS, SQL, shell, Go and Rust, with fields to fill in, also in the autocomplete list); the
  right-click menu in the code has cut/copy/paste, **UPPER / lower / Title Case**, comment, format and
  whatever the extensions add. An **image** (png, jpg, gif, webp…) opens in a tab of its own, fitted or
  zoomed (`Ctrl` + wheel)
- **What changes outside the editor** (a terminal, Claude Code in another window, another program):
  the tree and the Git panel refresh by themselves, an open file without edits reloads, and one you
  are editing asks before replacing your text
- **Files**: a tree with drag & drop, create/rename/delete, copy the path (full or relative), reveal
  in the system's file manager, open with the default program; fuzzy QuickOpen (`Ctrl+P`), project-wide
  search (`Ctrl+Shift+F`: it leaves out what git ignores — logs, generated files — and says how many
  files that was, with a button to search them too; it reads files in UTF-8 and in Windows-1252, as
  Excel's CSV files)
- **Print** (*File → Print…* or `Ctrl+Alt+P`): what is on screen, through the system's print dialog
  (which also saves as PDF) — the code with colours and line numbers (or only the selection, from the
  right-click menu), a query's result as a report, the document as in the visual editor; with more
  than one, it asks which. In the tree, a PDF, .docx or
  .xlsx goes to the printer through its own program (right-click → *Print*). Extensions add what they
  print with `ctx.registerPrintable`
- **Git** (`Ctrl+Shift+G`): status in the tree, diff, stage/unstage, commit (or amend the last one),
  discard; the history with each commit's files and diff, switching and creating branches (local and
  remote), stash (save and pop); **merge** a branch into the current one and **pull with merge** when
  the branch has diverged, with the **conflicts resolved in the editor** (each block gets *Accept
  current / incoming / both*, the bar above the code counts the conflicts and marks the file resolved;
  the panel aborts or continues the merge); **blame** (each line's author in a column, from the palette
  or the code's right-click menu — a click opens the commit in the panel) and **clone a repository**
  (from the palette, or from the panel when no folder is open)
- **Integrated terminal** (`` Ctrl+` ``): PowerShell in Windows folders, bash **inside the distro** in
  WSL folders (`\\wsl.localhost\...`), following the workspace; several sessions in tabs (`+`,
  `` Ctrl+Shift+` ``), each with the shell you choose; **F5** runs the open file in the active session
  (`python3`/`python`, `bash`, `node`, PowerShell, Go, Lua…)
- **Claude Code** (an extension, in the panel on the right, which `Ctrl+Alt+B` shows and hides): your own Claude Code, with your login and your plan — every
  edit and every command asks for permission in the panel, with the **diff**; *ask first*, *edit on
  its own* and *plan* modes; `@` mentions a file, `/` uses a prompt, a pasted image goes along (see [fluxa-code-plugins](https://github.com/PerfecSys/fluxa-code-plugins))
- **Codex** (an extension, beside Claude Code at the top of the panel): your own
  Codex, with your login and your plan — what its sandbox doesn't allow asks in the panel, with the **diff**;
  the same modes, and its own plan mode (see [fluxa-code-plugins](https://github.com/PerfecSys/fluxa-code-plugins))
- **LM Studio** (an extension, beside Claude Code at the top of the panel):
  chat with the model loaded in LM Studio; read-only tools run at once, writes/commands ask for
  approval with a **diff**; its settings are in *Settings → LM Studio*
- **WSL2**: open Linux projects from the exe, VS Code Remote-WSL style (a shortcut in "Open folder…")
- **Documents** (an extension): any `.md` becomes a word-processor page, with
  a pt-BR spell checker and `Ctrl+F`; a **.docx** comes in as an editable document and goes back as .docx
- **Reading** (an extension): a reading mode for dyslexia in any `.md` —
  font, spacing, a glare-free background, a ruler, coloured syllables and reading aloud (see [fluxa-code-plugins](https://github.com/PerfecSys/fluxa-code-plugins))
- **Bible** (an extension): open translations in English and Portuguese,
  the Hebrew and Greek interlinear with Strong's, cross references, study notes — and Claude Code with
  the same sources for studies, devotionals and outlines (see [fluxa-code-plugins](https://github.com/PerfecSys/fluxa-code-plugins))
- **Databases** (an extension): **Oracle**, **PostgreSQL**, **MySQL/MariaDB**,
  **SQL Server** and **SQLite** connections, each one's structure and the results of a `.sql` under the
  editor, **autocomplete** of tables and columns and a configurable **SQL formatter**; Claude Code
  queries through the same connections (see [fluxa-code-plugins](https://github.com/PerfecSys/fluxa-code-plugins))
- **The company's vault** (*Settings → Vault*): the editor connected to the company's password vault
  ([Sear Steel](#the-companys-vault)) — your groups' database connections show in the *Databases* tab
  with no password staying on this computer, and the AI assistants get into each one with the account
  the administrator registered for them (see below)
- **Forms, reports and the Portal** for companies, with the conversion from Oracle Forms and Reports:
  Fluxa Enterprise, sold apart, installed as extensions (see below)
- **Extensions**: plugins without a build — a folder with a `plugin.json` adds tabs, editors, commands
  and backend routes (see below)
- **Settings** (`Ctrl+,`, *File → Settings…* or the gear): language (Portuguese or English);
  FluxaWay's looks — light/dark/system theme, accent colour (six palettes or one of your own) and design
  (FluxaWay, Bootstrap or Metallic, with seven metal finishes); the code's colours (always dark, or
  the theme's); the editor's font, tab size and line
  wrap (`Ctrl` + mouse wheel changes the font of the editor or terminal under the cursor), auto save,
  the terminal's shell and font, the extensions and what they bring (LM Studio; the SQL formatting and
  the Databases' autocomplete, under *SQL*), the **keyboard shortcuts** of the window, and a notice
  when a **new version** is out — every change applies at once. *Help → About Fluxa Code* shows the
  version installed

![The Git panel: a change with its diff and the history](docs/screenshots/git.png)

![A merge conflict resolved in the editor: Accept current / incoming / both on each block](docs/screenshots/conflicts.png)

![Settings: language, looks, updates](docs/screenshots/settings.png)

## Install

- **Windows**: download `FluxaCode-Setup-<version>.exe` from the [latest release](https://github.com/PerfecSys/fluxa-code/releases/latest) and run it. It
  installs for you alone, with no administrator, and offers the desktop shortcut, the Explorer menu and
  the `cfx` command. The installer has no code signature: the first time, Windows may warn (*More info →
  Run anyway*).
- **Linux**: `curl -fsSL https://github.com/PerfecSys/fluxa-code/releases/latest/download/install.sh | sh`, with no `sudo` (see
  [Installers](#installers)).
- The release's `SHA256SUMS.txt` checks the files downloaded.

The editor comes with no extensions. The free ones (Claude Code, Codex, Databases, Documents, Reading,
Bible, LM Studio) are in [fluxa-code-plugins' releases](https://github.com/PerfecSys/fluxa-code-plugins/releases), each one a `.zip`: download it and
install it in *Settings → Extensions → Install from a .zip*. In a company with Fluxa Enterprise, they
come from the company's Portal, in *Settings → Extensions → Available*.

## Fluxa Enterprise

The part for companies, licensed apart under a commercial contract. It runs inside Fluxa Code as
extensions, over the connections of the *Databases* tab. The company's IT gets the Portal and the
extensions from PerfecSys, and each person installs them in their own Fluxa Code, in *Settings →
Extensions → Available*, with their user at the Portal:

- **Reports**: a `.relatorio.yaml` with the query, the parameters, formatted columns, groups with
  subtotals, highlights and charts — built in a panel, with the paper preview beside it — that comes
  out printed, as PDF, Excel, Word or HTML.
- **Forms**: data-entry screens in a `.formulario.yaml` — lists, LOVs, master-detail, validations,
  triggers in the database's own SQL — with the real screen beside it, on the development data.
- **The Portal**: a server with login, in Docker, where people use the published forms and reports
  as their permissions allow. It is the company's extension store too: the free ones are for everyone,
  and the paid ones for whoever has a profile with them.
- **From Oracle Forms and Reports**: the XML that `frmf2xml` and `rwconverter` export becomes forms and
  reports, and what didn't fit stays marked for Claude Code to finish.

## The company's vault

In a company, who decides which database each person reaches — and what an AI assistant may see in it
— is the company, not the developer's machine. The editor connects to its vault (Sear Steel, which
speaks the protocol in `backend/vault.py`) and gets the database connections from it:

- **Connecting** (*Settings → Vault*): you give the vault's address; the editor shows a short code and
  opens the vault in the browser, where you sign in as always (password and second factor), check the
  code and approve. **The vault's password is never typed in the editor** — extensions run in it. What
  the editor keeps is a key of its own (`vault.json`, beside the config, read by the user only), which
  the vault turns off when the password changes, the account is disabled or the administrator says so.
- **The connections** of your groups show in the *Databases* tab, under *From the company's vault*, with
  their environment (production, staging, development). Nothing of them is written here, not even
  encrypted: where the database is and the password come from the vault when you connect, and the
  vault's history records who took which credential. Leaving the group takes the connection away; they
  can't be edited in the editor.
- **The assistant's account**: each vault connection has two sides — your account and the one the
  administrator registered for the AI assistants (read-only, on views with the personal data masked,
  say). Claude Code and Codex open their session with their account, never with yours; and a connection
  with no assistant's account (production, say) is one they don't reach, whatever you can do in it. The
  mask holds in the database, where nothing on this machine gets around it.

- **The company's policy**: the vault also says what this editor obeys (*Settings → Vault* shows the
  rules in force) — which extensions it doesn't turn on (an assistant the company doesn't use: it stays
  off, and its backend answers 403), whether the assistants reach only the vault's connections (never
  one you set up by hand), whether each query they run on a database asks you first, and how many rows
  a query gives them. The editor asks again every minute and keeps the last answer: with the vault out
  of reach, the last policy stands.
- **What a message must not carry**: the policy also names what the editor holds before an assistant
  gets it — detectors (a CPF, a card number, a key), the company's forbidden terms, and **rules the
  company writes itself**, a name and a regular expression each (the format of a customer code). The
  panel says which rule held the message; the vault's history gets the rule, never the text. The
  company's own rules hold on the way back too: the piece one of them finds is taken out of what a
  tool of the editor answers to an assistant (`backend/routers/mcp.py`), a mark with the rule's name
  stays in its place, and a call that would write that mark back is refused. The detectors and the
  terms do the same only when the policy takes the option (`prompt_rules_on_reads`): what is read is
  the machine's data, and with it every valid CPF of a file and every e-mail address of the code go.
  A private key goes from its first line to its last, and a term's mark never says which term. The line number a tool
  puts before each line is not content (the tool declares it, `prefix`), so a rule about digits
  doesn't eat it. A rule matches the text as it arrives — a net for what an assistant comes across,
  not a wall against a command that transforms what it prints. An expression the editor can't run — it doesn't compile, it takes
  more than 2 s on a text, the `regex` engine is missing — counts as broken: the message is held and
  the answer is withheld whole, naming the rule. What an assistant reads with its own tools, not the
  editor's (Claude Code's file tools on this machine), doesn't pass here.
- **The company's skills**: the company writes in its vault how something is done there, for the AI
  assistants — the format of a commit message, the steps of a delivery — for everyone or for some
  groups. The editor asks for yours every minute (*Settings → Vault* shows them) and gives them to any
  assistant that has the editor's tools, through one of the editor's own, `empresa_skill`: the assistant
  gets each skill's name and the line that says what it is for, is told to read the one that covers
  what you asked before it answers or acts, and reads the text when it does. Reading doesn't ask you.
  It works the same where the assistant runs on this machine and where it runs on the company's server:
  nothing is installed in the assistant, and a skill is text it reads — it runs nothing and grants
  nothing. The list goes in the server's instructions and in the tool's description, and the editor
  ends it itself at about 3,600 bytes (an assistant cuts either where it will: Claude Code at 4,096
  characters): the skills that don't fit are counted, and the tool called with no name lists them all.
  The company's own rules hold on a skill's line and text as on anything an assistant reads here, and
  the vault's history gets which skill was read, never its text (`backend/routers/mcp.py`).
- **What the assistants did** goes to the vault's history: each tool of an extension an assistant
  called — which assistant, which tool, on what connection, how many rows, whether the policy stopped it
  — and never the SQL nor what came back (`backend/routers/mcp.py`; a tool says what is worth noting in
  its result's `facts`).
- **The vault for everyone on a machine**: whoever administers the computer can put the vault's address
  in a file only they write — `/etc/fluxa-code/managed.json`, or `%PROGRAMDATA%\FluxaCode\managed.json`:
  `{"vault": "https://vault.yourcompany.com", "required": true}`. The editor then connects only to that
  vault and, with `required`, stays locked until someone connects: the window shows the connection alone
  and no extension answers. However the editor is started (the Explorer menu, `cfx`, a shortcut), it reads
  that file, and nothing the person sets moves it: on Windows the folder is the one Windows has for
  ProgramData, not the `%PROGRAMDATA%` variable. (The test build, `build_windows.sh teste`, reads its own:
  `%PROGRAMDATA%\FluxaCodeTeste\managed.json`.) That holds while the editor itself is out of the person's
  reach: today's installer is per user (`%LOCALAPPDATA%\Programs`, as VS Code's user installer), and an
  editor installed there is theirs to change.
- **What the person no longer does**: the vault's policy, or that same file of the machine, closes the
  terminal — and the commands run at the person's request — and installing extensions
  (`"terminal": false`, `"installExtensions": false`); the file also fixes the one folder the editor
  opens (`"workspace": "/work/app"`). The strictest of the two holds, and it is the editor's server that
  refuses: what is closed leaves the menus, but hiding a button is not what stops it.

What this governs is the way through the editor. Someone who has a database's password outside the
vault, runs an assistant straight in the terminal or uses an editor without that file still can — the
vault takes the password off the machine, gives the AI an account of its own and records its use; it
doesn't watch the computer.

### The editor on the company's server

For the rules to be the only way and not just the default, the editor leaves the person's machine: it
runs on a company's server, one instance per person, used from the browser. The code, the way to the
databases, the assistants and the editor's key at the vault then exist only there. The machine's file
says where it is served:

```json
{"vault": "https://vault.yourcompany.com", "required": true,
 "workspace": "/work", "terminal": false, "installExtensions": false,
 "server": {"url": "https://ana.code.yourcompany.com", "owner": "ana@yourcompany.com", "sessionHours": 12}}
```

- **Each browser signs in through the vault** (`backend/access.py`): the page shows a code, the person
  approves it at the vault with their own account (password and second factor) and that browser gets a
  session. With no session the server gives the page and the sign-in — nothing of `/api` answers. Only
  the `owner`'s account gets in; another account's approval is refused.
- **A session stands while the vault takes the editor's key** (and no longer than `sessionHours`):
  disconnecting the editor at the vault, disabling the account or changing its password puts out whoever
  is in within a minute.
- **The public address** is the reverse proxy's, with HTTPS; it must pass the `Host` and the WebSockets
  on. The editor listens in HTTP behind it (`uvicorn main:app --host 0.0.0.0`, from `backend/`).
- **The assistants' commands** come, by default, from the same user as the editor, and would reach
  what it keeps — the vault's key included. On a server it is another user that starts the assistants:
  `CE_ASSISTANT_RUN` is the command that launches them (the Claude Code and Codex extensions put it
  before their program), and the editor's folder is its alone. Fluxa Enterprise's image comes so.
- **What is still open**: the assistant's own credential, which a command of its reads; and nothing
  stops copying what is on the screen.

The Docker image (the editor, the extensions, Claude Code and Codex) is in Fluxa Enterprise.

### The assistants on the company's server

The other way round: the editor stays on the person's machine, with the project, and only the AI
assistants run on the company's server (`backend/remote.py`). The machine's file names the server:

```json
{"vault": "https://vault.yourcompany.com", "assistants": "https://assistants.yourcompany.com"}
```

- **Signing in**: when the editor opens, the person signs in to that server as it says — through the
  vault, with a code they approve there, or with a user and password of the server's own. The window
  waits for it; with the server out of reach it says so and asks again. The session lasts while the
  editor is open.
- **The conversation** with Claude Code — the messages, the approvals, the assistant's own
  login — happens there, under the company's check of every message. Nothing of the assistant is
  installed on the machine.
- **The project's files and the terminal** stay on the machine, which lends its hands through a
  connection it opens to the server (the server never reaches the person's machine). Reading goes
  ahead; editing, writing a file and running a command wait for the person's yes, seen by the machine
  itself and good for that call alone — unless the conversation is on *edit on its own*, or the
  command only reads or was allowed for good, by the machine's own reading of it. A call the server
  sends on its own is refused.
- **Whether an assistant is on** is the machine's: switched off here (by the person, or by the
  company's policy), it sends nothing to the server.

The package of that server, one per person, comes with Fluxa Enterprise.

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

## Security

The window is a page served by the editor's own server, which listens on `127.0.0.1` only — nobody on
the network reaches it. A page open in your browser runs on this machine too, so the server answers
only the editor's window (`backend/guard.py`):

- **a secret drawn at every start**: the window opens with it and keeps it in a cookie; a request or a
  terminal without it is refused — a site, another program, another user of the machine;
- **addressed to this machine**: a site that renames itself to `127.0.0.1` (DNS rebinding) still
  comes with its own name, and is refused;
- **from the editor's own page**: a request or a websocket from another site or another port is
  refused, even before the secret is looked at.

The editor itself goes out to the internet only to ask GitHub for a new version (*Settings → General →
Updates* turns it off). Everything else goes where you point it: git remotes, LM Studio, your databases,
the company's vault (if you connect one) and Claude Code, which is your own program. Your files, settings and connection passwords stay on your
computer (`%APPDATA%\FluxaCode`, `~/.config/FluxaCode`).

The development server (`desktop.py --server-only`) has no secret unless `CE_TOKEN` gives one — then
open `http://127.0.0.1:8123/?token=<CE_TOKEN>`; the other two checks always hold.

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
  `FluxaCode.exe --integrate menu,command`, the same code as Settings; the uninstaller turns both off
  and keeps `%APPDATA%\FluxaCode` (config, extensions)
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
distribution's Python. `cfx` goes to `~/.local/bin` and the editor enters the applications menu.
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
   version, or the run stops.
3. *Actions → Release* builds the Windows installer and the Linux package, checks each one (the packaged server answers, and only with the window's
   secret; `install.sh` installs the package) and leaves a **draft** release with the files, their
   `SHA256SUMS.txt` and, in a public repository, an attestation of where they were built.
4. Before *Publish release*: download and install it; send the installer to
   [VirusTotal](https://www.virustotal.com) and put the link in the notes (there is a comment there
   saying where). A published release's files never change: a fix is a new version.

*Actions → Release → Run workflow* makes the same build without a release — the files stay in the
run's artifacts for 7 days, for a test. The notes come from `.github/release-notes.md`.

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

## Layout

```
backend/           FastAPI: fs, search, git, exec, terminal (PTY/ConPTY), mcp (the extensions' tools for the
                   assistants), spell (checker), plugins (loads the extensions), version (the release check),
                   vault (the editor connected to the company's vault), guard (only the editor's window talks
                   to the server), access (signing in), remote and hands (the assistants on the company's
                   server)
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

## Main shortcuts

The window's shortcuts can be changed in **Settings → Shortcuts** (click the key and press the new
combination; the command palette shows each command's current key). The code editor's own keys
(multiple cursors, lines, folding) and `Ctrl+1…9` are fixed.

| Shortcut | Action |
|---|---|
| `Ctrl+P` / `Ctrl+Shift+P` | Go to file / command palette |
| `Ctrl+Shift+F` / `Ctrl+Shift+G` | Project search / Git panel |
| `Ctrl+F` / `Ctrl+H` / `Ctrl+G` | Find / replace / go to line in the file |
| `Ctrl+Shift+O` | Go to symbol (function, class, heading…) |
| `Ctrl+D` / `Ctrl+Shift+L` / `Ctrl+Alt+↑↓` | Multiple cursors: next occurrence / all / the line above and below |
| `Alt+↑↓` / `Shift+Alt+↑↓` / `Ctrl+Shift+K` | Move / copy / delete lines |
| `Ctrl+Shift+[` / `Ctrl+Shift+]` | Fold / unfold the block |
| `Shift+Alt+F` | Format the document |
| `Ctrl+S` / `Ctrl+Alt+S` | Save / save all |
| `Alt+W` / `Ctrl+Alt+←→` | Close tab / move between tabs |
| `Ctrl+\` / `Ctrl+1`, `Ctrl+2` | Split the editor / go to the group |
| `` Ctrl+` `` / `` Ctrl+Shift+` `` / `F5` | Integrated terminal / new session / run the file |
| `Ctrl+Alt+B` | Show / hide the assistant panel |
| `Ctrl+Alt+N` | New file |

## License

Fluxa Code is under the [Apache License 2.0](LICENSE) (see also [NOTICE](NOTICE)). What it carries
from third parties — libraries, fonts, the dictionary, the Bible texts — keeps its own license:
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Fluxa Enterprise is not part of this repository.
