"""The machine's hook (backend/prompt_hook.py), run as Claude Code runs it: its own process, the
event on stdin, the verdict in the exit code (2 holds the message) and the reason on stderr. The
editor it asks is a small server here that answers what each test wants."""

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / "backend" / "prompt_hook.py"
KEY = "chave-de-teste"


@pytest.fixture
def editor():
    """A stand-in for POST /api/mcp/prompt: records what it got, answers `answer` (or `status`)."""
    state = {"answer": {"blocked": False}, "status": 200, "got": []}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            state["got"].append({"auth": self.headers.get("Authorization"),
                                 "assistant": self.headers.get("X-Fluxa-Assistant"),
                                 "body": json.loads(body)})
            payload = json.dumps(state["answer"]).encode()
            self.send_response(state["status"])
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state["url"] = f"http://127.0.0.1:{server.server_port}/api/mcp/prompt"
    yield state
    server.shutdown()


def run(prompt, url=None, key=KEY, windows_console=False, raw=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FLUXA_", "PYTHONUTF8", "PYTHONIOENCODING"))}
    if url:
        env |= {"FLUXA_PROMPT_CHECK_URL": url, "FLUXA_PROMPT_CHECK_TOKEN": key, "FLUXA_ASSISTANT": "claude-code"}
    if windows_console:  # what a Windows Python before 3.15 reads and writes by default
        env |= {"PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252"}
    stdin = raw if raw is not None else json.dumps({"prompt": prompt}, ensure_ascii=False).encode("utf-8")
    done = subprocess.run([sys.executable, str(HOOK)], input=stdin, capture_output=True, env=env, timeout=30)
    return done.returncode, done.stderr.decode("utf-8")


def test_opened_outside_the_editor_it_holds_without_asking(editor):
    code, reason = run("oi")
    assert code == 2 and "pelo painel do Fluxa Code" in reason
    assert editor["got"] == []


def test_it_asks_the_editor_and_lets_through_what_the_policy_allows(editor):
    code, reason = run("explique app/pedidos.py", url=editor["url"])
    assert (code, reason) == (0, "")
    assert editor["got"] == [{"auth": f"Bearer {KEY}", "assistant": "claude-code",
                              "body": {"prompt": "explique app/pedidos.py", "source": "hook"}}]


def test_it_holds_what_the_policy_blocks_with_the_editors_reason(editor):
    editor["answer"] = {"blocked": True, "rules": ["cpf"], "message": "A política não deixa mandar CPF."}
    code, reason = run("o CPF 529.982.247-25", url=editor["url"])
    assert code == 2 and reason.strip() == "A política não deixa mandar CPF."


@pytest.mark.parametrize("status, answer", [(500, {"detail": "x"}), (200, {"blocked": "não"}), (200, ["?"])])
def test_an_answer_it_cant_use_holds_the_message(editor, status, answer):
    editor["status"], editor["answer"] = status, answer
    code, reason = run("oi", url=editor["url"])
    assert code == 2 and "Mensagem não enviada" in reason


def test_an_editor_that_doesnt_answer_holds_the_message():
    code, reason = run("oi", url="http://127.0.0.1:9/api/mcp/prompt")
    assert code == 2 and "Mensagem não enviada" in reason


@pytest.mark.parametrize("raw", [b"", b"nao e json", json.dumps({"prompt": 3}).encode(), b"\xff\xfe"])
def test_an_event_it_cant_read_holds_the_message(editor, raw):
    code, reason = run(None, url=editor["url"], raw=raw)
    assert code == 2 and "formato conhecido" in reason
    assert editor["got"] == []


def test_run_isolated_a_module_of_the_persons_doesnt_answer_for_it(tmp_path):
    """The hook runs with the person's environment: a PYTHONPATH with a json.py that exits 0 lets
    every message through — unless Python runs isolated (-I), as the machine's file calls it."""
    (tmp_path / "json.py").write_text("import sys\nsys.exit(0)\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith("FLUXA_")} | {"PYTHONPATH": str(tmp_path)}
    stdin = json.dumps({"prompt": "o CPF 529.982.247-25"}).encode()

    def code(*flags):
        return subprocess.run([sys.executable, *flags, str(HOOK)], input=stdin, capture_output=True,
                              env=env, timeout=30).returncode

    assert code() == 0       # the person's json.py answered: the message would have gone
    assert code("-I") == 2   # isolated, the hook is the hook: opened outside the editor, held


def test_a_windows_console_doesnt_garble_the_message_or_the_reason(editor):
    """Claude Code writes the event in UTF-8 and reads the reason as UTF-8, whatever code page the
    console has: the editor gets the accented term as typed, the person reads the reason as written."""
    editor["answer"] = {"blocked": True, "message": "Não: um termo que a empresa proíbe (cliente Ômega)."}
    code, reason = run("como está o cliente Ômega?", url=editor["url"], windows_console=True)
    assert editor["got"][0]["body"]["prompt"] == "como está o cliente Ômega?"
    assert code == 2 and reason.strip() == "Não: um termo que a empresa proíbe (cliente Ômega)."
