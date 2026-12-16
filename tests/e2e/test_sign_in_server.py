"""A person's own editor whose assistants run on the company's server (backend/remote.py): what
its window shows when that server doesn't answer, and once it does. Against a server of the
test's own, which comes up and goes down."""

import json
import threading
import time

import pytest
import uvicorn
from fastapi import FastAPI, HTTPException

from conftest import free_port


class Company:
    """The assistants' server: only how one signs in to it."""

    def __init__(self):
        self.port, self.method, self.asked = free_port(), "vault", 0
        self.slow = 0.0  # seconds it takes to answer
        self.url, self.vault = f"http://127.0.0.1:{self.port}", "https://cofre.empresa.test"
        self.server = self.thread = None
        self.app = app = FastAPI()

        @app.get("/api/access")
        def state():
            self.asked += 1
            time.sleep(self.slow)
            return {"served": True, "signedIn": False, "method": self.method, "user": None, "pending": None,
                    "vault": self.vault if self.method == "vault" else ""}

        @app.post("/api/access/login")
        def login():
            if self.method == "vault":
                raise HTTPException(404, "not this way")
            return {"status": "refused"}

        @app.post("/api/access/start")
        def start():
            return {"userCode": "BCDF-GHJL", "verificationUrl": f"{self.vault}/?pair=BCDF-GHJL", "interval": 3}

    def up(self) -> None:
        self.server = uvicorn.Server(uvicorn.Config(self.app, host="127.0.0.1", port=self.port, log_level="warning"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        deadline = time.time() + 10
        while not self.server.started and time.time() < deadline:
            time.sleep(0.05)

    def down(self) -> None:
        if self.server is not None:
            self.server.should_exit = True
            self.thread.join(timeout=5)
            self.server = None


@pytest.fixture
def window(browser, server):
    """The editor's window, on a machine whose file names the assistants' server — down, for now."""
    company = Company()
    managed = server.tmp / "managed.json"
    managed.write_text(json.dumps({"assistants": company.url}), encoding="utf-8")
    context = browser.new_context(viewport={"width": 1400, "height": 900}, locale="pt-BR", base_url=server.url)
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    yield page, company, f"{server.url}/?token={server.token}"
    context.close()
    company.down()
    managed.unlink(missing_ok=True)
    assert errors == [], f"errors in the page: {errors}"


def test_a_server_that_doesnt_answer_is_said_so_and_asked_again(window):
    page, company, address = window
    page.goto(address)
    page.wait_for_selector(".ce-access")
    shown = page.locator(".ce-access").inner_text()
    assert "não respondeu" in shown and company.url in shown
    assert page.locator(".ce-access input").count() == 0  # no password asked for: it isn't known that there is one
    page.click('.ce-access button:has-text("Tentar de novo")')  # still down: the same screen, ready to try again
    page.wait_for_selector('.ce-access button:has-text("Tentar de novo"):not([disabled])')

    company.up()
    page.click('.ce-access button:has-text("Tentar de novo")')
    page.wait_for_selector('.ce-access button:has-text("Entrar")', timeout=3000)
    shown = page.locator(".ce-access").inner_text()
    assert "Entre com a sua conta do cofre da empresa" in shown and company.vault in shown
    page.click('.ce-access button:has-text("Entrar")')
    page.wait_for_selector(".ce-vault-code")
    assert page.locator(".ce-vault-code").inner_text() == "BCDF-GHJL"


def test_the_screen_follows_by_itself_when_the_server_comes_back(window):
    page, company, address = window
    page.goto(address)
    page.wait_for_selector('.ce-access button:has-text("Tentar de novo")')
    company.up()
    page.wait_for_selector('.ce-access button:has-text("Entrar")', timeout=15000)  # nobody clicked
    asked = company.asked
    page.wait_for_timeout(6000)
    assert company.asked == asked  # known now: it isn't asked any more


def test_a_server_that_changed_how_one_signs_in_isnt_a_wrong_password(window):
    page, company, address = window
    company.method = "password"
    company.up()
    page.goto(address)
    page.fill('.ce-access input[autocomplete="username"]', "ana")
    page.fill('.ce-access input[type="password"]', "certa")
    company.method = "vault"
    page.click('.ce-access button:has-text("Entrar")')
    page.wait_for_selector(".ce-access .m-alert")
    shown = page.locator(".ce-access").inner_text()
    assert "Usuário ou senha errados" not in shown and "mudou a forma de entrar" in shown
    assert "Entre com a sua conta do cofre da empresa" in shown and page.locator(".ce-access input").count() == 0


def test_a_slow_server_leaves_the_wait_on_screen_not_a_blank_window(window):
    """The window asks the assistants' server how one signs in before it shows anything: while
    that server is slow to answer (or down behind a network that drops it: up to 10 s), the
    window said nothing at all."""
    page, company, address = window
    company.slow = 3
    company.up()
    page.goto(address, wait_until="commit")
    page.wait_for_selector(".ce-loading", timeout=2000)
    assert page.locator(".ce-access").count() == 0
    page.wait_for_selector('.ce-access button:has-text("Entrar")', timeout=10000)
    assert page.locator(".ce-loading").count() == 0


def room_between(page) -> list[float]:
    """The room between each thing on a sign-in screen and the next: the title, the text, the fields, the button."""
    return page.eval_on_selector(".ce-access .ce-vault-gate-box", """box => [...box.children].slice(1).map(
        (el) => el.getBoundingClientRect().top - el.previousElementSibling.getBoundingClientRect().bottom)""")


@pytest.mark.parametrize("method", ["vault", "password"])
def test_the_text_the_fields_and_the_button_dont_touch(window, method):
    page, company, address = window
    company.method = method
    company.up()
    page.goto(address)
    page.wait_for_selector('.ce-access button:has-text("Entrar")')
    assert min(room_between(page)) >= 12  # the button sat right under the text


def test_the_sign_in_is_in_the_language_chosen_in_the_editor_not_the_systems(browser, server):
    """On a Windows in English the sign-in came in English, though the editor is set to Portuguese
    (the server's config here: pt-BR)."""
    company = Company()
    company.up()
    managed = server.tmp / "managed.json"
    managed.write_text(json.dumps({"assistants": company.url}), encoding="utf-8")
    context = browser.new_context(locale="en-US", base_url=server.url)  # the system's language: English
    try:
        page = context.new_page()
        page.goto(f"{server.url}/?token={server.token}")
        page.wait_for_selector(".ce-access button")
        shown = page.locator(".ce-access").inner_text()
        assert "Entre com a sua conta do cofre da empresa" in shown and "Sign in" not in shown
        assert page.evaluate("document.documentElement.lang") == "pt-BR"
    finally:
        context.close()
        company.down()
        managed.unlink(missing_ok=True)
