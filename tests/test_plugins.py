"""Plugins (backend/plugins.py): found in two folders, served, switched off, installed —
and a broken one never takes the editor down."""

import io
import json
import zipfile

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import config_store
import plugins
import vault
from routers import config as config_router
from routers import mcp


def make_plugin(base, plugin_id, manifest=None, files=None):
    folder = base / plugin_id
    folder.mkdir(parents=True)
    (folder / "plugin.json").write_text(json.dumps({"id": plugin_id, "name": plugin_id.title(), **(manifest or {})}))
    for name, text in (files or {}).items():
        (folder / name).write_text(text, encoding="utf-8")
    return folder


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    builtin, user = tmp_path / "builtin", tmp_path / "user"
    builtin.mkdir()
    user.mkdir()
    monkeypatch.setattr(plugins, "BUILTIN_DIR", builtin)
    monkeypatch.setenv("CE_PLUGINS_DIR", str(user))
    monkeypatch.setattr(config_store, "CONFIG_PATH", tmp_path / "config.json")
    monkeypatch.setattr(plugins, "_loaded", {})
    return builtin, user


def app_with_plugins():
    app = FastAPI()
    app.include_router(plugins.router, prefix="/api")
    app.include_router(config_router.router, prefix="/api")
    plugins.mount(app)
    return TestClient(app)


ROUTER = """
from fastapi import APIRouter
from . import helper
router = APIRouter()

@router.get("/hello")
def hello():
    return {"hello": helper.NAME}
"""


def test_a_plugin_is_served_and_its_backend_answers_under_its_id(dirs):
    builtin, _ = dirs
    make_plugin(builtin, "ola", {"frontend": "index.js", "styles": ["a.css"], "backend": "backend.py"},
                {"index.js": "export function activate() {}", "a.css": "", "backend.py": ROUTER,
                 "helper.py": "NAME = 'mundo'"})
    client = app_with_plugins()

    listed = client.get("/api/plugins").json()["plugins"]
    assert listed == [{
        "id": "ola", "name": "Ola", "version": "", "description": "", "builtin": True, "requires": [], "fluxaCode": "",
        "enabled": True, "disabled": False, "blocked": False, "error": None,
        "frontend": "/plugins/ola/index.js", "styles": ["/plugins/ola/a.css"], "claude": False,
    }]
    assert client.get("/api/plugins/ola/hello").json() == {"hello": "mundo"}
    assert client.get("/plugins/ola/index.js").status_code == 200
    assert client.get("/plugins/ola/backend.py").status_code == 404  # its Python stays private


def test_load_order_follows_requires_and_a_missing_requirement_is_an_error(dirs):
    builtin, user = dirs
    make_plugin(builtin, "b", {"requires": ["a"]})
    make_plugin(user, "a")
    make_plugin(user, "c", {"requires": ["nao-existe"]})

    found = plugins.discover()
    assert list(found)[:2] == ["a", "b"]
    assert "nao-existe" in found["c"].error


def test_versions_say_which_ones_fit():
    assert plugins.fits("1.1.0", ">=1.1") and not plugins.fits("1.0.9", ">=1.1")
    assert plugins.fits("1.9", ">=1.1, <2") and not plugins.fits("2.0.0", ">=1.1, <2")
    assert plugins.fits("1.2", "1.2") and plugins.fits("1.3", "1.2")  # a version alone: it or newer
    assert plugins.fits("0.1.0", "") and plugins.fits("1.1", "==1.1.0") and not plugins.fits("1.1", "!=1.1")
    with pytest.raises(ValueError):
        plugins.fits("1.0", ">=um")


