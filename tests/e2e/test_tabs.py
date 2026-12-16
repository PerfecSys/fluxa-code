"""Open files and what happens to them: renamed or moved in the tree, saved while the editor
looks at the disk, checked for errors, kept open by a plugin."""

import re

from conftest import api, reload

TEXT = "document.querySelector('.ce-editor-group-active .CodeMirror').CodeMirror"


def _fresh(page) -> None:
    """The window again, without the tabs and groups the previous test left in its session."""
    reload(page)
    page.wait_for_load_state("networkidle")
    while tabs := page.locator(".ce-tab").count():
        page.keyboard.press("Alt+w")
        page.wait_for_function("(n) => document.querySelectorAll('.ce-tab').length < n", arg=tabs)


def _open(page, name: str) -> None:
    page.locator(f".ce-sidebar >> text='{name}'").first.click()
    page.wait_for_selector(f".ce-editor-group-active .ce-tab:has-text('{name}')")
    page.wait_for_selector(".ce-editor-group-active .CodeMirror")


def _menu(page, name: str, item: str) -> None:
    page.locator(f".ce-sidebar >> text='{name}'").first.click(button="right")
    page.locator(f"text=/{item}/").locator("visible=true").last.click()


def test_a_renamed_file_keeps_its_tab_and_its_unsaved_text(page, server):
    (server.root / "antes.txt").write_text("um\n", encoding="utf-8")
    (server.root / "outro.txt").write_text("dois\n", encoding="utf-8")
    (server.root / "pasta").mkdir()
    _fresh(page)
    _open(page, "outro.txt")
    _open(page, "antes.txt")
    page.keyboard.press("Control+\\")  # and in a second group
    page.wait_for_function("document.querySelectorAll('.ce-editor-group').length === 2")
    page.evaluate(f"{TEXT}.setValue('não salvo')")
    page.wait_for_selector(".ce-tab-dirty")

    _menu(page, "antes.txt", "Renomear")
    page.fill(".m-dialog input", "depois.txt")
    page.keyboard.press("Enter")
    page.wait_for_function("[...document.querySelectorAll('.ce-tab')].filter((t) => t.innerText.includes('depois.txt')).length === 2")
    assert page.evaluate(f"{TEXT}.getValue()") == "não salvo"
    assert page.locator(".ce-tab:has-text('antes.txt')").count() == 0
    page.keyboard.press("Control+s")
    page.wait_for_function("!document.querySelector('.ce-tab-dirty')")
    assert (server.root / "depois.txt").read_text(encoding="utf-8") == "não salvo"
    assert not (server.root / "antes.txt").exists()

    # the tabs still answer: another file deleted, its tab goes and the renamed one stays
    _menu(page, "outro.txt", "Excluir")
    page.click(".m-dialog button:has-text('Confirmar')")
    page.wait_for_function("![...document.querySelectorAll('.ce-tab')].some((t) => t.innerText.includes('outro.txt'))")
    assert page.locator(".ce-tab:has-text('depois.txt')").count() == 2


def test_a_moved_folder_takes_its_open_files_along(page, server):
    (server.root / "src").mkdir()
    (server.root / "src" / "um.txt").write_text("um\n", encoding="utf-8")
    _fresh(page)
    page.locator(".ce-sidebar >> text='src'").first.click()
    _open(page, "um.txt")
    page.locator(".ce-tab:has-text('um.txt')").click(button="right")
    page.locator("text=/^Fixar/").locator("visible=true").last.click()
    page.wait_for_selector(".ce-tab-pinned:has-text('um.txt')")
    _menu(page, "src", "Renomear")
    page.fill(".m-dialog input", "fonte")
    page.keyboard.press("Enter")
    page.wait_for_selector(".ce-sidebar >> text='fonte'")
    assert page.locator(".ce-tab-pinned:has-text('um.txt')").count() == 1
    page.evaluate(f"{TEXT}.setValue('mudou')")
    page.wait_for_selector(".ce-tab-dirty")
    page.keyboard.press("Control+s")
    page.wait_for_function("!document.querySelector('.ce-tab-dirty')")
    assert (server.root / "fonte" / "um.txt").read_text(encoding="utf-8") == "mudou"


