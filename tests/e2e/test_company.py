"""The editor linked to the company with one click: started as the system starts it from a
fluxa-code:// link (desktop.py, the real entry point), in the window it opens itself — here a
script that notes the address, which the test opens in its own browser. The vault is the tests'
own (conftest.py), and so is what it names."""

import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

import pytest

from conftest import ROOT, wait_for

pytestmark = pytest.mark.skipif(os.name == "nt", reason="the window these tests replace is the Linux one")

NOWHERE = "https://assistentes.empresa.test/ana"  # .test never resolves: a server out of reach
OTHER = "https://assistentes.empresa.test/ana-2"
PORTAL = "https://portal.empresa.test"


class Machine:
    """A person's computer: its config, and the editor's windows opened on it."""

    def __init__(self, tmp: Path, browser):
        self.tmp, self.browser, self.windows, self.errors = tmp, browser, [], []
        (tmp / "ws").mkdir()
        (tmp / "config.json").write_text(json.dumps(
            {"workspaceRoot": str(tmp / "ws"), "language": "pt-BR", "checkUpdates": False}), encoding="utf-8")
        for name in ("wslview", "xdg-open", "open"):  # what opens the vault's page: here, nothing does
            (tmp / name).write_text("#!/bin/sh\nexit 0\n")
            (tmp / name).chmod(0o755)

    def start(self, *args: str):
        """`FluxaCode <args>`; the page in its window."""
        n = len(self.windows)
        noted = self.tmp / f"window-{n}"
        window = self.tmp / f"browser-{n}"
        window.write_text(f'#!/bin/sh\nprintf "%s" "$1" > "{noted}.part"; mv "{noted}.part" "{noted}"\n'
                          f'while [ ! -e "{noted}.closed" ]; do sleep 0.1; done\n')
        window.chmod(0o755)
        env = {**os.environ, "CONFIG_PATH": str(self.tmp / "config.json"), "CE_MANAGED": str(self.tmp / "managed.json"),
               "CE_PLUGINS_DIR": str(self.tmp / "plugins"), "CE_BROWSER": str(window),
               "XDG_CONFIG_HOME": str(self.tmp), "APPDATA": str(self.tmp), "PYWEBVIEW_GUI": "none",
               "PATH": f"{self.tmp}{os.pathsep}{os.environ.get('PATH', '')}"}
        env.pop("CE_TOKEN", None)
        log = (self.tmp / f"window-{n}.log").open("w")
        proc = subprocess.Popen([sys.executable, str(ROOT / "desktop.py"), *args], cwd=ROOT, env=env,
                                stdout=log, stderr=subprocess.STDOUT)
        context = self.browser.new_context(viewport={"width": 1400, "height": 900}, color_scheme="dark")
        self.windows.append((proc, noted, context, log))
        wait_for(noted.exists, 30)
        page = context.new_page()
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.goto(noted.read_text().removeprefix("--app="))
        return page

    def close(self):
        for proc, noted, context, log in self.windows:
            context.close()
            Path(f"{noted}.closed").touch()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
            log.close()

    @property
    def kept(self) -> dict:
        path = self.tmp / "vault.json"
        return json.loads(path.read_text()) if path.exists() else {}


@pytest.fixture
def machine(browser, tmp_path, vault):
    vault.setup = {"portal": "", "assistants": ""}
    vault.pairings.clear()
    vault.keys.clear()
    vault.rules = {}
    here = Machine(tmp_path, browser)
    yield here
    here.close()
    assert here.errors == []


def link_to(address: str) -> str:
    return f"fluxa-code://ligar/?cofre={quote(address, safe='')}"  # as Windows hands it over


def shot(page, name: str) -> None:
    if folder := os.environ.get("CE_E2E_SHOTS"):
        page.screenshot(path=f"{folder}/{name}.png")


def connect(page, vault) -> None:
    page.click('.ce-company button:has-text("Ligar")')
    page.wait_for_selector(".ce-vault-code")
    shot(page, "code")
    vault.decide("approved")


def test_from_the_link_to_the_editor_working_without_the_server_that_is_down(machine, vault):
    vault.setup = {"portal": PORTAL, "assistants": NOWHERE}
    # what follows the link on the command line is never read: here, a quote broken out of it
    page = machine.start(link_to(vault.url), "--integrate", "")

    gate = page.wait_for_selector(".ce-company")
    assert vault.url in gate.inner_text()
    shot(page, "link")
    assert vault.pairings == {} and machine.kept == {}  # nothing was asked of that address yet
    connect(page, vault)

    # connected: what the vault names comes to be seen, and is not used before the yes
    page.wait_for_selector(f'.ce-company code:has-text("{NOWHERE}")')
    assert page.locator(f'.ce-company code:has-text("{PORTAL}")').count() == 1
    shot(page, "servers")
    assert "confirmed" not in machine.kept
    page.click('.ce-company button:has-text("Usar")')

    # that server is out of reach: it says so, and the person isn't kept out of their editor
    page.wait_for_selector(".ce-access")
    assert NOWHERE in page.locator(".ce-access").inner_text()
    assert machine.kept["confirmed"] == {"portal": PORTAL, "assistants": NOWHERE}
    shot(page, "silent")
    page.click('.ce-access button:has-text("Agora não")')
    page.wait_for_selector(".ce-sidebar-tab")
    assert page.locator(".ce-company, .ce-access").count() == 0

    # Settings → Vault says where the company's servers are
    page.keyboard.press("Control+,")
    page.click('.ce-settings-nav button:has-text("Cofre")')
    servers = page.wait_for_selector(".ce-vault-servers")
    assert PORTAL in servers.inner_text()
    shot(page, "settings")

    # Extensions → Available starts at that Portal; its password is still the person's to type
    page.click('.ce-settings-nav button:has-text("Extensões")')
    page.get_by_role("tab", name="Disponíveis").or_(page.get_by_role("button", name="Disponíveis")).first.click()
    page.wait_for_selector(".ce-ext-signin")
    assert page.input_value(".ce-ext-signin input[type=url]") == PORTAL
    assert page.input_value(".ce-ext-signin input[type=password]") == ""
    shot(page, "portal")

    # the next start has no link, and goes by what was said
    again = machine.start()
    again.wait_for_selector(".ce-access")
    assert again.locator(".ce-company").count() == 0


