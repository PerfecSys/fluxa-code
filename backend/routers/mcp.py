"""The editor's tools for the assistants: a small MCP server (JSON-RPC over HTTP) with the tools
of the plugins switched on (plugins.agent_tools(): the Bancos plugin's queries, say) — and one
of the editor's own, when the company's vault has skills for the person (below).

POST /api/mcp answers only with TOKEN, which only this run of the editor knows: an assistant's
plugin gives it to the assistant it starts (Claude Code's: --mcp-config), naming the server
NAME — so the tools reach it as mcp__editor__<tool>. The server runs whatever is asked; whether
a tool may run is the assistant's side, before it asks: one that only reads (tool(name) with
read_only) goes ahead, any other waits for the user's yes in its panel.

Every tool called is noted for the company's vault, when the editor is connected to one
(vault.record): which assistant (the ASSISTANT header its plugin sends), which tool, whether
it worked — and what the tool itself says is worth noting: a result or an error with `facts`
(a dict of plain values: the connection, how many rows) and, on an error, `blocked` (the
company's policy stopped it). Never the arguments nor the result's text.

What a tool answers is the assistant's to read — and so the provider's. The company's own rules
(the policy's prompt_patterns) hold there as in a message: each piece one of them finds gives
way to a mark that names the rule (vault.withhold), and the history gets which rules found
something ("withheld"), never the piece. The detectors and the terms hold there too when the policy
takes the option (prompt_rules_on_reads). A tool whose lines start with something that isn't
content says so (`prefix`, an expression: a line's number, the file a match is in), so a rule
about digits doesn't take a line number for one. And a call that brings such a mark back in its
arguments is refused, unless the tool only reads: written to a file, the mark would replace the
real text — with "edit automatically" on, nobody would see the diff.

The company's skills (vault.skills(): how something is done there, written in its vault for the
assistants) reach an assistant as the tool SKILL, of the editor itself. The assistant is told to
read the skill that covers what it was asked, before it answers or acts, and gets the list of
the person's skills — each one's name and the line that says what it is for — in two places: the
server's instructions and the tool's description. Both, because where an assistant has many tools
it may know this one by name only until it looks for it (Claude Code, with its own tools on,
loads an MCP tool's description when it searches for it: the instructions are what it has from
the start), and an assistant may be given no instructions at all. Either text is cut by the
assistant when it is long (Claude Code: at 4,096 characters), so the editor ends the list itself
(LISTED): whole lines while they fit, then how many are left out and how to see them — the tool
called with no name lists every skill. And an assistant may show its model only how the
instructions start (Codex: their first 247 characters, as what the server is, with its tools
found by search), so they start with all it takes to get to a skill: that there are skills, the
tool that reads them, and that with no name it lists them. With a name, it gives that skill's text
(vault.skill_text()). Like any tool that only reads, it goes without asking the person. So the
skills are the same for every assistant that has the editor's tools, where the assistant runs
on the person's machine and where it runs on the company's server with none of its own tools —
nothing is installed for an assistant, and no tool of its own is let in for them. The history
gets which skill was read ("skill"), and the company's own rules hold on a skill's line and on
its text as on anything else an assistant reads here.

An editor whose assistants run on the company's server (the person's own editor: remote.py)
may have several windows open on the person's machine — each a process of its own, on its own
project, lending its own hands. Every call it forwards says which window it comes from (WINDOW);
an assistant's plugin keeps that for the conversation started there and sends it back with each
request here (its --mcp-config's headers). While a request is answered, `window` holds it, so a
tool that acts on the person's machine (a hosted editor's maquina plugin) acts on that window's;
the plugin's own calls of a tool's functions (read_only, before, always) go inside in_window().
Elsewhere it is "": one window, as always.

POST /api/mcp/prompt is the company's check of a message before an assistant gets it, for
whoever can't ask vault.check_prompt() in this process: a hook the machine's administrator
gives the assistant (Claude Code's UserPromptSubmit), which holds what the person typed
anywhere but the panel — Claude Code opened in a terminal, say. It answers with a key of its
own, CHECK_TOKEN, which the assistants' plugins put in their environment (CHECK_ENV, with the
address in URL_ENV): a command an assistant runs reads it, and all it can do with it is check a
message.

    POST /api/mcp/prompt  {prompt, source?}  (Authorization: Bearer CHECK_TOKEN)
                          → {blocked: bool, rules: ["cpf", …], message: "…"}
"""