def _ask_the_disk(page) -> None:
    """What the editor does every few seconds, now."""
    with page.expect_response("**/api/fs/stat"):
        page.evaluate("window.dispatchEvent(new Event('focus'))")
    page.wait_for_timeout(300)


def test_switching_tabs_preserves_undo_selection_and_scroll(page, server):
    (server.root / "longo.txt").write_text("linha\n" * 300, encoding="utf-8")
    (server.root / "curto.txt").write_text("curto", encoding="utf-8")
    _fresh(page)
    _open(page, "longo.txt")
    page.evaluate(f"{TEXT}.setCursor(160, 0); {TEXT}.focus()")
    page.keyboard.insert_text("mudou")
    page.evaluate(f"{TEXT}.setSelection({{line:160,ch:0}}, {{line:160,ch:5}})")
    page.wait_for_function(f"{TEXT}.getScrollInfo().top > 0")
    top = page.evaluate(f"{TEXT}.getScrollInfo().top")
    _open(page, "curto.txt")
    assert page.evaluate(f"{TEXT}.historySize().undo") == 0
    page.locator(".ce-tab", has_text="longo.txt").click()
    page.wait_for_function(f"{TEXT}.getSelection() === 'mudou'")
    assert page.evaluate(f"{TEXT}.getCursor().line") == 160
    assert abs(page.evaluate(f"{TEXT}.getScrollInfo().top") - top) <= 1
    page.keyboard.press("Control+z")
    page.wait_for_function(f"{TEXT}.getLine(160) === 'linha'")
    page.keyboard.press("Control+Alt+ArrowRight")
    page.wait_for_function(f"{TEXT}.hasFocus() && {TEXT}.getValue() === 'curto'")
    page.keyboard.press("Control+Alt+ArrowLeft")
    page.wait_for_function(f"{TEXT}.hasFocus() && {TEXT}.getCursor().line === 160")
    page.keyboard.press("Control+y")
    page.wait_for_function(f"{TEXT}.getLine(160) === 'mudoulinha'")
    page.keyboard.press("Control+s")
    page.wait_for_selector(".ce-tab-dirty", state="detached")


def test_saving_while_the_disk_is_looked_at_is_not_a_change_from_outside(page, server):
    (server.root / "lento.txt").write_text("um\n", encoding="utf-8")
    _fresh(page)
    _open(page, "lento.txt")
    _ask_the_disk(page)

    # the file is written, its answer still on the way; the person goes on typing
    held = []
    page.route("**/api/fs/file?path=lento.txt", lambda route: held.append((route, route.fetch()))
               if route.request.method == "PUT" else route.continue_())
    page.evaluate(f"{TEXT}.setValue('dois')")
    page.keyboard.press("Control+s")
    while not held:
        page.wait_for_timeout(50)
    page.evaluate(f"{TEXT}.setValue('dois e mais')")
    _ask_the_disk(page)
    assert page.locator(".m-dialog").count() == 0
    route, response = held[0]
    route.fulfill(response=response)
    page.wait_for_selector(".m-toast:has-text('Salvo'), [class*=toast]:has-text('Salvo')")
    _ask_the_disk(page)
    assert page.locator(".m-dialog").count() == 0
    assert page.evaluate(f"{TEXT}.getValue()") == "dois e mais"

    # the other way round: the disk was looked at before the write, and answers after it
    page.unroute("**/api/fs/file?path=lento.txt")
    asked = []
    page.route("**/api/fs/stat", lambda route: asked.append((route, route.fetch())))
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    while not asked:
        page.wait_for_timeout(50)
    page.keyboard.press("Control+s")
    page.wait_for_function("!document.querySelector('.ce-tab-dirty')")
    page.evaluate(f"{TEXT}.setValue('dois, e muito mais')")
    asked[0][0].fulfill(response=asked[0][1])
    page.wait_for_timeout(400)
    assert page.locator(".m-dialog").count() == 0
    assert page.evaluate(f"{TEXT}.getValue()") == "dois, e muito mais"
    page.unroute("**/api/fs/stat")

    # what really comes from outside still asks
    (server.root / "lento.txt").write_text("de fora\n", encoding="utf-8")
    _ask_the_disk(page)
    page.wait_for_selector(".m-dialog:has-text('mudou no disco')")


