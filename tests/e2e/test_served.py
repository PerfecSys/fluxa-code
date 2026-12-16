"""An editor served to browsers from a company's server (backend/access.py): a browser that
arrives signs in through the vault before anything else, finds what the machine's file closes
(the terminal, installing extensions, any other folder), and is out again when the vault no
longer takes the editor's key. At a name that isn't this machine's — editor.localhost — as a
served editor is reached; against the tests' own vault."""

import json

import pytest

from conftest import wait_for


@pytest.fixture
def served(browser, server, vault):
    """The module's server, made a served one for the test: its address, a browser at it, the
    machine's file (`machine(**more)` rewrites it)."""
    address = f"http://editor.localhost:{server.port}"
    managed = server.tmp / "managed.json"

    def machine(**more) -> None:
        managed.write_text(json.dumps({"vault": vault.url, "required": True, "workspace": str(server.root),
                                       "server": {"url": address, "owner": "ana@example.com"}, **more}))

    machine()
    vault.rules, vault.sources, vault.person = {}, ["default"], {"name": "Ana Souza", "email": "ana@example.com"}
    context = browser.new_context(viewport={"width": 1400, "height": 900}, locale="pt-BR")
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    yield type("Served", (), {"address": address, "page": page, "machine": staticmethod(machine), "vault": vault})
    context.close()
    managed.unlink(missing_ok=True)
    (server.tmp / "vault.json").unlink(missing_ok=True)  # the next test's editor: connected to nothing
    assert errors == [], f"errors in the page: {errors}"


def sign_in(served) -> None:
    page = served.page
    page.goto(served.address)
    page.wait_for_selector(".ce-access")
    page.click('.ce-access button:has-text("Entrar")')
    page.wait_for_selector(".ce-vault-code")
    served.vault.decide("approved")
    page.wait_for_selector(".ce-sidebar-tab", timeout=15000)  # in: the editor itself


def ask(page, path: str, method: str = "GET", body=None) -> dict:
    """A call of the page's own — {"status", "body"}. The browser knows editor.localhost; the
    tests' own requests (page.request) would ask the system, which may not."""
    return page.evaluate("""async ([path, method, body]) => {
        const res = await fetch(path, { method, headers: body ? { "Content-Type": "application/json" } : {},
                                        body: body ? JSON.stringify(body) : undefined });
        return { status: res.status, body: await res.json().catch(() => null) };
    }""", [path, method, body])


def open_settings(page, section: str) -> None:
    page.keyboard.press("Control+,")
    page.wait_for_selector(".ce-settings")
    page.click(f'.ce-settings-nav button:has-text("{section}")')


def test_a_browser_signs_in_through_the_vault_before_anything_else(served, server):
    page = served.page
    page.goto(served.address)
    page.wait_for_selector(".ce-access")
    shown = page.locator(".ce-access").inner_text()
    assert "Entre com a sua conta do cofre da empresa" in shown and served.vault.url in shown
    assert page.locator(".ce-access input").count() == 0  # nothing is typed here, the vault's password least of all
    assert page.locator(".ce-sidebar-tab").count() == 0
    # and nothing is answered: the page's own code is all a browser gets without a session
    assert ask(page, "/api/config")["status"] == 401 and ask(page, "/api/fs/tree")["status"] == 401

    page.click('.ce-access button:has-text("Entrar")')
    page.wait_for_selector(".ce-vault-code")
    code = page.locator(".ce-vault-code").inner_text()
    link = page.locator("a.ce-vault-url")
    assert link.get_attribute("href") == f"{served.vault.url}/?pair={code}" and link.get_attribute("target") == "_blank"
    assert "Aguardando a sua aprovação" in page.locator(".ce-vault-pairing").inner_text()
    page.reload()  # a page opened again shows the same request, not a new one
    page.wait_for_selector(".ce-vault-code")
    assert page.locator(".ce-vault-code").inner_text() == code

    served.vault.decide("approved")  # …approved at the vault, with the person's own account
    page.wait_for_selector(".ce-sidebar-tab", timeout=15000)
    assert page.locator(".ce-access").count() == 0
    assert ask(page, "/api/config")["body"]["workspaceRoot"] == str(server.root)
    cookie = next(c for c in page.context.cookies() if c["name"] == "fluxa-session")
    assert cookie["httpOnly"] is True and cookie["sameSite"] == "Lax"
    key = json.loads((server.tmp / "vault.json").read_text())["token"]
    assert key in served.vault.keys and key not in page.content()  # the editor's key: the page never has it

    # Settings → Vault: who is in, and this browser's way out — the editor stays the person's
    open_settings(page, "Cofre")
    page.wait_for_selector(".ce-vault-card")
    card = page.locator(".ce-vault").inner_text()
    assert "Ana Souza" in card and "roda no servidor da empresa" in card
    assert page.locator('.ce-vault-card button:has-text("Desconectar")').count() == 0
    page.click('.ce-vault-card button:has-text("Sair deste navegador")')
    page.wait_for_selector(".ce-access", timeout=15000)
    assert ask(page, "/api/config")["status"] == 401
    assert key in served.vault.keys


