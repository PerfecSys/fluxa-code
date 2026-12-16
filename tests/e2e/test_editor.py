"""Opening, editing and saving a file; the command palette; the find widget; going to a line."""

from conftest import api, reload


def test_empty_assistant_panel_gives_its_space_to_the_editor(page):
    page.set_viewport_size({"width": 1024, "height": 768})
    editor = page.locator(".ce-main")
    panel = page.locator("#ce-assistant-panel")
    available = editor.bounding_box()["width"]
    assert panel.is_hidden()
    page.get_by_role("button", name="Abrir painel do assistente").click()
    panel.locator(".ce-assistant-none").wait_for()
    assert editor.bounding_box()["width"] + panel.bounding_box()["width"] == available
    page.get_by_role("button", name="Fechar painel do assistente").click()
    assert panel.is_hidden()
    assert editor.bounding_box()["width"] == available


def test_a_narrow_window_keeps_room_for_the_editor_and_nothing_spills_out(page):
    """A39: at 760 px with the assistant open the editor was left 120 px; at 420 px the top bar
    pushed the page wider than the window."""
    page.set_viewport_size({"width": 760, "height": 700})
    page.get_by_role("button", name="Abrir painel do assistente").click()
    page.locator("#ce-assistant-panel .ce-assistant-none").wait_for()
    assert page.locator(".ce-main").bounding_box()["width"] >= 760 / 3
    page.get_by_role("button", name="Fechar painel do assistente").click()

    page.set_viewport_size({"width": 420, "height": 700})
    page.wait_for_timeout(200)
    assert page.evaluate("document.documentElement.scrollWidth") <= 420
    settings = page.get_by_role("button", name="Configurações").bounding_box()
    assert settings["x"] + settings["width"] <= 420
    assert page.locator(".ce-main").bounding_box()["width"] >= 420 / 3

    # a wide window keeps what was dragged: the assistant at 600 px is 600 px
    page.set_viewport_size({"width": 1400, "height": 900})
    page.get_by_role("button", name="Abrir painel do assistente").click()
    panel = page.locator("#ce-assistant-panel")
    panel.locator(".ce-assistant-none").wait_for()
    handle = page.locator(".ce-chat-sidebar > .ce-resize-x").bounding_box()
    x, y = handle["x"] + handle["width"] / 2, handle["y"] + 200
    width = panel.bounding_box()["width"]
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x - (600 - width) / 2, y, steps=4)
    page.mouse.move(x - (600 - width), y, steps=4)
    page.mouse.up()
    assert abs(page.locator(".ce-chat-sidebar").bounding_box()["width"] - 600) <= 2


def test_registered_assistant_can_reopen_its_panel_with_a_draft(page):
    page.route("**/api/config/storage", lambda route: route.fulfill(json={"ce-show-assistant": "null"}))
    page.route("**/api/plugins", lambda route: route.fulfill(json={"plugins": [
        {"id": "teste", "enabled": True, "frontend": "/assistant-test.js", "styles": []},
    ]}))
    page.route("**/assistant-test.js", lambda route: route.fulfill(content_type="text/javascript", body="""
        import { h } from "/dist/fluxaway.js";
        export function activate(ctx) {
            ctx.registerAssistant({ id: "chat", label: "Teste", render: () => h("textarea", {id: "rascunho"}) });
            window.abrirAssistente = () => ctx.app.showAssistant("teste:chat");
        }
    """))
    reload(page)
    draft = page.locator("#rascunho")
    draft.fill("em andamento")
    page.get_by_role("button", name="Fechar painel do assistente").click()
    assert draft.is_hidden()
    page.evaluate("window.abrirAssistente()")
    draft.wait_for()
    assert draft.input_value() == "em andamento"


ASSISTANT = """
    import { h } from "/dist/fluxaway.js";
    export function activate(ctx) {
        let asking = false;
        ctx.registerAssistant({ id: "chat", label: "Teste", render: () => h("div", { id: "conversa" },
            asking && h("div", { className: "ce-agent-tool is-waiting" }, "Posso editar?")) });
        window.perguntar = (value) => { asking = value; ctx.refresh(); };
    }
"""


def _with_an_assistant(page, storage="{}"):
    page.route("**/api/config/storage", lambda route: route.fulfill(body=storage, content_type="application/json"))
    # what the page loaded before the route (the module's server keeps what earlier tests left) goes:
    # `storage` is all there is
    page.evaluate("localStorage.clear()")
    page.route("**/api/plugins", lambda route: route.fulfill(json={"plugins": [
        {"id": "teste", "enabled": True, "frontend": "/assistant-test.js", "styles": []},
    ]}))
    page.route("**/assistant-test.js", lambda route: route.fulfill(content_type="text/javascript", body=ASSISTANT))
    reload(page)
    page.locator("#conversa").wait_for(state="attached")