def test_checking_the_syntax_says_what_the_margin_says(page, server):
    samples = {"erro.js": "var a = ;\n", "erro.json": '{"a": 1,}\n', "erro.yaml": "a: [1, 2\nb: 3\n",
               "erro.sql": "select * from (a\n", "erro.py": "import os\ndef f(:\n", "erro.css": "a { color: red\n"}
    for name, text in {**samples, "certo.js": "const a = 1;\nconsole.log(a);\n", "main.go": "package main\n"}.items():
        (server.root / name).write_text(text, encoding="utf-8")
    _fresh(page)
    button = page.locator(".ce-editor-group-active button[title='Conferir a sintaxe']")
    for name in samples:
        _open(page, name)
        button.click()
        said = page.locator(".ce-editor-group-active .nce-diagnostics, .ce-editor-group-active [class*=nce-diag]").first
        page.wait_for_function("[...document.querySelectorAll('[class*=nce-diag]')].some((e) => /Linha \\d+/.test(e.innerText))")
        assert "Nenhum erro" not in said.inner_text(), name
    _open(page, "certo.js")
    button.click()
    page.wait_for_function("[...document.querySelectorAll('[class*=nce-diag]')].some((e) => e.innerText.includes('Nenhum erro encontrado'))")
    _open(page, "main.go")
    assert button.count() == 0  # nothing here reads Go: no button, rather than "no errors"
    # a check that couldn't run says so (and the margin, which uses the same one, stays quiet)
    page.route("**/api/fs/lint", lambda route: route.fulfill(status=500, body="{}"))
    _open(page, "erro.py")
    page.evaluate(f"{TEXT}.setValue('def g(:')")
    button.click()
    page.wait_for_function("[...document.querySelectorAll('[class*=nce-diag]')].some((e) => e.innerText.includes('Não deu para conferir'))")
    page.wait_for_timeout(800)  # the margin's own check, a moment after the typing
    page.evaluate(f"{TEXT}.setValue('')")
    page.keyboard.press("Control+s")


def test_the_code_toolbar_speaks_the_interfaces_language(page, server):
    (server.root / "barra.js").write_text("const a = 1;\nconsole.log(a);\n", encoding="utf-8")

    def titles() -> list[str]:
        return page.locator(".ce-editor-group-active .ce-editor-cm [title]").evaluate_all(
            "(all) => all.map((e) => e.title).filter(Boolean)")

    _fresh(page)
    _open(page, "barra.js")
    assert titles() == ["Linguagem", "Desfazer", "Refazer", "Recuar automaticamente", "Comentar a linha", "Buscar",
                        "Conferir a sintaxe", "Aumentar a letra", "Diminuir a letra", "Tela cheia", "Limpar"]
    asked = []
    page.once("dialog", lambda dialog: (asked.append(dialog.message), dialog.dismiss()))
    page.click(".ce-editor-group-active button[title='Limpar']")
    assert asked == ["Apagar todo o texto do editor?"] and page.evaluate(f"{TEXT}.getValue()").startswith("const a")

    api(page, "put", "/api/config", data={"language": "en"})
    try:
        reload(page)
        page.wait_for_selector(".ce-editor-group-active .CodeMirror")
        assert titles() == ["Language", "Undo", "Redo", "Auto-indent", "Comment line", "Search",
                            "Check syntax", "Increase font", "Decrease font", "Full screen", "Clear"]
    finally:
        api(page, "put", "/api/config", data={"language": "pt-BR"})


