#!/usr/bin/env python3
"""The company's check of a message, as a hook of the assistant's own: Claude Code's
UserPromptSubmit, set by the machine's administrator where nobody else writes it
(/etc/claude-code/managed-settings.json — a hook from there no user setting turns off):

    {"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command",
        "command": "/usr/bin/python3 -I /usr/local/lib/fluxa/prompt_hook.py", "timeout": 20,
        "onFailure": "block"}]}]}}

On Windows the file is C:\\Program Files\\ClaudeCode\\managed-settings.json, and the hook is best
given in exec form — no shell between Claude Code and Python, so neither Git Bash nor PowerShell
reads the path:

    {"type": "command", "command": "C:\\Program Files\\Python314\\python.exe",
     "args": ["-I", "C:\\Program Files\\FluxaCode\\prompt_hook.py"], "timeout": 20, "onFailure": "block"}

The hook runs with the person's environment, so both the Python and this file are named by their
full path, in folders only the administrator writes, and Python runs isolated (-I): otherwise a
PYTHONPATH with a json.py of one's own, or another python first in PATH, would answer for it.

It asks the Fluxa Code that started the assistant (routers/mcp.py: POST /api/mcp/prompt,
whose address and key that editor's plugin put in the assistant's environment) whether the
message may go, and holds it when it may not — exit 2, the reason on stderr, which Claude Code
shows the person instead of sending.

It holds the message, too, when it can't ask: an assistant started by anything but the editor
(Claude Code opened in a terminal has neither the address nor the key), an editor that doesn't
answer, an answer it can't read. The rule is the company's: a check that didn't happen is not a
message let through. (onFailure "block" makes Claude Code hold it as well if this hook itself
crashes or runs out of time.)

Python's standard library only: it runs where the assistant runs, with whatever Python is there.
What it reads and writes is UTF-8 whatever the console says: Claude Code speaks UTF-8, and a Windows
Python before 3.15 would read and write the ANSI code page (a term with an accent would never match,
and the reason would reach the person garbled).
"""

import json
import os
import sys
import urllib.error
import urllib.request

URL_ENV, CHECK_ENV = "FLUXA_PROMPT_CHECK_URL", "FLUXA_PROMPT_CHECK_TOKEN"  # routers/mcp.py's
ASSISTANT_ENV = "FLUXA_ASSISTANT"  # which assistant this is, for the company's history
TIMEOUT = 10  # seconds — under the hook's own timeout, so the answer is this hook's, not a kill

# What to do first: Claude Code puts this hook's path ahead of it, and a terminal cuts a long line.
NOT_FROM_EDITOR = ("Use o assistente pelo painel do Fluxa Code: a política da empresa confere cada mensagem "
                   "antes de ela sair, e aberto por fora ele não tem como conferir. A mensagem não foi enviada.")
NO_ANSWER = ("Mensagem não enviada: não consegui conferi-la com a política da empresa ({error}). "
             "Tente de novo em instantes.")


def hold(reason: str) -> None:
    sys.stderr.flush()
    sys.stderr.buffer.write((reason + "\n").encode("utf-8"))
    sys.stderr.buffer.flush()
    sys.exit(2)


def main() -> None:
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        prompt = event["prompt"]
        if not isinstance(prompt, str):
            raise TypeError("prompt")
    except (ValueError, KeyError, TypeError):
        hold(NO_ANSWER.format(error="o assistente não mandou a mensagem num formato conhecido"))
    url, key = os.environ.get(URL_ENV), os.environ.get(CHECK_ENV)
    if not (url and key):
        hold(NOT_FROM_EDITOR)
    request = urllib.request.Request(
        url, data=json.dumps({"prompt": prompt, "source": "hook"}).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}",
                 "X-Fluxa-Assistant": os.environ.get(ASSISTANT_ENV, "claude-code")})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as res:
            answer = json.load(res)
    except urllib.error.HTTPError as err:
        hold(NO_ANSWER.format(error=f"o editor respondeu {err.code}"))
    except (urllib.error.URLError, OSError, ValueError) as err:
        hold(NO_ANSWER.format(error=getattr(err, "reason", None) or type(err).__name__))
    if not isinstance(answer, dict) or not isinstance(answer.get("blocked"), bool):
        hold(NO_ANSWER.format(error="uma resposta que não entendi"))
    if answer["blocked"]:
        hold(str(answer.get("message") or "A política da empresa não deixa enviar esta mensagem."))
    sys.exit(0)


if __name__ == "__main__":
    main()
