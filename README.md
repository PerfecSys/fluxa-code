# Fluxa Code

*Leia em [português](README.pt-BR.md).*

A light, local desktop code editor for Windows and Linux. The AI assistant is **your own Claude Code** or
**your own Codex** (as in VS Code), or a local model in **LM Studio**. They are extensions, as are
documents, databases and the Bible: the editor comes without them, and each person installs the ones
they want.

![The editor: the file tree, a Python file, the integrated terminal and the Claude Code panel](docs/screenshots/editor.png)

## Install

- **Windows**: download `FluxaCode-Setup-<version>.exe` from the [latest release](https://github.com/PerfecSys/fluxa-code/releases/latest) and run it. It
  installs for you alone, with no administrator, and offers the desktop shortcut, the Explorer menu and
  the `cfx` command. It is signed by PerfecSys LLC. Windows may still warn about a new version (*More info →
  Run anyway*).
- **Linux**: `curl -fsSL https://github.com/PerfecSys/fluxa-code/releases/latest/download/install.sh | sh`, with no `sudo`.
  To uninstall: `sh ~/.local/share/fluxa-code/current/install.sh --uninstall`.
- The release's `SHA256SUMS.txt` checks the files downloaded.

To open a folder: right-click it (*Open with Fluxa Code*; on Windows 11, under *Show more options*) or
type `cfx .` in a terminal, like VS Code's `code .`. A new version shows in the status bar.

## Features

- **Editor** (CodeMirror): ~25 languages, autocomplete, lint, **Format**, multiple cursors, code
  folding, find and replace, go to symbol, split editor and snippets.
- **Files**: a tree with drag & drop, go to file (`Ctrl+P`) and project-wide search (`Ctrl+Shift+F`).
  What changes outside the editor shows by itself.
- **Git** (`Ctrl+Shift+G`): diff, commit, history, branches, stash, blame, clone and merge with the
  **conflicts resolved in the editor**.
- **Integrated terminal** (`` Ctrl+` ``): PowerShell in Windows folders, bash **inside the distro** in
  WSL folders; several sessions; **F5** runs the open file.
- **WSL2**: open Linux projects from the exe, VS Code Remote-WSL style.
- **Print** (`Ctrl+Alt+P`): the code with colours, a query's result or the document, also as PDF.
- **Settings** (`Ctrl+,`): Portuguese or English, light/dark/system theme, colours, font, the
  **keyboard shortcuts** and the new-version notice.

## Extensions

The free ones are in [fluxa-code-plugins' releases](https://github.com/PerfecSys/fluxa-code-plugins/releases), each one a `.zip`: download it and install it in
*Settings → Extensions → Install from a .zip*.

- **Claude Code** and **Codex**: your own assistant, with your login and your plan. Every edit and every
  command asks for permission in the panel, with the **diff**.
- **LM Studio**: chat with the model loaded in LM Studio.
- **Documents**: any `.md` becomes a word-processor page; a **.docx** comes in as an editable document
  and goes back as .docx.
- **Reading**: a reading mode for dyslexia in any `.md`, with reading aloud.
- **Databases**: Oracle, PostgreSQL, MySQL/MariaDB, SQL Server and SQLite, with autocomplete and a SQL
  formatter.
- **Bible**: open translations in English and Portuguese, the Hebrew and Greek interlinear with Strong's
  and study notes.

## Fluxa Enterprise

The part for companies, licensed apart under a commercial contract, installed as extensions:
**Reports** (printed, as PDF, Excel, Word or HTML), **Forms** (data-entry screens), **Dashboards** (BI:
indicators with goals, charts and tables, built with the mouse), **the Portal** (a server with login, in
Docker, that is the company's extension store too) and the conversion from **Oracle Forms and Reports**.
In a company with it, the extensions come from the Portal, in *Settings → Extensions → Available*.

## The company's vault

The editor connects to the company's password vault (Sear Steel), in *Settings → Vault*: your groups'
database connections show in the *Databases* tab with no password staying on this computer, and the AI
assistants get into each one with the account the administrator registered for them. The editor, or
only the assistants, can also run on the company's server. How to set it up: [Fluxa Code in a
company](docs/company.md).

## Security

The editor's server listens only on `127.0.0.1` and answers only the editor's window: a secret drawn at
every start, addressed to this machine and coming from the editor's own page (`backend/guard.py`). By
itself, the editor goes to the internet only to ask GitHub for a new version (*Settings → General →
Updates* turns it off). Your files, settings and connection passwords stay on your computer. To report
a vulnerability, see [SECURITY.md](SECURITY.md).

## License

Fluxa Code is under the [Apache License 2.0](LICENSE) (see also the [NOTICE](NOTICE)). What it carries
from third parties — libraries, fonts, the dictionary, the Bible texts — keeps each one's license:
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Fluxa Enterprise is not part of this repository.