import secrets
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool

import prompt_guard
import vault

router = APIRouter()

NAME = "editor"  # the server's name to the assistant: mcp__editor__<tool>
PREFIX = f"mcp__{NAME}__"
PATH = "/api/mcp"
TOKEN = secrets.token_urlsafe(24)  # only the assistants this editor starts know it
ASSISTANT = "x-fluxa-assistant"  # which assistant is calling ("claude-code"): its plugin sends it
WINDOW = "x-fluxa-window"  # which of the person's windows the conversation is in (above): its plugin sends it
window: ContextVar[str] = ContextVar("fluxa_window", default="")  # that window, while a call is answered
CHECK_TOKEN = secrets.token_urlsafe(24)  # the hooks' key: it checks a message, and nothing else
URL_ENV, CHECK_ENV = "FLUXA_PROMPT_CHECK_URL", "FLUXA_PROMPT_CHECK_TOKEN"
MAX_PROMPT = 2_000_000  # characters: a message pasted whole is checked whole, a flood is refused
SKILL = "empresa_skill"  # the editor's own tool: reads one of the company's skills (above)
# Bytes of a text that lists the skills. Claude Code cuts a tool's description and a server's instructions
# at 4,096 characters each (seen in 2.1.334), in the middle of a line: under that, the editor ends the list
LISTED = 3600
EDITOR_TOOLS = ("Tools of the Fluxa Code editor, from the extensions installed in it: each one's name starts with "
                "its extension's (bancos_* uses the database connections the user set up in the editor).")
SKILLS = "the skills this company wrote for its AI assistants: how something is done here."
SKILLS_GUIDE = (" Before you answer or do anything one of them covers, read that skill and follow it — it is the "
                "company's way of doing it, and it comes before your own. Read it again in a new conversation: it "
                "may have changed. The company's skills, by name:")
# What the instructions start with when there are skills: an assistant may show its model no more than
# their start (Codex 0.173.0: the first 247 characters, as what the server is), so this says it all
SKILLS_FIRST = ("This company wrote skills for its AI assistants: how something is done here. Before you answer or do "
                f"anything one of them may cover, read it with the tool {SKILL} and follow it. Called with no name, "
                "the tool lists them all.")
SKILLS_THEN = (" A skill is the company's way of doing it, and it comes before your own. Read it again in a new "
               "conversation: it may have changed.")
SKILLS_LEFT = ("\n({left} more didn't fit here. Before you decide that no skill covers what you were asked, call "
               f"{SKILL} with no name: it lists every skill and what it is for.)")
MARKED = ("This call carries a piece the company's policy withheld from what you read (the "
          f"{prompt_guard.MARKED}: …⟧ mark): it is not the file's real text, and writing it would replace that "
          "text with the mark. Nothing was done. Change the file around that piece — an edit whose old and new "
          "text leave it out — or tell the person that this part is theirs to change.")


def hook_env(base: str | None) -> dict[str, str]:
    """What an assistant's process gets in its environment for the machine's hook to reach
    this editor's check — nothing when the editor doesn't know its own address."""
    return {URL_ENV: f"{base}{PATH}/prompt", CHECK_ENV: CHECK_TOKEN} if base else {}


@contextmanager
def in_window(value: str):
    """What runs inside is for the conversation of the person's window `value` ("": the only one)."""
    token = window.set(value or "")
    try:
        yield
    finally:
        window.reset(token)


class _Text(str):
    """A tool's answer with what is worth noting of the call for the vault's history (facts)."""

    facts: dict[str, Any]


