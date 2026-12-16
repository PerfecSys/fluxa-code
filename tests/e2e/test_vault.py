"""Settings → Vault: the editor connected to the company's vault by pairing — it shows a code,
opens the vault in the system's browser and follows the person's decision there; the vault's
password is never typed in the editor. Against a vault of the tests' own (as Sear Steel
speaks it), with the system's "open this address" replaced by a script that only notes it."""

import json
import os
import tempfile
from pathlib import Path

import pytest

from conftest import wait_for

pytestmark = pytest.mark.skipif(os.name == "nt", reason="the opener these tests replace is the Linux one")

# What the editor's server calls to open an address (routers/fs.py: wslview, xdg-open or open),
# ahead of the real ones in its PATH: here they note the address, and no browser opens.
OPENER = Path(tempfile.mkdtemp(prefix="ce-e2e-opener-"))
OPENED = OPENER / "opened.txt"
for _name in ("wslview", "xdg-open", "open"):
    (OPENER / _name).write_text(f'#!/bin/sh\nprintf "%s\\n" "$1" >> "{OPENED}"\n', encoding="utf-8")
    (OPENER / _name).chmod(0o755)
SERVER_ENV = {"PATH": f"{OPENER}{os.pathsep}{os.environ.get('PATH', '')}"}


def open_vault_settings(page) -> None:
    page.keyboard.press("Control+,")
    page.wait_for_selector(".ce-settings")
    page.click('.ce-settings-nav button:has-text("Cofre")')
    page.wait_for_selector(".ce-vault")


def ask_to_connect(page, url: str) -> str:
    page.fill(".ce-vault input[type=url]", url)
    page.locator(".ce-vault button[type=submit]").click()
    page.wait_for_selector(".ce-vault-code", timeout=10000)
    return page.locator(".ce-vault-code").inner_text()


def test_connecting_shows_a_code_and_follows_the_approval_in_the_vault(page, server, vault):
    OPENED.unlink(missing_ok=True)
    open_vault_settings(page)
    assert page.locator(".ce-vault input[type=password]").count() == 0  # the vault's password is never typed here
    code = ask_to_connect(page, vault.url)
    assert code.startswith("WDJB-")
    # the vault's own page of this request went to the system's browser
    wait_for(lambda: OPENED.exists())
    assert OPENED.read_text().strip() == f"{vault.url}/?pair={code}"
    assert "Aguardando a sua aprovação" in page.locator(".ce-vault-pairing").inner_text()
    assert not (server.tmp / "vault.json").exists()  # nothing kept before the person decides

    vault.decide("approved")  # …the person approved there
    page.wait_for_selector(".ce-vault-card", timeout=10000)
    card = page.locator(".ce-vault-card").inner_text()
    assert "Ana Souza" in card and "ana@example.com" in card and vault.url in card
    assert "Fluxa Code — " in card  # this editor, as the vault's lists name it
    assert "Editor conectado ao cofre." in page.wait_for_selector(".m-toast-stack").inner_text()
    # the key is the server's, beside the config: the page never has it
    key = json.loads((server.tmp / "vault.json").read_text())["token"]
    assert key in vault.keys and key not in page.content()

    # it is still there when Settings opens again — the vault was asked whether the key stands
    page.keyboard.press("Escape")
    open_vault_settings(page)
    page.wait_for_selector(".ce-vault-card")

    page.click('.ce-vault-card button:has-text("Desconectar")')
    page.wait_for_selector(".ce-vault input[type=url]")
    assert page.input_value(".ce-vault input[type=url]") == vault.url  # the address stays, to connect again
    wait_for(lambda: vault.keys == set())  # signed out there too
    assert json.loads((server.tmp / "vault.json").read_text()) == {"url": vault.url}


def test_with_no_browser_to_call_the_address_is_a_link_to_the_vaults_page(page, vault):
    def unopened(route):  # as the server answers where it finds no way to open an address
        if route.request.method != "POST":
            return route.continue_()
        answer = route.fetch()
        return route.fulfill(response=answer, json={**answer.json(), "opened": False})

    page.route("**/api/vault/pair", unopened)
    open_vault_settings(page)
    code = ask_to_connect(page, vault.url)
    assert "Abra este endereço no navegador" in page.locator(".ce-vault-pairing").inner_text()
    link = page.locator("a.ce-vault-url")
    assert link.inner_text() == f"{vault.url}/?pair={code}"
    with page.context.expect_page() as opened:  # a new tab, the editor stays where it is
        link.click()
    assert opened.value.url == f"{vault.url}/?pair={code}"
    opened.value.close()
    assert page.locator(".ce-vault-code").inner_text() == code  # still waiting for the decision

    page.click('.ce-vault-pairing button:has-text("Cancelar")')
    page.wait_for_selector(".ce-vault input[type=url]")


def test_a_request_refused_in_the_vault_says_so(page, vault):
    open_vault_settings(page)
    ask_to_connect(page, vault.url)
    vault.decide("denied")
    page.wait_for_selector(".ce-vault .m-alert", timeout=10000)
    assert "A conexão foi recusada no cofre." in page.locator(".ce-vault .m-alert").inner_text()
    assert page.locator(".ce-vault input[type=url]").count() == 1  # back to the form