MODERN_JS = """import data from './data.json' with { type: 'json' };
class Store {
  #items = [];
  static limit = 1_000;
  add(item) { this.last ??= item; this.#items.push(item); }
}
const answer = await fetch('/x', { signal: new AbortController().signal });
console.log(data, new Store(), answer, /[\\p{L}--[a-z]]/v, "\\u{1F600}",
  answer.ok
    ? 1
    : 2);
"""
MODERN_CSS = """@layer base, page;
@import url('x.css') layer(base);
@property --size { syntax: '<length>'; inherits: false; initial-value: 0px; }
@font-face { font-family: X; src: url(x.woff2); font-display: swap; }
.card { container: card / inline-size; color: oklch(70% 0.1 200); --Any: { a: b };
  &:hover { inset: 0; }
  > .title { display: -webkit-box; display: flex; }
}
@container card (400px <= width <= 700px) { .card:has(> img) { gap: 1px } }
"""


def _lint(page, language: str, code: str) -> list[tuple]:
    found = page.evaluate("""async ([code, language]) => (await import("/components/editor/linters.js")).lintCode(code, language)""",
                          [code, language])
    return [(d["severity"], d["line"], d["col"], d["message"]) for d in found]


def test_code_of_today_is_not_an_error(page, server):
    for name, text in {"moderno.js": MODERN_JS, "moderno.css": MODERN_CSS}.items():
        (server.root / name).write_text(text, encoding="utf-8")
    _fresh(page)
    button = page.locator(".ce-editor-group-active button[title='Conferir a sintaxe']")
    for name in ("moderno.js", "moderno.css"):
        _open(page, name)
        button.click()
        page.wait_for_function("[...document.querySelectorAll('[class*=nce-diag]')].some((e) => e.innerText.includes('Nenhum erro encontrado'))")
        page.wait_for_timeout(800)  # the margin's own check
        assert page.locator(".ce-editor-group-active .CodeMirror-lint-marker").count() == 0, name
    assert _lint(page, "javascript", MODERN_JS) == []
    assert _lint(page, "css", MODERN_CSS) == []
    assert _lint(page, "javascript", "const A = () => <b>{1}</b>;\nconsole.log(A);\n") == []
    # the margin does mark what is wrong
    page.evaluate(f"{TEXT}.setValue('a {{ color: red; ')")
    page.wait_for_selector(".ce-editor-group-active .CodeMirror-lint-marker-error")


def test_what_is_wrong_in_javascript(page, server):
    def lint(code):
        return _lint(page, "javascript", code)
    # what the parser stops at, and what it reads past: both with the place
    assert lint("var a = ;\n") == [("error", 1, 9, "Unexpected token")]
    assert lint("let a;\nconst b;\n") == [("error", 2, 8, "Missing initializer in const declaration.")]
    assert lint("let a;\nlet a;\n") == [("error", 2, 5, "Identifier 'a' has already been declared.")]
    assert [d[:3] for d in lint("class A { x = 1; m() { return this.#y; } }\n")] == [("error", 1, 36)]
    assert [d[:3] for d in lint("let ok;\nconst r = /(/;\n")] == [("error", 2, 11)]
    # what only JSHint sees
    assert lint("const a = 1;\na = 2;\n") == [("error", 2, 1, "Attempting to override 'a' which is a constant.")]
    assert lint("console.log(nada);\n") == [("warning", 1, 13, "'nada' is not defined.")]
    # strict mode's rules are errors in a module, not in a script
    assert [d[0] for d in lint("with (Math) { console.log(1); }\n")] == ["warning"]
    assert [d[0] for d in lint("export const a = 010;\n")] == ["error"]
    assert [d[0] for d in lint("'use strict';\nfunction f(a, a) { f(a); }\nf(1);\n")] == ["error"]