class _Failed(Exception):
    """A tool's failure, in words for the assistant, with the same facts."""

    def __init__(self, message: str, **facts: Any) -> None:
        super().__init__(message)
        self.facts = facts


def _skill_lines(skills: list[dict[str, str]]) -> list[str]:
    """A line for each skill — its name and what it is for — as an assistant gets it: what the
    company's rules find in one gives way to the mark there too (vault.withhold)."""
    return [vault.withhold(f"- {skill['name']}: {skill['description']}")[0] for skill in skills]


def _listed(lead: str, lines: list[str]) -> str:
    """`lead` and the skills' lines: all of them when the text fits LISTED — else whole lines
    while they fit, and how many are left out, with the way to see them."""
    text = lead + "".join(f"\n{line}" for line in lines)
    if len(text.encode()) <= LISTED:
        return text
    text, room = lead, LISTED - len(SKILLS_LEFT.format(left=len(lines)).encode())
    for at, line in enumerate(lines):
        if len(f"{text}\n{line}".encode()) > room:
            return text + SKILLS_LEFT.format(left=len(lines) - at)
        text += f"\n{line}"
    return text


def _read_skill(arguments: dict[str, Any]) -> str:
    name = str(arguments.get("name") or "").strip()
    if not name:  # every skill: what the list an assistant starts with had no room for
        lines = _skill_lines(vault.skills())
        return "The company's skills, by name:\n" + "\n".join(lines) if lines else "The company has no skill for this person now."
    try:
        text = _Text(vault.skill_text(name))
    except vault.VaultError as err:
        if err.status != 404:
            raise _Failed(f"The company's vault didn't give this skill now: {err}", skill=name[:80]) from None
        names = ", ".join(skill["name"] for skill in vault.skills())
        raise _Failed(f"The company has no skill named {name[:80]!r} for this person. "
                      f"Its skills: {names or 'none'}.", skill=name[:80]) from None
    text.facts = {"skill": name}
    return text


def _own() -> dict[str, dict[str, Any]]:
    """The editor's own tools: the company's skills, when the vault has any for the person."""
    skills = vault.skills()
    if not skills:
        return {}
    return {SKILL: {
        "name": SKILL,
        "description": _listed(f"Reads one of {SKILLS}{SKILLS_GUIDE}", _skill_lines(skills)),
        "input": {"type": "object",
                  "properties": {"name": {"type": "string", "enum": [skill["name"] for skill in skills],
                                          "description": "The skill's name, as listed. With no name, the tool "
                                                         "lists every skill and what it is for."}}},
        "read_only": True,
        "run": _read_skill,
    }}


def _about() -> str:
    """What an assistant is told of this server when it connects — the person's skills with it."""
    skills = vault.skills()
    if not skills:
        return EDITOR_TOOLS
    return _listed(f"{SKILLS_FIRST}{SKILLS_THEN} {EDITOR_TOOLS} The company's skills, by name:", _skill_lines(skills))


def _theirs() -> dict[str, dict[str, Any]]:
    import plugins  # the loaded plugins' tools (imported here: plugins load after the routers)
    return plugins.agent_tools()


def _find(name: str) -> dict[str, Any] | None:
    """The tool `name` — else None. The editor's own is looked at only when it is the one asked for:
    it may wait for the company's vault, and an assistant's every call comes through here."""
    own = _own().get(name) if name == SKILL else None  # no plugin's tool takes the name of the editor's own
    return own or _theirs().get(name)


def tool(name: str) -> dict[str, Any] | None:
    """The tool an assistant calls by `name` (mcp__editor__bancos_consultar) — else None."""
    return _find(name[len(PREFIX):]) if name.startswith(PREFIX) else None


def available() -> bool:
    """Whether there is any tool to give — a plugin's, or the company's skills: without one, no
    server to give."""
    return bool(_theirs() or vault.skills())


def _facts(source: Any) -> dict[str, Any]:
    facts = getattr(source, "facts", None)
    return facts if isinstance(facts, dict) else {}