def test_a_plugin_for_another_editor_version_doesnt_load_nor_what_needs_it(dirs, monkeypatch):
    builtin, _ = dirs
    monkeypatch.setattr(plugins.version, "current", lambda: "1.0.0")
    make_plugin(builtin, "nova", {"fluxaCode": ">=1.2", "backend": "backend.py"},
                {"backend.py": "raise RuntimeError('não devia rodar')"})
    make_plugin(builtin, "usa-nova", {"requires": ["nova"]})
    make_plugin(builtin, "serve", {"fluxaCode": ">=1.0, <2"})
    make_plugin(builtin, "torta", {"fluxaCode": ">= um"})
    client = app_with_plugins()

    by_id = {p["id"]: p for p in client.get("/api/plugins").json()["plugins"]}
    assert by_id["nova"]["error"] == "Precisa do Fluxa Code >=1.2 (este é o 1.0.0)."
    assert not by_id["nova"]["enabled"] and not by_id["usa-nova"]["enabled"]
    assert by_id["serve"]["enabled"] and by_id["serve"]["fluxaCode"] == ">=1.0, <2"
    assert by_id["torta"]["error"] == "plugin.json: versões inválidas: >= um"


def test_a_requirement_too_old_is_an_error_that_names_the_versions(dirs):
    builtin, user = dirs
    make_plugin(builtin, "bancos", {"version": "1.0.0"})
    make_plugin(user, "relatorios", {"version": "1.0.0", "requires": ["bancos>=1.1"]})
    make_plugin(user, "formularios", {"requires": ["bancos >=1.0", "relatorios>=1.0"]})

    found = plugins.discover()
    assert found["relatorios"].error == "Precisa da extensão bancos >=1.1 (a instalada é a 1.0.0)."
    assert found["formularios"].error is None and found["formularios"].requires == ["bancos", "relatorios"]
    assert list(found) == ["bancos", "relatorios", "formularios"]
    client = app_with_plugins()
    listed = {p["id"]: p for p in client.get("/api/plugins").json()["plugins"]}
    assert listed["formularios"]["requires"] == ["bancos >=1.0", "relatorios >=1.0"]
    assert not listed["formularios"]["enabled"]  # relatorios can't run


def test_a_broken_plugin_keeps_its_error_and_the_rest_loads(dirs):
    builtin, _ = dirs
    make_plugin(builtin, "quebrado", {"backend": "backend.py"}, {"backend.py": "import nao_existe_isso\n"})
    make_plugin(builtin, "bom", {"backend": "backend.py"}, {"backend.py": ROUTER, "helper.py": "NAME = 'ok'"})
    (builtin / "lixo").mkdir()
    (builtin / "lixo" / "plugin.json").write_text("{ não é json")
    client = app_with_plugins()

    by_id = {p["id"]: p for p in client.get("/api/plugins").json()["plugins"]}
    assert "ModuleNotFoundError" in by_id["quebrado"]["error"] and not by_id["quebrado"]["enabled"]
    assert by_id["lixo"]["error"].startswith("plugin.json")
    assert client.get("/api/plugins/bom/hello").json() == {"hello": "ok"}


def test_closing_the_editor_runs_every_backends_shutdown_even_after_one_fails(dirs, tmp_path):
    builtin, _ = dirs
    closed = tmp_path / "closed.txt"
    make_plugin(builtin, "falha", {"backend": "backend.py"},
                {"backend.py": "def shutdown():\n    raise RuntimeError('no')\n"})
    make_plugin(builtin, "fecha", {"backend": "backend.py"},
                {"backend.py": f"def shutdown():\n    open({str(closed)!r}, 'a').write('fechou')\n"})
    app_with_plugins()

    plugins.shutdown()
    assert closed.read_text() == "fechou"


def test_a_users_plugin_replaces_the_builtin_one(dirs):
    builtin, user = dirs
    make_plugin(builtin, "doc", {"version": "1.0.0"})
    make_plugin(user, "doc", {"version": "2.0.0"})
    found = plugins.discover()
    assert found["doc"].manifest["version"] == "2.0.0" and not found["doc"].builtin