def test_what_is_wrong_in_css(page, server):
    def lint(code):
        return _lint(page, "css", code)
    assert lint("b { top: 0 }\na { color: red\n") == [("error", 2, 1, "Unclosed block")]
    assert lint("a { color red; }") == [("error", 1, 5, "Unknown word color")]
    assert [d[:3] for d in lint("a { color: ; }")] == [("error", 1, 5)]
    # the words: the browser's answer, as warnings
    assert lint("a { colr: red; }") == [("warning", 1, 5, "Propriedade desconhecida: colr")]
    assert lint("a { color: vermelho; }") == [("warning", 1, 5, "Valor que o navegador não reconhece para «color»: vermelho")]
    assert lint("a:::b { top: 0 }") == [("warning", 1, 1, "Seletor que o navegador não reconhece: a:::b")]
    assert lint("a { }") == [("warning", 1, 1, "Regra vazia")]
    assert lint("a { top: 0; top: 0; }") == [("warning", 1, 13, "A propriedade «top» aparece duas vezes nesta regra")]
    # made for one browser, or for CSS Modules: nothing to say
    assert lint("a::-moz-focus-inner { -moz-appearance: none; width: -moz-available; *zoom: 1; }") == []
    assert lint(":global(.x) { top: 0 } :export { main: red }") == []


def test_a_checker_that_does_not_load_says_so_and_is_tried_again(page, server):
    (server.root / "semrede.js").write_text("const a = ;\n", encoding="utf-8")
    page.route("**/plugins/babel.mjs", lambda route: route.abort())
    _fresh(page)
    _open(page, "semrede.js")
    button = page.locator(".ce-editor-group-active button[title='Conferir a sintaxe']")
    button.click()
    page.wait_for_function("[...document.querySelectorAll('[class*=nce-diag]')].some((e) => e.innerText.includes('Não deu para conferir'))")
    page.unroute("**/plugins/babel.mjs")
    button.click()
    page.wait_for_function("[...document.querySelectorAll('[class*=nce-diag]')].some((e) => /Linha 1: Unexpected token/.test(e.innerText))")


def test_clicking_a_groups_text_makes_it_the_active_one(page, server):
    """What acts on "the open file" (Ctrl+S, Ctrl+F, F5, the assistant) acts on the one being typed in."""
    for name in ("um.txt", "dois.txt"):
        (server.root / name).write_text("".join(f"{name} {i}\n" for i in range(1, 80)), encoding="utf-8")
    _fresh(page)
    _open(page, "um.txt")
    page.keyboard.press("Control+\\")
    page.wait_for_function("document.querySelectorAll('.ce-editor-group').length === 2")
    page.evaluate("""async () => {  // a jump, in the second group (a search's result does the same)
        const { contributions } = await import("/plugins.js");
        contributions.editors.push({ plugin: "teste", id: "olha", match: (file, app) => { window.seenApp = app; return 0; } });
    }""")
    page.locator(".ce-editor-group").nth(1).locator(".ce-tab").first.click()
    page.keyboard.press("Control+b")
    page.keyboard.press("Control+b")  # any render: the services reach the page
    page.wait_for_function("!!window.seenApp")
    page.evaluate("window.seenApp.openAt('um.txt', { line: 60 })")
    page.wait_for_function(f"{TEXT}.getCursor().line === 59")
    first, second = (page.locator(".ce-editor-group").nth(i) for i in (0, 1))
    active = "[...document.querySelectorAll('.ce-editor-group')].findIndex((g) => g.matches('.ce-editor-group-active'))"

    # the first group's text: a click there is enough
    page.locator(".ce-editor-group").first.locator(".ce-tab").first.click()
    _open(page, "dois.txt")
    second.locator(".CodeMirror-line:visible").first.click()
    page.wait_for_function(f"{active} === 1")
    first.locator(".CodeMirror-line:visible").nth(4).click()
    page.wait_for_function(f"{active} === 0")
    assert page.evaluate(f"{TEXT}.getCursor().line") == 4
    page.keyboard.type("x")
    page.keyboard.press("Control+s")
    page.wait_for_function("!document.querySelector('.ce-tab-dirty')")
    assert "x" in (server.root / "dois.txt").read_text(encoding="utf-8").splitlines()[4]
    page.keyboard.press("Control+f")
    page.wait_for_selector(".ce-editor-group-active .ce-find input")
    assert page.locator(".ce-find").count() == 1
    page.keyboard.press("Escape")

    # back to the second: the cursor is where it was clicked, not where the old jump went
    second.locator(".CodeMirror").evaluate("(el) => el.CodeMirror.scrollTo(0, 0)")
    second.locator(".CodeMirror-line:visible").nth(2).click()
    page.wait_for_function(f"{active} === 1")
    page.wait_for_timeout(300)
    assert page.evaluate(f"{TEXT}.getCursor().line") == 2
    # by the keyboard too
    first.locator(".CodeMirror textarea").first.focus()
    page.wait_for_function(f"{active} === 0")

    # the window again: each group and the active one as they were, whatever took the focus meanwhile
    for group in (0, 1):
        page.locator(".ce-editor-group").nth(group).locator(".CodeMirror-line:visible").first.click()
        page.wait_for_function(f"{active} === {group}")
        page.wait_for_timeout(1200)  # the session is saved a moment later
        reload(page)
        page.wait_for_function("document.querySelectorAll('.ce-editor-group .CodeMirror').length === 2")
        page.wait_for_timeout(800)
        assert page.evaluate(active) == group


