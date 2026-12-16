"""The code editor's keys and looks: several cursors on occurrences side by side, Esc out of full
screen, the code's colours with the light theme, the column rulers."""

from conftest import api, reload, wait_for

TEXT = "document.querySelector('.ce-editor-group-active .CodeMirror').CodeMirror"


def _fresh(page) -> None:
    reload(page)
    page.wait_for_load_state("networkidle")
    while tabs := page.locator(".ce-tab").count():
        page.keyboard.press("Alt+w")
        page.wait_for_function("(n) => document.querySelectorAll('.ce-tab').length < n", arg=tabs)


def _open(page, name: str) -> None:
    page.locator(f".ce-sidebar >> text='{name}'").first.click()
    page.wait_for_selector(f".ce-editor-group-active .ce-tab:has-text('{name}')")
    page.wait_for_selector(".ce-editor-group-active .CodeMirror")
    # the editor's own keys and options come right after it mounts (codeEditing.js)
    page.wait_for_function(f"!!{TEXT}.getOption('extraKeys')?.['Shift-Ctrl-L']")


def test_all_occurrences_side_by_side_are_cursors_of_their_own(page, server):
    (server.root / "dobro.txt").write_text("doisdois e dois\n", encoding="utf-8")
    _fresh(page)
    _open(page, "dobro.txt")
    page.evaluate(f"{TEXT}.setSelection({{line: 0, ch: 0}}, {{line: 0, ch: 4}})")
    page.evaluate(f"{TEXT}.focus()")
    page.keyboard.press("Control+Shift+L")
    assert page.evaluate(f"{TEXT}.listSelections().length") == 3
    page.keyboard.type("X")
    assert page.evaluate(f"{TEXT}.getValue()") == "XX e X\n"


def test_esc_leaves_the_full_screen(page, server):
    (server.root / "cheia.txt").write_text("a\n", encoding="utf-8")
    _fresh(page)
    _open(page, "cheia.txt")
    page.click(".ce-editor-group-active button[title='Tela cheia']")
    page.wait_for_function(f"{TEXT}.getOption('fullScreen') === true")
    page.evaluate(f"{TEXT}.focus()")
    page.keyboard.press("Escape")
    page.wait_for_function(f"{TEXT}.getOption('fullScreen') === false")
    # and without the full screen, Esc still turns several cursors into one
    page.evaluate(f"{TEXT}.setSelections([{{anchor: {{line: 0, ch: 0}}}}, {{anchor: {{line: 0, ch: 1}}}}])")
    page.keyboard.press("Escape")
    assert page.evaluate(f"{TEXT}.listSelections().length") == 1


def test_the_codes_colours_follow_the_theme_only_when_asked(page, server):
    (server.root / "cores.py").write_text("x = 1\n", encoding="utf-8")
    dark = ".ce-editor-group-active .CodeMirror.cm-s-material-darker"
    try:
        api(page, "put", "/api/config", data={"theme": "light"})
        _fresh(page)
        _open(page, "cores.py")
        page.wait_for_selector(dark)  # as always: dark, with the light theme too
        api(page, "put", "/api/config", data={"editorCodeTheme": "auto"})
        reload(page)
        page.wait_for_selector(".ce-editor-group-active .CodeMirror.cm-s-default")
        api(page, "put", "/api/config", data={"theme": "dark"})
        reload(page)
        page.wait_for_selector(dark)
    finally:
        api(page, "put", "/api/config", data={"theme": "system", "editorCodeTheme": "dark"})


def test_rulers_keep_only_the_columns(page, server):
    try:
        reload(page)
        page.keyboard.press("Control+,")
        page.wait_for_selector(".ce-settings")
        page.click('.ce-settings-nav button:has-text("Editor")')
        field = page.get_by_label("Réguas (colunas)")
        field.fill("abc, 5, 90")
        field.press("Enter")
        wait_for(lambda: api(page, "get", "/api/config")["editorRulers"] == "5, 90")
        page.wait_for_function("(el) => el.value === '5, 90'", arg=field.element_handle())  # and the field shows it
        field.fill("80;x;0 120 80")
        field.press("Enter")
        wait_for(lambda: api(page, "get", "/api/config")["editorRulers"] == "80, 120")
    finally:
        api(page, "put", "/api/config", data={"editorRulers": ""})