def _answer(message: dict[str, Any], assistant: str = "", where: str = "") -> dict[str, Any] | None:
    with in_window(where):  # the tools listed and called are the ones of that window
        return _reply(message, assistant)


def _reply(message: dict[str, Any], assistant: str) -> dict[str, Any] | None:
    method, mid, params = message.get("method"), message.get("id"), message.get("params") or {}
    if mid is None:
        return None  # a notification (notifications/initialized…): nothing to answer
    if method == "initialize":
        result: dict[str, Any] = {
            "protocolVersion": params.get("protocolVersion") or "2025-06-18",
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "fluxa-code", "version": "1.0"},
            "instructions": _about()}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": [{"name": name, "description": t.get("description", ""),
                             "inputSchema": t.get("input") or {"type": "object", "properties": {}}}
                            for name, t in {**_theirs(), **_own()}.items()]}
    elif method == "tools/call":
        name = str(params.get("name", ""))
        tool = _find(name)
        if tool is None:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "unknown tool"}}
        arguments = params.get("arguments") or {}
        if tool.get("read_only") is not True and prompt_guard.marked(arguments):
            # a text read with a piece withheld, coming back: written, the mark would replace the real text
            vault.record(name, assistant, ok=False, blocked=True, facts={"reason": "withheld"})
            return {"jsonrpc": "2.0", "id": mid, "result": {"isError": True, "content": [{"type": "text", "text": MARKED}]}}
        stopped = False
        try:
            outcome = tool["run"](arguments)
            text, failed, facts = str(outcome), False, _facts(outcome)
        except Exception as exc:  # noqa: BLE001 — the tool's failure is its answer, not the server's
            text, failed, facts = str(getattr(exc, "detail", None) or exc) or type(exc).__name__, True, _facts(exc)
            stopped = bool(getattr(exc, "blocked", False))
        # what the company's own rules find in the answer doesn't go to the assistant (vault.withhold)
        text, withheld = vault.withhold(text, tool.get("prefix"))
        if withheld:
            facts = {**facts, "withheld": ",".join(withheld)[:200]}
        if failed:
            vault.record(name, assistant, ok=False, blocked=stopped, facts=facts)
        else:
            vault.record(name, assistant, ok=True, facts=facts)
        result = {"content": [{"type": "text", "text": text}], "isError": failed}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


@router.post("/mcp")
async def mcp(request: Request):
    if not secrets.compare_digest(request.headers.get("authorization", ""), f"Bearer {TOKEN}"):
        raise HTTPException(401, "token")
    try:
        message = await request.json()
    except ValueError:
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}, 400)
    assistant, where = request.headers.get(ASSISTANT, ""), request.headers.get(WINDOW, "")[:64]
    if isinstance(message, list):
        answers = [a for a in [await run_in_threadpool(_answer, m, assistant, where) for m in message] if a]
        return JSONResponse(answers) if answers else Response(status_code=202)
    answer = await run_in_threadpool(_answer, message, assistant, where)
    return JSONResponse(answer) if answer else Response(status_code=202)


@router.post("/mcp/prompt")
async def prompt_check(request: Request):
    if not secrets.compare_digest(request.headers.get("authorization", ""), f"Bearer {CHECK_TOKEN}"):
        raise HTTPException(401, "token")
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(400, "json") from None
    prompt = body.get("prompt") if isinstance(body, dict) else None
    if not isinstance(prompt, str) or len(prompt) > MAX_PROMPT:
        raise HTTPException(400, "prompt")
    source = str(body.get("source") or "hook")[:40]
    found = await run_in_threadpool(vault.check_prompt, prompt, request.headers.get(ASSISTANT, "")[:40], source)
    return {"blocked": bool(found), "rules": found, "message": vault.prompt_refusal(found) if found else ""}


@router.get("/mcp")
def mcp_stream():
    """No stream of server messages here: every answer goes back in its POST."""
    return Response(status_code=405)