def test_a_plugins_text_goes_into_the_editor_on_screen(page, server):
    """app.editorInsert: the code editor, or the plugin's own editor when that is what shows —
    and false when nothing took the text, so the plugin can do something else with it."""
    for name in ("um.visual", "velho.visual", "codigo.txt"):
        (server.root / name).write_text("antes", encoding="utf-8")
    _fresh(page)
    page.evaluate("""async () => {
        const { contributions } = await import("/plugins.js");
        const { h } = await import("/dist/fluxaway.js");
        contributions.editors.push({
            plugin: "teste", id: "visual", label: "Visual", sourceLabel: "Texto",
            match: (file, app) => { window.seenApp = app; return file.path.endsWith(".visual") ? 2 : 0; },
            render: ({ path, value, onChange, insertRef }) => {
                // an editor from before this has no insert
                if (path === "um.visual") insertRef.current = (text) => { onChange(`${value} <${text}>`); return true; };
                return h("div", { className: "visual-de-teste" }, value);
            },
        });
    }""")

    def insert(text: str) -> bool:
        return page.evaluate("(text) => window.seenApp.editorInsert(text)", text)

    def open_visual(name: str) -> None:
        page.locator(f".ce-sidebar >> text='{name}'").first.click()
        page.wait_for_selector(f".ce-editor-group-active .ce-tab-active:has-text('{name}')")
        page.wait_for_selector(".ce-editor-group-active .visual-de-teste")

    _open(page, "codigo.txt")
    assert insert("código ") is True and page.evaluate(f"{TEXT}.getValue()") == "código antes"
    open_visual("um.visual")
    assert insert("visual") is True
    page.wait_for_selector(".visual-de-teste:text-is('antes <visual>')")
    assert page.locator(".ce-tab-dirty").count() == 2
    # the same file as text: the code editor takes it
    page.click(".ce-editor-group-active button:text-is('Texto')")
    page.wait_for_selector(".ce-editor-group-active .CodeMirror")
    assert insert("texto ") is True and page.evaluate(f"{TEXT}.getValue()") == "texto antes <visual>"
    # an editor that doesn't take text, after one that did: not the other's
    page.click(".ce-editor-group-active button:text-is('Visual')")
    open_visual("velho.visual")
    assert insert("perdido") is False
    # in two groups, the active one's — here the code of the first, with the second's editor beside
    _open(page, "codigo.txt")
    page.keyboard.press("Control+\\")
    page.wait_for_function("document.querySelectorAll('.ce-editor-group').length === 2")
    open_visual("um.visual")
    page.locator(".ce-editor-group").first.locator(".CodeMirror").click()
    page.wait_for_selector(".ce-editor-group-active .CodeMirror")
    page.keyboard.press("Control+Home")
    assert insert("grupo ") is True and page.evaluate(f"{TEXT}.getValue()") == "grupo código antes"