def test_ce_builtin_plugins_loads_only_the_listed_builtin_ones(dirs, monkeypatch):
    builtin, user = dirs
    make_plugin(builtin, "doc")
    make_plugin(builtin, "book")
    make_plugin(user, "mine")
    monkeypatch.setenv("CE_BUILTIN_PLUGINS", "doc")
    assert list(plugins.discover()) == ["doc", "mine"]  # the user's own still load


def test_switching_off_persists_and_takes_the_dependents_along(dirs):
    builtin, _ = dirs
    make_plugin(builtin, "base")
    make_plugin(builtin, "extra", {"requires": ["base"]})
    client = app_with_plugins()

    after = {p["id"]: p for p in client.put("/api/plugins/base", json={"enabled": False}).json()["plugins"]}
    assert after["base"]["disabled"] and not after["base"]["enabled"]
    assert not after["extra"]["disabled"] and not after["extra"]["enabled"]  # needs base
    assert config_store.load_config()["disabledPlugins"] == ["base"]

    again = {p["id"]: p for p in client.put("/api/plugins/base", json={"enabled": True}).json()["plugins"]}
    assert again["base"]["enabled"] and again["extra"]["enabled"]
    assert client.put("/api/plugins/nada", json={"enabled": True}).status_code == 404


def zip_of(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return buf.getvalue()


def test_install_from_a_zip_goes_to_the_users_folder(dirs):
    _, user = dirs
    client = app_with_plugins()

    out = client.post("/api/plugins/install", content=zip_of({
        "meu-plugin/plugin.json": json.dumps({"id": "meu-plugin", "name": "Meu"}),
        "meu-plugin/index.js": "export function activate() {}",
    })).json()
    assert out == {"id": "meu-plugin", "version": "", "path": str(user / "meu-plugin"), "restart": True}
    assert (user / "meu-plugin" / "index.js").read_text() == "export function activate() {}"

    # reinstalling replaces it; a zip with its plugin.json at the root works too
    client.post("/api/plugins/install", content=zip_of({"plugin.json": json.dumps({"id": "meu-plugin"})}))
    assert not (user / "meu-plugin" / "index.js").exists()

    assert client.post("/api/plugins/install", content=b"nope").status_code == 400
    assert client.post("/api/plugins/install", content=zip_of({"a.txt": "x"})).status_code == 400
    evil = zip_of({"plugin.json": json.dumps({"id": "mau"}), "../../fora.txt": "x"})
    assert client.post("/api/plugins/install", content=evil).status_code == 400
    assert client.post("/api/plugins/install", content=zip_of({"plugin.json": '{"id": "Não Vale"}'})).status_code == 400


@pytest.mark.parametrize("name", [
    "../../fora.txt", "/fora.txt", "C:fora.txt", "D:/fora.txt", "index.js:oculto", "..\\..\\fora.txt"])
@pytest.mark.parametrize("folder", ["", "mau/"])
def test_a_zip_with_a_path_out_of_its_folder_is_refused_on_every_system(dirs, folder, name):
    _, user = dirs
    refused = app_with_plugins().post("/api/plugins/install", content=zip_of({
        folder + "plugin.json": json.dumps({"id": "mau"}), folder + name: "x"}))
    assert refused.status_code == 400 and "Caminho inválido" in refused.json()["detail"]
    assert not (user / "mau").exists()


def test_a_zip_for_another_editor_version_is_refused_with_why(dirs, monkeypatch):
    _, user = dirs
    monkeypatch.setattr(plugins.version, "current", lambda: "1.0.0")
    client = app_with_plugins()

    refused = client.post("/api/plugins/install", content=zip_of({
        "plugin.json": json.dumps({"id": "futura", "fluxaCode": ">=2.0"})}))
    assert refused.status_code == 400 and refused.json()["detail"] == "Precisa do Fluxa Code >=2.0 (este é o 1.0.0)."
    assert not (user / "futura").exists()
    bad = client.post("/api/plugins/install", content=zip_of({"plugin.json": json.dumps({"id": "x", "fluxaCode": "logo"})}))
    assert bad.status_code == 400
    ok = client.post("/api/plugins/install", content=zip_of({"plugin.json": json.dumps({"id": "atual", "fluxaCode": ">=1.0"})}))
    assert ok.status_code == 200 and (user / "atual").is_dir()


def test_plugins_add_project_markers(dirs):
    builtin, _ = dirs
    make_plugin(builtin, "livrinho", {"projectMarkers": ["livro.yaml"]})
    assert plugins.project_markers() == ("livro.yaml",)


def test_a_name_or_description_may_come_in_several_languages(dirs):
    builtin, _ = dirs
    make_plugin(builtin, "bilingue", {"name": {"pt-BR": "Bilíngue", "en": "Bilingual"},
                                       "description": {"pt-BR": "Oi", "en": "Hi", "x": 3}})
    listed = app_with_plugins().get("/api/plugins").json()["plugins"][0]
    assert listed["name"] == {"pt-BR": "Bilíngue", "en": "Bilingual"}
    assert listed["description"] == {"pt-BR": "Oi", "en": "Hi"}  # only texts pass


# --- the company's policy (vault.py) and what the assistants did ------------------------------

TOOLS = """
from fastapi import APIRouter
router = APIRouter()

@router.get("/hello")
def hello():
    return {"hello": "mundo"}


class Answer(str):
    facts = {"connection": "erp", "rows": 2}


class Refused(Exception):
    blocked = True
    facts = {"connection": "folha", "reason": "no_assistant_account"}


def read(args):
    if args.get("conexao") == "folha":
        raise Refused("Este banco não está liberado para você.")
    if args.get("conexao") == "quebrada":
        raise RuntimeError("não conectou")
    return Answer("| id |\\n| 1 |\\n| 2 |")


def agent_tools():
    return [{"name": "ola_ler", "description": "", "read_only": True, "run": read}]
"""


def test_a_plugin_the_policy_keeps_off_counts_as_switched_off_and_its_backend_refuses(dirs, monkeypatch):
    builtin, _ = dirs
    make_plugin(builtin, "ola", {"frontend": "index.js", "backend": "backend.py", "claude": "claude"},
                {"index.js": "export function activate() {}", "backend.py": TOOLS})
    (builtin / "ola" / "claude" / ".claude-plugin").mkdir(parents=True)
    (builtin / "ola" / "claude" / ".claude-plugin" / "plugin.json").write_text("{}")
    make_plugin(builtin, "outra", {"frontend": "index.js"}, {"index.js": ""})
    off: set[str] = set()
    monkeypatch.setattr(vault, "blocked", lambda plugin_id: plugin_id in off)
    client = app_with_plugins()
    assert client.get("/api/plugins/ola/hello").json() == {"hello": "mundo"}
    assert "ola_ler" in plugins.agent_tools() and len(plugins.claude_plugins()) == 1

    off.add("ola")  # the policy changed with the editor open: it holds at the next request
    listed = {p["id"]: p for p in client.get("/api/plugins").json()["plugins"]}
    assert (listed["ola"]["enabled"], listed["ola"]["blocked"], listed["ola"]["disabled"]) == (False, True, False)
    assert listed["outra"]["enabled"] and not listed["outra"]["blocked"]
    refused = client.get("/api/plugins/ola/hello")
    assert refused.status_code == 403 and "política da empresa" in refused.json()["detail"]
    assert plugins.agent_tools() == {} and plugins.claude_plugins() == []  # no tools, no skills
    # switching it on in Extensions changes nothing: the policy still keeps it off
    assert client.put("/api/plugins/ola", json={"enabled": True}).status_code == 200
    assert client.get("/api/plugins/ola/hello").status_code == 403

    off.clear()
    assert client.get("/api/plugins/ola/hello").status_code == 200 and "ola_ler" in plugins.agent_tools()


def test_every_tool_an_assistant_calls_is_noted_for_the_vault_without_its_content(dirs, monkeypatch):
    builtin, _ = dirs
    make_plugin(builtin, "ola", {"backend": "backend.py"}, {"backend.py": TOOLS})
    noted = []
    monkeypatch.setattr(vault, "record", lambda tool, assistant="", **what: noted.append((tool, assistant, what)))
    app = FastAPI()
    app.include_router(mcp.router, prefix="/api")
    plugins.mount(app)
    client = TestClient(app)

    def call(conexao, assistant="claude-code"):
        headers = {"Authorization": f"Bearer {mcp.TOKEN}", **({mcp.ASSISTANT: assistant} if assistant else {})}
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": "ola_ler", "arguments": {"conexao": conexao, "sql": "SELECT cpf FROM clientes"}}}
        return client.post(mcp.PATH, headers=headers, json=body).json()["result"]

    done = call("erp")
    assert not done["isError"] and done["content"][0]["text"].startswith("| id |")
    assert noted[-1] == ("ola_ler", "claude-code", {"ok": True, "facts": {"connection": "erp", "rows": 2}})

    refused = call("folha", assistant="codex")  # the tool says the policy stopped it
    assert refused["isError"] and "não está liberado" in refused["content"][0]["text"]
    assert noted[-1] == ("ola_ler", "codex", {"ok": False, "blocked": True,
                                              "facts": {"connection": "folha", "reason": "no_assistant_account"}})

    assert call("quebrada", assistant="")["isError"]  # a plain failure, from an assistant that doesn't say its name
    assert noted[-1] == ("ola_ler", "", {"ok": False, "blocked": False, "facts": {}})
    assert "SELECT" not in repr(noted) and "cpf" not in repr(noted)  # what was asked never goes


READS = """
def read(args):
    if args.get("arquivo") == "quebra":
        raise RuntimeError("falhou perto de CLI-999999")
    return "     1\\tcliente = 'CLI-123456'\\n  1234\\tfim"


def agent_tools():
    return [{"name": "le_ler", "description": "", "read_only": True, "run": read, "prefix": r"\\s*\\d+\\t"},
            {"name": "le_escrever", "description": "", "run": lambda args: "written"},
            {"name": "le_rodar", "description": "", "read_only": lambda args: True, "run": lambda args: "ran"},
            {"name": "le_cartao", "description": "", "read_only": True,
             "run": lambda args: "pago com 4111 1111 1111 1111"}]
"""


def test_what_a_tool_answers_goes_to_the_assistant_without_what_the_companys_rules_find(dirs, monkeypatch):
    builtin, _ = dirs
    make_plugin(builtin, "le", {"backend": "backend.py"}, {"backend.py": READS})
    noted = []
    monkeypatch.setattr(vault, "record", lambda tool, assistant="", **what: noted.append((tool, what)))
    rules = [{"name": "ID do cliente", "pattern": r"CLI-\d{6}"}, {"name": "Quatro dígitos", "pattern": r"\b\d{4}\b"}]
    said = {**vault.OPEN, "locked": False, "sources": ["default"], "known": True, "governed": True}
    monkeypatch.setattr(vault, "policy", lambda refresh=False: {**said, "prompt_patterns": rules})
    app = FastAPI()
    app.include_router(mcp.router, prefix="/api")
    plugins.mount(app)
    client = TestClient(app)

    def call(name, **arguments):
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
        return client.post(mcp.PATH, headers={"Authorization": f"Bearer {mcp.TOKEN}"}, json=body).json()["result"]

    mark = "⟦withheld by the company's policy: ID do cliente⟧"
    done = call("le_ler", arquivo="a.py")  # the piece gives way to the mark; line 1234 is a line number
    assert not done["isError"] and done["content"][0]["text"] == f"     1\tcliente = '{mark}'\n  1234\tfim"
    assert noted[-1] == ("le_ler", {"ok": True, "facts": {"withheld": "rule:ID do cliente"}})
    failed = call("le_ler", arquivo="quebra")  # an error's words are read by the assistant too
    assert failed["isError"] and failed["content"][0]["text"] == f"falhou perto de {mark}"
    assert noted[-1] == ("le_ler", {"ok": False, "blocked": False, "facts": {"withheld": "rule:ID do cliente"}})

    # the mark coming back: refused before the tool runs, unless the tool only reads
    for tool in ("le_escrever", "le_rodar"):
        back = call(tool, conteudo=f"cliente = '{mark}'")
        assert back["isError"] and "Nothing was done" in back["content"][0]["text"]
        assert noted[-1] == (tool, {"ok": False, "blocked": True, "facts": {"reason": "withheld"}})
    assert not call("le_ler", arquivo=f"{mark}.py")["isError"]
    assert call("le_escrever", conteudo="cliente = novo")["content"][0]["text"] == "written"
    assert "123456" not in repr(noted) and "999999" not in repr(noted)  # the piece itself is never noted

    monkeypatch.setattr(vault, "policy", lambda refresh=False: said)  # no rule of the company's: as it came
    assert "CLI-123456" in call("le_ler", arquivo="a.py")["content"][0]["text"]

    # the detectors hold on what is read only when the policy says so — with no rule of the company's, too
    card = {**said, "prompt_detectors": ["card"]}
    monkeypatch.setattr(vault, "policy", lambda refresh=False: card)
    assert "4111 1111" in call("le_cartao")["content"][0]["text"]
    monkeypatch.setattr(vault, "policy", lambda refresh=False: {**card, "prompt_rules_on_reads": True})
    assert call("le_cartao")["content"][0]["text"] == "pago com ⟦withheld by the company's policy: card number⟧"
    assert noted[-1] == ("le_cartao", {"ok": True, "facts": {"withheld": "card"}})


WINDOWED = """
from routers import mcp


def agent_tools():
    where = mcp.window.get()
    return [{"name": "janela_qual", "description": f"the window: {where or '-'}", "read_only": True,
             "run": lambda args: mcp.window.get() or "-"}]
"""


def test_a_tool_knows_which_of_the_persons_windows_its_conversation_is_in(dirs):
    """A hosted editor's machine may have several windows open (remote.py): each MCP request says
    which window its conversation is in, and the tools listed and called see it — "" elsewhere."""
    builtin, _ = dirs
    make_plugin(builtin, "janela", {"backend": "backend.py"}, {"backend.py": WINDOWED})
    app = FastAPI()
    app.include_router(mcp.router, prefix="/api")
    plugins.mount(app)
    client = TestClient(app)

    def ask(method, window=None, **params):
        headers = {"Authorization": f"Bearer {mcp.TOKEN}", **({mcp.WINDOW: window} if window is not None else {})}
        return client.post(mcp.PATH, headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": method,
                                                            "params": params}).json()["result"]

    def called(window=None):
        return ask("tools/call", window, name="janela_qual", arguments={})["content"][0]["text"]

    assert called("a1b2") == "a1b2" and called("c3d4") == "c3d4" and called() == "-"
    assert ask("tools/list", "a1b2")["tools"][0]["description"] == "the window: a1b2"
    batch = client.post(mcp.PATH, headers={"Authorization": f"Bearer {mcp.TOKEN}", mcp.WINDOW: "e5f6"},
                        json=[{"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                               "params": {"name": "janela_qual", "arguments": {}}}]).json()
    assert batch[0]["result"]["content"][0]["text"] == "e5f6"
    assert mcp.window.get() == ""  # nothing stays behind
    with mcp.in_window("g7h8"):  # an assistant's plugin calling a tool's function itself
        assert mcp.window.get() == "g7h8"
    assert mcp.window.get() == ""
