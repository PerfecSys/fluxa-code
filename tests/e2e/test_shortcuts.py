"""Settings → Shortcuts: a key changed there works at once, and the palette shows it."""

from conftest import reload


def test_a_changed_shortcut_runs_the_command(page, server):
    (server.root / "nota.txt").write_text("a\n", encoding="utf-8")
    reload(page)
    page.click("text=nota.txt")
    page.wait_for_selector(".CodeMirror")
    page.keyboard.press("Control+,")
    page.wait_for_selector(".ce-settings")
    page.click('.ce-settings-nav button:has-text("Atalhos")')
    row = page.locator(".ce-shortcut", has_text="Salvar arquivo")
    assert row.locator(".ce-shortcut-key").inner_text() == "Ctrl+S"
    row.locator(".ce-shortcut-key").click()
    page.wait_for_selector(".ce-shortcut-record")
    page.keyboard.press("Control+Alt+k")
    page.wait_for_function("document.querySelector('.ce-shortcut-record') === null")
    row.locator('.ce-shortcut-key:has-text("Ctrl+Alt+K")').wait_for()  # once the config is saved
    assert row.locator(".ce-shortcut-key").inner_text() == "Ctrl+Alt+K"
    assert row.locator('button:has-text("Padrão")').is_visible()
    page.keyboard.press("Escape")
    page.wait_for_selector(".ce-settings", state="detached")
    # the editor: Ctrl+S no longer saves, Ctrl+Alt+K does
    page.evaluate("document.querySelector('.CodeMirror').CodeMirror.setValue('b\\n')")
    page.wait_for_selector(".ce-tab-dirty")
    page.keyboard.press("Control+s")
    page.wait_for_timeout(500)
    assert (server.root / "nota.txt").read_text(encoding="utf-8") == "a\n"
    page.keyboard.press("Control+Alt+k")
    page.wait_for_function("!document.querySelector('.ce-tab-dirty')")
    assert (server.root / "nota.txt").read_text(encoding="utf-8") == "b\n"
    # the palette shows the new key, and the config keeps only the change
    page.keyboard.press("Control+Shift+p")
    page.wait_for_selector("input[placeholder='Digite um comando…']")
    page.keyboard.type("salvar arquivo")
    page.wait_for_selector("text=Ctrl+Alt+K")
    assert page.request.get("/api/config").json()["keybindings"] == {"save": "Ctrl+Alt+K"}


def test_the_assistants_column_has_a_key_a_command_and_a_menu_item(page, server):
    """Only the top bar's button opened and closed it."""
    (server.root / "nota.txt").write_text("a\n", encoding="utf-8")
    reload(page)
    page.click("text=nota.txt")
    page.wait_for_selector(".CodeMirror")
    panel = page.locator("#ce-assistant-panel")
    assert panel.is_hidden()
    page.locator(".CodeMirror").click()  # the key works from inside the code too
    page.keyboard.press("Control+Alt+b")
    panel.wait_for(state="visible")
    page.keyboard.press("Control+Shift+p")
    page.wait_for_selector("input[placeholder='Digite um comando…']")
    page.keyboard.type("painel do assistente")
    page.wait_for_selector("text=Ctrl+Alt+B")
    page.keyboard.press("Enter")
    panel.wait_for(state="hidden")
    page.click('.ce-menubar-btn:has-text("Ver")')
    page.click("text=Alternar painel do assistente")
    panel.wait_for(state="visible")
