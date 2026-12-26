# Fluxa Code in a company

*Leia em [português](company.pt-BR.md).*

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

### Linked with one click

No file has to be copied to the machines. The vault's page *Install on my computer* has a button that
opens the editor by a link, `fluxa-code://ligar?cofre=<the vault's address>`, and the vault says where
the company's servers are (`backend/company.py`):

- **The link only carries the vault's address**, and any site can make one like it: the editor shows the
  address and asks before anything happens. With a yes, the connection goes on as in *Settings → Vault*,
  code and password included. An editor connected to another vault shows both addresses. The link needs
  version 1.1.0 or newer; for the others, the page has the address to copy.
- **The servers** come from the vault (`GET /api/editor/setup`): the Portal, where the extensions come
  from, and the server this person's assistants run on (below). That server reads the files of the open
  folder, so the editor shows the address and uses it only after a yes. Only `https://` addresses count.
- **When the vault names another server**, or none, the editor stops the assistants and asks again. *Not
  now* leaves the assistants on this machine until the editor opens again. The yes goes with the
  connection: connecting again asks again.
- **A certificate of the company's own authority** is taken when that authority is in the machine's store,
  as for the browsers: Windows' store, or the system's files on Linux. A server that has the authority in
  a file says so in `CE_CA_FILE`. Version 1.0.0 took only the public authorities.
- **One approval for all of them**: the code approved at the vault once is enough. For each of its servers
  the editor asks the vault for a ticket — good for a minute, for one use and for that server alone — and
  the server trades it at the vault with a key of its own, which the administrator makes there. The vault's
  key never leaves the editor. Where a server or the vault is from before the tickets, or the company wants
  the code each time the editor opens, the sign-in is the one there always was.
- **The Portal's extensions** (`backend/plugin_sources.py`): once, the editor shows the ones this person may
  have, with those the Portal's administrator recommends already checked; the person picks, and one button
  starts the editor again with them (`backend/restart.py`). One that shows up there later becomes a notice:
  nothing installs itself. The Portal's key lasts a day and the editor renews it alone; it goes with the
  vault's. Where the company keeps the person from installing extensions, the editor says so instead of the list.
- **The machine's file comes first**: with a `managed.json` that names the vault, a link to another one is
  refused; with `"assistants"` in it (even `""`), the vault's word on them is not used.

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
- **A person's own editor comes in with a ticket** (*The assistants on the company's server*, below) when the
  file has `"serviceKey"` in `"server"`, the key made for this server at the vault; `"url"` is then this
  person's whole address, as the vault has it, path and all. Only this process may read that file.
- **The public address** is the reverse proxy's, with HTTPS; it must pass the `Host` and the WebSockets
  on. The editor listens in HTTP behind it (`uvicorn main:app --host 0.0.0.0`, from `backend/`). Set
  `FORWARDED_ALLOW_IPS` to the proxy's address, as the editor sees it, and have the proxy send
  `X-Forwarded-For`: wrong passwords are then counted by visitor, and nobody locks the owner out.
- **The assistants' commands** come, by default, from the same user as the editor, and would reach
  what it keeps — the vault's key included. On a server it is another user that starts the assistants:
  `CE_ASSISTANT_RUN` is the command that launches them (the Claude Code and Codex extensions put it
  before their program), and the editor's folder is its alone. Fluxa Enterprise's image comes so.
- **What is still open**: the assistant's own credential, which a command of its reads; and nothing
  stops copying what is on the screen.

The Docker image (the editor, the extensions, Claude Code and Codex) is in Fluxa Enterprise.

### The assistants on the company's server

The other way round: the editor stays on the person's machine, with the project, and only the AI
assistants run on the company's server (`backend/remote.py`). The vault names the server (*Linked with one click*), or
the machine's file does:

```json
{"vault": "https://vault.yourcompany.com", "assistants": "https://assistants.yourcompany.com"}
```

- **Signing in**: when the editor opens, it enters that server by itself with a ticket of the vault's
  (*Linked with one click*). Where there is none to have, the person signs in as the server says — through
  the vault, with a code they approve there, or with a user and password of the server's own. The window
  waits for it; with the server out of reach it says so and asks again. Where it is the vault that names the
  server, *Not now* opens the editor with the assistants on this machine. The session lasts while the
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
