"""The first folder and the optional extension catalog."""

from urllib.parse import urlencode

from conftest import api, reload

SERVER_CONFIG = {"workspaceRoot": ""}


def test_the_first_start_opens_the_folder_then_offers_extensions(page, server):
    picker = page.locator(".ce-picker")
    picker.wait_for()
    assert page.locator("[role=dialog]:visible").count() == 1
    assert not page.locator(".ce-settings").count()
    folder = server.root.as_posix() + "/"
    browse = urlencode({"path": folder})
    with page.expect_response(lambda res: res.url.endswith(f"/api/fs/browse?{browse}")):
        picker.locator("input").fill(folder)
    with page.expect_response(lambda res: res.url.endswith("/api/config") and res.request.method == "PUT"):
        picker.get_by_role("button", name="Abrir esta pasta").click()
    page.wait_for_function("(root) => document.querySelector('.ce-topbar-workspace').innerText === root", arg=str(server.root))
    page.locator(".ce-editor-empty").get_by_role("button", name="Extensões").click()
    page.wait_for_selector(".ce-ext-signin", timeout=10000)
    assert page.locator(".m-tab-active").inner_text() == "Disponíveis"
    assert "O editor vem sem extensões" in page.locator(".ce-ext-empty").inner_text()
    assert page.locator(".ce-ext-signin input[type=url]").count() == 1
    assert page.locator(".ce-ext-signin input[type=password]").count() == 1

    page.locator(".m-tab", has_text="Instaladas").click()
    assert page.locator(".ce-ext-empty").inner_text() == "Nenhuma extensão instalada."

    page.reload()
    page.wait_for_selector(".ce-sidebar-tab")
    page.locator(".ce-editor-empty").get_by_role("button", name="Extensões").wait_for()
    assert page.locator(".ce-ext-signin").count() == 0


def test_a_source_out_of_reach_says_why(page, server):
    api(page, "put", "/api/config", data={"workspaceRoot": str(server.root)})
    reload(page)
    page.keyboard.press("Control+,")
    page.wait_for_selector(".ce-settings")
    page.click('.ce-settings-nav button:has-text("Extensões")')
    page.click('.m-tab:has-text("Disponíveis")')
    page.wait_for_selector(".ce-ext-signin")
    page.fill(".ce-ext-signin input[type=url]", "http://127.0.0.1:9/api/extensoes")
    inputs = page.locator(".ce-ext-signin input")
    inputs.nth(1).fill("ana")
    inputs.nth(2).fill("senha")
    page.locator(".ce-ext-signin button[type=submit]").click()
    toast = page.wait_for_selector(".m-toast-stack", timeout=10000)
    assert "Não deu para falar com http://127.0.0.1:9/api/extensoes" in toast.inner_text()