def test_a_question_with_the_assistant_panel_closed_shows_on_its_button(page):
    _with_an_assistant(page)
    page.get_by_role("button", name="Fechar painel do assistente").click()
    button = page.get_by_role("button", name="Abrir painel do assistente")
    assert button.get_attribute("aria-label") == "Abrir painel do assistente"
    page.evaluate("window.perguntar(true)")
    page.locator(".ce-topbar-asking").wait_for()
    assert button.get_attribute("aria-label").endswith("Teste está esperando a sua resposta")
    assert page.get_by_text("Teste está esperando a sua resposta", exact=True).count() == 1  # the message
    assert page.locator("#ce-assistant-panel").is_hidden()  # closed by the person: it stays closed
    page.evaluate("window.perguntar(false)")  # answered, or the assistant was stopped
    page.locator(".ce-topbar-asking").wait_for(state="detached")
    page.evaluate("window.perguntar(true)")
    page.locator(".ce-topbar-asking").click()
    page.get_by_text("Posso editar?").wait_for()
    assert page.locator(".ce-topbar-asking").count() == 0  # on screen: nothing to tell


def test_the_editor_opens_with_the_width_it_keeps(page):
    _with_an_assistant(page)
    page.wait_for_function("localStorage.getItem('ce-had-assistant') === 'true'")
    page.unroute("**/api/config/storage")
    page.route("**/api/config/storage", lambda route: route.fulfill(json={}))  # this page's own is all there is
    held = []
    page.unroute("**/api/plugins")
    page.route("**/api/plugins", lambda route: held.append(route))  # the plugins are slow to load
    reload(page)
    before = page.locator(".ce-main").bounding_box()["width"]
    page.wait_for_timeout(100)
    assert held and not page.locator("#conversa").count()
    held[0].fulfill(json={"plugins": [{"id": "teste", "enabled": True, "frontend": "/assistant-test.js", "styles": []}]})
    page.locator("#conversa").wait_for()
    assert page.locator(".ce-main").bounding_box()["width"] == before


def test_search_keeps_what_it_found_until_the_next_answer(page, server):
    (server.root / "lista.txt").write_text("zebra\nzebu\nzero\n", encoding="utf-8")
    reload(page)
    page.keyboard.press("Control+Shift+f")
    field = page.locator(".ce-search-input")
    field.fill("zeb")
    matches = page.locator(".ce-search-match")
    page.wait_for_function("document.querySelectorAll('.ce-search-match').length === 2")
    held = []
    page.route("**/api/fs/search?**", lambda route: held.append(route))
    with page.expect_request("**/api/fs/search?**"):
        field.fill("zebr")
        assert matches.count() == 2  # while it waits to ask…
    assert matches.count() == 2  # …and while the answer doesn't come
    page.locator(".ce-search-status", has_text="Buscando").wait_for()
    held[0].fulfill(json={"results": [], "truncated": False})
    page.wait_for_function("!document.querySelector('.ce-search-match')")


def test_search_resets_on_project_change_and_when_cleared_in_flight(page, server):
    other = server.tmp / "outro-projeto"
    other.mkdir()
    (server.root / "busca.txt").write_text("somente no primeiro")
    (other / "busca.txt").write_text("somente no segundo")
    # Make the other project available from the picker's recent folders.
    for folder in (other, server.root):
        api(page, "put", "/api/config", data={"workspaceRoot": str(folder)})
    reload(page)
    page.keyboard.press("Control+Shift+f")
    field = page.locator(".ce-search-input")
    field.fill("primeiro")
    page.locator(".ce-search-match", has_text="primeiro").wait_for()
    page.locator(".ce-menubar").get_by_text("Arquivo").click()
    page.locator(".m-menu").get_by_text("Abrir pasta").click()
    page.locator(".ce-picker-recent-item", has_text=str(other)).click()
    page.locator(".ce-topbar-workspace", has_text=str(other)).wait_for()
    assert field.input_value() == ""
    assert not page.locator(".ce-search-match").count()
    field.fill("segundo")
    page.locator(".ce-search-match", has_text="segundo").wait_for()

    pending = []
    page.route("**/api/fs/search?**", lambda route: pending.append(route))
    with page.expect_request("**/api/fs/search?**"):
        field.fill("consulta pendente")
    field.fill("")
    page.locator(".ce-search-status", has_text="Digite ao menos").wait_for()
    for route in pending:
        route.fulfill(json={"results": [], "truncated": False})
    assert not page.locator(".ce-search-match").count()
    api(page, "put", "/api/config", data={"workspaceRoot": str(server.root)})


def test_a_file_opens_from_the_tree_and_saves_with_ctrl_s(page, server):
    (server.root / "ola.py").write_text("print('oi')\n", encoding="utf-8")
    reload(page)
    page.click("text=ola.py")
    page.wait_for_selector(".CodeMirror")
    page.wait_for_function("document.querySelector('.CodeMirror').CodeMirror.getValue().includes('oi')")
    page.evaluate("document.querySelector('.CodeMirror').CodeMirror.setValue(\"print('tchau')\\n\")")
    page.wait_for_selector(".ce-tab-dirty")
    page.keyboard.press("Control+s")
    page.wait_for_function("!document.querySelector('.ce-tab-dirty')")
    assert (server.root / "ola.py").read_text(encoding="utf-8") == "print('tchau')\n"