def test_another_persons_account_doesnt_get_in(served, server):
    served.vault.person = {"name": "Bruno Lima", "email": "bruno@example.com"}
    before = set(served.vault.keys)
    page = served.page
    page.goto(served.address)
    page.click('.ce-access button:has-text("Entrar")')
    page.wait_for_selector(".ce-vault-code")
    served.vault.decide("approved")
    page.wait_for_selector(".ce-access .m-alert", timeout=15000)
    assert "Este editor é de outra pessoa" in page.locator(".ce-access .m-alert").inner_text()
    assert page.locator(".ce-vault-code").count() == 0 and page.locator(".ce-sidebar-tab").count() == 0
    # the key the vault gave was signed out there, and nothing is kept here
    assert served.vault.keys == before and not (server.tmp / "vault.json").exists()


def test_what_the_machines_file_closes_isnt_offered_nor_answered(served, server):
    served.machine(terminal=False, installExtensions=False)
    sign_in(served)
    page = served.page
    # no terminal: not in the bar, the menu or the commands — and the server opens none
    assert page.locator('.ce-topbar button[aria-label*="erminal"]').count() == 0
    def menu(name: str, an_item: str) -> str:
        """Opens a menu of the bar, answers its items' text and closes it."""
        page.click(f'.ce-menubar-btn:has-text("{name}")')
        page.wait_for_selector(f'.m-menu-item:has-text("{an_item}")')
        items = " | ".join(page.locator(".m-menu-item").all_inner_texts())
        page.mouse.click(700, 500)  # anywhere else: it closes
        wait_for(lambda: page.locator(".m-menu-item").count() == 0)
        return items

    assert "terminal" not in menu("Ver", "Paleta de comandos").lower()
    assert "Abrir pasta" not in menu("Arquivo", "Novo arquivo")  # one folder alone
    refused = ask(page, "/api/exec", "POST", {"command": "echo oi"})
    assert refused["status"] == 403 and "política da empresa" in refused["body"]["detail"]
    assert ask(page, "/api/fs/browse")["status"] == 403

    # the person sees why, in Settings → Vault
    open_settings(page, "Cofre")
    page.wait_for_selector(".ce-vault-rules li")
    rules = page.locator(".ce-vault-policy").inner_text()
    assert "O terminal e a execução de comandos estão desligados" in rules
    assert "Você não instala extensões" in rules and f"abre só a pasta {server.root}" in rules

    # and Extensions lists what is installed, with nothing to install with
    page.click('.ce-settings-nav button:has-text("Extensões")')
    page.wait_for_selector(".ce-ext-closed")
    shown = page.locator(".ce-ext-closed").inner_text()
    assert "não deixa instalar extensões" in shown
    assert "Instalar de um .zip" not in shown and "Disponíveis" not in shown


def test_the_editors_key_ended_at_the_vault_puts_the_browser_out(served):
    sign_in(served)
    page = served.page
    served.vault.keys.clear()  # the vault's administrator disconnected this editor
    open_settings(page, "Cofre")  # the editor asks the vault whether its key stands: it doesn't
    page.wait_for_selector(".ce-access", timeout=20000)  # …and the page, answered "sign in", goes back to it
    wait_for(lambda: page.locator(".ce-sidebar-tab").count() == 0)
    assert ask(page, "/api/config")["status"] == 401


def test_with_no_vault_the_person_signs_in_with_the_machines_password(served, server):
    import access
    (server.tmp / "managed.json").write_text(json.dumps({
        "workspace": str(server.root), "policy": {"prompt_detectors": ["cpf"], "prompt_terms": ["Projeto Atlas"]},
        "server": {"url": served.address, "owner": "ana", "password": access.hash_password("senha-da-ana", iterations=1000)}}))
    page = served.page
    page.goto(served.address)
    page.wait_for_selector(".ce-access")
    assert "Entre no Fluxa Code" in page.locator(".ce-access").inner_text()
    assert ask(page, "/api/config")["status"] == 401
    page.fill('.ce-access input[autocomplete="username"]', "ana")
    page.fill('.ce-access input[type="password"]', "senha-errada")
    page.click('.ce-access button:has-text("Entrar")')
    page.wait_for_selector('.ce-access >> text="Usuário ou senha errados."')
    assert page.locator(".ce-sidebar-tab").count() == 0
    page.fill('.ce-access input[type="password"]', "senha-da-ana")
    page.keyboard.press("Enter")
    page.wait_for_selector(".ce-sidebar-tab", timeout=15000)  # in: the editor itself
    rules = ask(page, "/api/vault")["body"]["policy"]
    assert rules["prompt_detectors"] == ["cpf"] and rules["prompt_terms"] == ["Projeto Atlas"]
    assert rules["sources"] == ["machine"] and rules["terminal_blocked"] is False