def test_a_no_leaves_everything_as_it_was(machine, vault):
    page = machine.start(link_to(vault.url))
    page.wait_for_selector(".ce-company")
    page.click('.ce-company button:has-text("Cancelar")')
    page.wait_for_selector(".ce-sidebar-tab")
    assert vault.pairings == {} and machine.kept == {}


def test_with_no_server_named_the_editor_opens_after_the_approval(machine, vault):
    page = machine.start(link_to(vault.url))
    page.wait_for_selector(".ce-company")
    connect(page, vault)
    page.wait_for_selector(".ce-sidebar-tab")
    assert page.locator(".ce-company, .ce-access").count() == 0


def test_a_link_to_another_vault_shows_both(machine, vault):
    (machine.tmp / "vault.json").write_text(json.dumps({"url": "https://cofre-de-agora.test", "token": "k"}))
    page = machine.start(link_to(vault.url))
    text = page.wait_for_selector(".ce-company").inner_text()
    assert "https://cofre-de-agora.test" in text and vault.url in text and "outro cofre" in text
    shot(page, "other")


@pytest.mark.parametrize(("link", "managed", "says"), [
    ("fluxa-code://ligar?cofre=file%3A%2F%2F%2Fetc%2Fpasswd", None, "não traz um endereço"),
    (link_to("https://cofre-de-outro.test"), "https://cofre-da-maquina.test", "administrador deste computador"),
])
def test_a_link_that_cant_be_followed_says_why_and_lets_the_editor_open(machine, link, managed, says):
    if managed:
        (machine.tmp / "managed.json").write_text(json.dumps({"vault": managed}))
    page = machine.start(link)
    gate = page.wait_for_selector(".ce-company")
    assert says in gate.inner_text() and (managed or "") in gate.inner_text()
    assert page.locator('.ce-company button:has-text("Ligar")').count() == 0
    shot(page, "refused-managed" if managed else "refused-bad")
    page.click('.ce-company button:has-text("Abrir o editor")')
    page.wait_for_selector(".ce-sidebar-tab")


def test_a_server_that_changed_is_asked_again_before_anything_goes_to_it(machine, vault):
    vault.keys.add("sse-de-antes")
    vault.setup = {"portal": "", "assistants": OTHER}
    (machine.tmp / "vault.json").write_text(json.dumps({
        "url": vault.url, "token": "sse-de-antes", "setup": {"portal": "", "assistants": NOWHERE},
        "confirmed": {"portal": "", "assistants": NOWHERE}}))
    page = machine.start()
    text = page.wait_for_selector(".ce-company").inner_text()
    assert NOWHERE in text and OTHER in text and "mudou" in text
    shot(page, "changed")
    page.click('.ce-company button:has-text("Usar")')
    page.wait_for_selector(".ce-access")
    assert OTHER in page.locator(".ce-access").inner_text()


def test_a_window_already_open_asks_too(machine, vault):
    """The vault names a server while the editor is open (or another window connected it): the
    first call to an assistant is held, and the question comes over the open window."""
    vault.keys.add("sse-da-janela")
    none = {"portal": "", "assistants": ""}
    file = machine.tmp / "vault.json"
    file.write_text(json.dumps({"url": vault.url, "token": "sse-da-janela", "setup": none, "confirmed": none}))
    plugin = machine.tmp / "plugins" / "claude-code"  # an assistant to hold: the least a plugin is
    plugin.mkdir(parents=True)
    (plugin / "plugin.json").write_text(json.dumps({"id": "claude-code", "name": "Claude Code", "version": "1.0.0"}))
    page = machine.start()
    page.wait_for_selector(".ce-sidebar-tab")
    assert page.locator(".ce-company").count() == 0

    vault.setup = {"portal": "", "assistants": NOWHERE}
    file.write_text(json.dumps({**machine.kept, "setup": vault.setup}))
    assert page.evaluate("async () => (await fetch('/api/plugins/claude-code/available')).status") == 401
    gate = page.wait_for_selector(".ce-company")
    assert NOWHERE in gate.inner_text()
    assert page.locator(".ce-sidebar-tab").count() > 0  # the window is still there, under the question
    shot(page, "over-the-window")
    page.click('.ce-company button:has-text("Usar")')
    page.wait_for_selector(".ce-access")
    assert machine.kept["confirmed"]["assistants"] == NOWHERE