def test_giving_up_forgets_the_request(page, vault):
    open_vault_settings(page)
    ask_to_connect(page, vault.url)
    page.click('.ce-vault-pairing button:has-text("Cancelar")')
    page.wait_for_selector(".ce-vault input[type=url]")
    assert page.request.get("/api/vault").json()["pairing"] is None


def test_a_vault_out_of_reach_says_why(page):
    open_vault_settings(page)
    page.fill(".ce-vault input[type=url]", "http://127.0.0.1:9")
    page.locator(".ce-vault button[type=submit]").click()
    toast = page.wait_for_selector(".m-toast-stack", timeout=15000)
    assert "Não deu para falar com o cofre em http://127.0.0.1:9" in toast.inner_text()
    assert page.locator(".ce-vault-code").count() == 0


def connect(page, vault) -> None:
    open_vault_settings(page)
    ask_to_connect(page, vault.url)
    vault.decide("approved")
    page.wait_for_selector(".ce-vault-card", timeout=10000)


def test_the_policy_in_force_is_shown_to_the_person(page, vault):
    vault.rules, vault.sources = {}, ["default"]
    connect(page, vault)
    shown = page.locator(".ce-vault-policy").inner_text()
    assert "Nenhuma regra além das conexões" in shown and "política padrão da empresa" in shown

    vault.rules = {"blocked_extensions": ["codex"], "assistant_connections": "vault", "assistant_reads_ask": True,
                   "assistant_max_rows": 50}
    vault.sources = ["Desenvolvimento"]
    page.keyboard.press("Escape")
    open_vault_settings(page)  # opening Settings asks the vault for the rules as they are now
    page.wait_for_selector(".ce-vault-rules li")
    shown = page.locator(".ce-vault-policy").inner_text()
    assert "não liga: codex" in shown and "só alcançam as conexões do cofre" in shown
    assert "pede a sua licença" in shown and "no máximo 50 linhas" in shown
    assert "política dos seus grupos: Desenvolvimento" in shown

    page.click('.ce-vault-card button:has-text("Desconectar")')
    page.wait_for_selector(".ce-vault input[type=url]")
    assert page.locator(".ce-vault-policy").count() == 0  # no vault: no rule
    vault.rules = {}


def test_the_companys_skills_are_shown_to_the_person(page, vault):
    vault.skills = []
    connect(page, vault)
    assert page.locator(".ce-vault-skills").count() == 0  # the company wrote none for this person

    vault.skills = [{"name": "envio-de-carga", "description": "Como a empresa envia uma carga ao cliente."},
                    {"name": "fechamento", "description": "Como o mês é fechado."}]
    page.keyboard.press("Escape")
    open_vault_settings(page)  # opening Settings asks the vault for the skills as they are now
    page.wait_for_selector(".ce-vault-skill-list li")
    shown = page.locator(".ce-vault-skills").inner_text()
    assert "skills da sua empresa para os assistentes de ia" in shown.lower()  # (the title is shown in capitals)
    assert "envio-de-carga — Como a empresa envia uma carga ao cliente." in shown
    assert "fechamento — Como o mês é fechado." in shown

    page.click('.ce-vault-card button:has-text("Desconectar")')
    page.wait_for_selector(".ce-vault input[type=url]")
    assert page.locator(".ce-vault-skills").count() == 0  # no vault: no skill
    vault.skills = []


def test_a_machine_that_requires_the_vault_shows_the_connection_alone(page, server, vault):
    managed = server.tmp / "managed.json"  # what the machine's administrator writes (CE_MANAGED in these tests)
    managed.write_text(json.dumps({"vault": vault.url, "required": True}))
    try:
        page.reload()
        page.wait_for_selector(".ce-vault-gate", timeout=10000)
        gate = page.locator(".ce-vault-gate")
        assert "Entre no cofre da empresa para usar o Fluxa Code" in gate.inner_text()
        field = gate.locator("input[type=url]")
        assert field.input_value() == vault.url and field.get_attribute("readonly") is not None  # not the person's to choose
        assert page.request.get("/api/plugins").json() == {"plugins": [], "folder": str(server.tmp / "no-user-plugins")}

        gate.locator("button[type=submit]").click()
        gate.locator(".ce-vault-code").wait_for(timeout=10000)
        vault.decide("approved")  # connected: the editor opens again, without the gate
        page.wait_for_selector(".ce-vault-gate", state="detached", timeout=15000)
        page.wait_for_selector(".ce-sidebar-tab")
        assert page.request.get("/api/vault").json()["policy"]["locked"] is False

        page.request.delete("/api/vault")  # disconnected: locked again at the next opening
        page.reload()
        page.wait_for_selector(".ce-vault-gate", timeout=10000)
    finally:
        managed.unlink()
        page.request.delete("/api/vault")
    page.reload()
    page.wait_for_selector(".ce-sidebar-tab")
    assert page.locator(".ce-vault-gate").count() == 0