def test_a_plugin_can_keep_the_tabs_open(page, server):
    """registerCloseGuard: asked with the files that leave the editor — not with one that
    another group still shows — and a guard that fails holds nothing."""
    for name in ("guarda.txt", "livre.txt"):
        (server.root / name).write_text("um\n", encoding="utf-8")
    _fresh(page)
    page.evaluate("""async () => {
        const { contributions } = await import("/plugins.js");
        window.asked = [];
        contributions.closeGuards.push({ beforeClose: () => { throw new Error("broken guard"); } });
        contributions.closeGuards.push({ beforeClose: async (files) => {
            window.asked.push(files.map((f) => f.path));
            return !files.some((f) => f.path === "guarda.txt") || window.mayLeave === true;
        } });
    }""")
    tab = ".ce-editor-group-active .ce-tab:has-text('{}')"
    _open(page, "livre.txt")
    page.keyboard.press("Alt+w")
    page.wait_for_selector(tab.format("livre.txt"), state="detached")
    _open(page, "guarda.txt")
    page.keyboard.press("Control+\\")  # in two groups: closing one of them asks nothing
    page.wait_for_function("document.querySelectorAll('.ce-editor-group').length === 2")
    page.keyboard.press("Alt+w")
    page.wait_for_function("document.querySelectorAll('.ce-editor-group').length === 1")
    assert page.evaluate("window.asked") == [["livre.txt"]]
    page.keyboard.press("Alt+w")
    page.wait_for_function("window.asked.length === 2")
    page.wait_for_timeout(200)
    assert page.locator(tab.format("guarda.txt")).count() == 1
    page.evaluate("window.mayLeave = true")
    page.keyboard.press("Alt+w")
    page.wait_for_selector(tab.format("guarda.txt"), state="detached")

    # another folder closes every file: asked the same way
    other = server.tmp / "outra"
    other.mkdir()
    _open(page, "guarda.txt")
    page.evaluate("window.mayLeave = false; window.asked = []")
    page.click("text=/^Arquivo$/")
    page.locator("text=/Abrir pasta/").locator("visible=true").first.click()
    page.fill(".ce-picker-input", f"{other}/")  # with the slash: the folder itself
    page.locator(".ce-picker-actions button").last.click()
    page.wait_for_function("window.asked.length === 1")
    page.wait_for_timeout(200)
    assert api(page, "get", "/api/config")["workspaceRoot"] == str(server.root)
    page.evaluate("window.mayLeave = true")
    page.locator(".ce-picker-actions button").last.click()
    page.wait_for_selector(".ce-tab", state="detached")
    assert api(page, "get", "/api/config")["workspaceRoot"] == str(other)
    api(page, "put", "/api/config", data={"workspaceRoot": str(server.root)})  # for the module's other tests


def test_a_linked_folder_shows_as_a_link_and_deleting_it_keeps_the_folder(page, server):
    import os
    import sys
    (server.root / "pasta-real").mkdir()
    (server.root / "pasta-real" / "dentro.txt").write_text("dentro\n", encoding="utf-8")
    if sys.platform == "win32":
        import _winapi
        _winapi.CreateJunction(str(server.root / "pasta-real"), str(server.root / "atalho"))
    else:
        os.symlink("pasta-real", server.root / "atalho")
    _fresh(page)
    link = page.locator(".ce-sidebar [data-id='atalho']")
    assert link.locator(".bi-folder-symlink").count() == 1
    link.click()
    page.wait_for_selector("[class*=toast]:has-text('é um link para \"pasta-real\"')")
    page.wait_for_selector(".ce-sidebar [data-id='pasta-real/dentro.txt']")  # where it leads, open in the tree
    assert page.locator(".ce-sidebar [data-id^='atalho/']").count() == 0
    # Go to file lists what is in it once, where it is
    page.keyboard.press("Control+p")
    page.keyboard.type("dentro")
    page.wait_for_selector(".ce-quickopen-item, [class*=quickopen] li")
    listed = page.locator(".ce-quickopen-item, [class*=quickopen] li").all_inner_texts()
    assert len(listed) == 1 and "pasta-real" in listed[0]
    page.keyboard.press("Escape")

    _menu(page, "atalho", "Excluir")
    assert "Excluir o link" in page.inner_text(".m-dialog")
    page.click(".m-dialog button:has-text('Confirmar')")
    page.wait_for_selector(".ce-sidebar [data-id='atalho']", state="detached")
    assert not os.path.lexists(server.root / "atalho")
    assert (server.root / "pasta-real" / "dentro.txt").read_text(encoding="utf-8") == "dentro\n"