def test_the_command_palette_runs_a_command(page, server):
    page.keyboard.press("Control+Shift+p")
    page.wait_for_selector("input[placeholder='Digite um comando…']")
    page.keyboard.type("painel git")
    page.keyboard.press("Enter")
    page.wait_for_selector(".ce-git-header")
    assert page.is_visible(".ce-git-header .ce-git-title")


def test_help_about_shows_the_version_installed(page, server):
    version = api(page, "get", "/api/config/version")["version"]
    page.click(".ce-menubar >> text=Ajuda")
    page.click(".m-menu >> text=Sobre o Fluxa Code")
    page.wait_for_selector(f".ce-about-version:has-text('Versão {version}')")
    assert "Fluxa Code" in page.inner_text(".ce-about-name")
    page.click(".m-dialog >> text=Fechar")
    page.wait_for_selector(".ce-about", state="detached")
    # the palette has it too, for whoever looks for the version there
    page.keyboard.press("Control+Shift+p")
    page.wait_for_selector("input[placeholder='Digite um comando…']")
    page.keyboard.type("versão")
    page.keyboard.press("Enter")
    page.wait_for_selector(f".ce-about-version:has-text('Versão {version}')")


def test_the_find_widget_counts_the_matches(page, server):
    (server.root / "texto.txt").write_text("um dois\ndois três\n", encoding="utf-8")
    reload(page)
    page.click("text=texto.txt")
    page.wait_for_selector(".CodeMirror")
    page.click(".CodeMirror")
    page.keyboard.press("Control+f")
    page.wait_for_selector(".ce-find")
    page.keyboard.type("dois")
    page.wait_for_function("document.querySelector('.ce-find').innerText.includes('2')")


def test_a_new_file_from_the_palette_lands_in_the_tree(page, server):
    page.keyboard.press("Control+Alt+n")
    page.wait_for_selector(".m-dialog input")
    page.keyboard.type("novo.md")
    page.keyboard.press("Enter")
    page.wait_for_selector(".ce-tab:has-text('novo.md')")
    assert (server.root / "novo.md").exists()
    assert "novo.md" in [c["label"] for c in api(page, "get", "/api/fs/tree")["tree"]["children"]]


def test_go_to_line_opens_with_the_line_selected(page, server):
    """Ctrl+G on line 4, then 12: line 12, not 412."""
    (server.root / "linhas.txt").write_text("".join(f"linha {n}\n" for n in range(1, 201)), encoding="utf-8")
    reload(page)
    page.click("text=linhas.txt")
    page.wait_for_selector(".CodeMirror")
    line = "document.querySelector('.CodeMirror').CodeMirror.getCursor().line + 1"
    page.evaluate("document.querySelector('.CodeMirror').CodeMirror.setCursor(3, 0)")
    page.click(".CodeMirror-lines >> text=linha 4")
    page.keyboard.press("Control+g")
    page.wait_for_selector(".CodeMirror-dialog input")
    assert page.input_value(".CodeMirror-dialog input") == "4"
    page.keyboard.type("12")
    page.keyboard.press("Enter")
    assert page.evaluate(line) == 12
    # from the menu too, with a column
    page.click(".ce-menubar >> text=Editar")
    page.click("text=Ir para a linha…")
    page.wait_for_selector(".CodeMirror-dialog input")
    page.keyboard.type("30:3")
    page.keyboard.press("Enter")
    assert page.evaluate(line) == 30
    # Find, from the same menu, keeps the focus on its field
    page.click(".ce-menubar >> text=Editar")
    page.click(".m-menu >> text=/^Buscar/")
    page.wait_for_selector(".ce-find input")
    page.keyboard.type("linha 77")
    page.wait_for_function("document.querySelector('.ce-find input').value === 'linha 77'")


def test_search_leaves_out_what_git_ignores_and_brings_it_back(page, server):
    project = server.tmp / "com-gitignore"
    (project / "gerado").mkdir(parents=True)
    (project / "app.py").write_text("procurado = 1\n", encoding="utf-8")
    (project / "gerado" / "saida.txt").write_text("procurado\n", encoding="utf-8")
    (project / ".gitignore").write_text("gerado/\n", encoding="utf-8")
    server.git("init", "-q", str(project))
    before = api(page, "get", "/api/config")["workspaceRoot"]
    try:
        api(page, "put", "/api/config", data={"workspaceRoot": str(project)})
        reload(page)
        page.keyboard.press("Control+Shift+f")
        page.locator(".ce-search-input").fill("procurado")
        page.locator(".ce-search-status", has_text="1 arquivo ignorado pelo git ficou de fora").wait_for()
        assert page.locator(".ce-search-file-name").all_inner_texts() == ["app.py"]
        page.click("button[title^='Buscar também nos arquivos que o git ignora']")
        page.wait_for_function("document.querySelectorAll('.ce-search-file-name').length === 2")
        assert "ficou de fora" not in page.inner_text(".ce-search-status")
    finally:
        api(page, "put", "/api/config", data={"workspaceRoot": before})