def test_the_trees_menu_has_the_editors_icons_not_emoji(page, server):
    (server.root / "icones.txt").write_text("x\n", encoding="utf-8")
    _fresh(page)
    page.locator(".ce-sidebar >> text='icones.txt'").first.click(button="right")
    menu = page.locator("[role='menu']").locator("visible=true").last
    menu.wait_for()
    items = menu.locator("[role='menuitem']")
    assert items.count() >= 4
    for k in range(items.count()):
        assert items.nth(k).locator("i.bi").count() == 1
    assert not re.search(r"[\U0001F300-\U0001FAFF←-⇿✀-➿]", menu.inner_text())
    page.keyboard.press("Escape")


TOP_TEXT = """(() => {
  const cm = document.querySelector('.CodeMirror').CodeMirror;
  const at = cm.coordsChar({ left: 0, top: cm.getScrollInfo().top + 2 }, 'local');
  return [at.line, at.ch];
})()"""


def test_switching_tabs_leaves_long_paragraphs_where_they_were(page, server):
    """A book's chapter (paragraphs of thousands of characters): each switch of tabs moved the
    text — here, from the middle of a paragraph to the end of it. Sometimes it moved still,
    by a row or two: right after the mount CodeMirror scrolls to the document's old pixels."""
    para = ("Palavra comprida de um capítulo de livro, que segue sem quebra de linha. " * 30).strip()
    (server.root / "capitulo.md").write_text("\n\n".join(f"{i}. {para}" for i in range(60)) + "\n", encoding="utf-8")
    (server.root / "outro.txt").write_text("x\n", encoding="utf-8")
    reload(page)
    page.click("text=outro.txt")
    page.wait_for_selector(".CodeMirror")
    page.click("text=capitulo.md")
    page.wait_for_timeout(400)
    page.evaluate("document.querySelector('.CodeMirror').CodeMirror.scrollTo(null, 20000)")
    page.wait_for_timeout(300)
    where = page.evaluate(TOP_TEXT)
    assert where[1] > 0  # in the middle of a paragraph
    for _ in range(4):
        page.click(".ce-tab:has-text('outro.txt')")
        page.wait_for_timeout(200)
        page.click(".ce-tab:has-text('capitulo.md')")
        page.wait_for_timeout(400)
        assert page.evaluate(TOP_TEXT) == where


def test_a_jump_right_after_coming_back_stays_where_it_went(page, server):
    """The tab that comes back holds its top for a moment against CodeMirror's own scrolls; a
    jump the person asks for in that moment (go to line, a search result) is not undone."""
    para = ("Palavra comprida de um capítulo de livro, que segue sem quebra de linha. " * 30).strip()
    (server.root / "capitulo.md").write_text("\n\n".join(f"{i}. {para}" for i in range(60)) + "\n", encoding="utf-8")
    (server.root / "outro.txt").write_text("x\n", encoding="utf-8")
    reload(page)
    page.click("text=outro.txt")
    page.wait_for_selector(".CodeMirror")
    page.click("text=capitulo.md")
    page.wait_for_timeout(400)
    page.evaluate("document.querySelector('.CodeMirror').CodeMirror.scrollTo(null, 20000)")
    page.wait_for_timeout(300)
    page.click(".ce-tab:has-text('outro.txt')")
    page.wait_for_timeout(200)
    page.click(".ce-tab:has-text('capitulo.md')")
    page.wait_for_timeout(50)
    page.evaluate("""() => { const cm = document.querySelector('.CodeMirror').CodeMirror;
        cm.setCursor({ line: 2, ch: 0 }); cm.scrollIntoView(null, 100); }""")  # as Ctrl+G does
    page.wait_for_timeout(1500)
    assert page.evaluate(TOP_TEXT)[0] <= 2

