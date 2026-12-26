"""The editor under its pages' real rules (backend/guard.py: PAGES): what it does by itself — the code
checked and formatted, the terminal's connection, a printed page — none of it is refused, and a
script that isn't the server's is. No wait_for_function here: it evaluates a text, which they refuse."""

from conftest import reload

REAL_RULES = True


def _open(page, name: str) -> None:
    page.click(f".ce-sidebar >> text={name}")
    page.wait_for_selector(f".ce-editor-header >> text={name}")


def test_the_editor_works_under_its_own_rules(page, server):
    (server.root / "a.js").write_text("var x = {a:1,b:2}\nif (x) { y( }\n")
    (server.root / "b.js").write_text("const x = {a:1,b:2}\n")
    reload(page)
    _open(page, "a.js")
    page.wait_for_selector(".CodeMirror-lint-marker-error, .CodeMirror-lint-mark-error", timeout=10000)  # JSHint
    _open(page, "b.js")
    page.click(".CodeMirror-code")
    page.keyboard.press("Shift+Alt+F")  # Prettier
    page.wait_for_selector(".CodeMirror-line:has-text('{ a: 1, b: 2 }')", timeout=10000)
    page.keyboard.press("Control+`")
    page.wait_for_selector(".xterm-screen", timeout=10000)
    page.keyboard.type("echo do-$((40+2))\n")
    page.wait_for_selector(".xterm-rows:has-text('do-42')", timeout=10000)
    shown = page.evaluate("""async () => {
      const { printPage } = await import("/print.js");
      const printed = new Promise((done) => window.addEventListener("ce:print", (e) => {
        e.preventDefault();
        done(e.detail.frame.contentWindow.getComputedStyle(e.detail.frame.contentDocument.querySelector("p")).color);
      }, { once: true }));
      await printPage({ title: "t", body: "<p>a page</p>", css: "p { color: rgb(1, 2, 3); }" });
      return printed;
    }""")
    assert shown == "rgb(1, 2, 3)"


def test_a_script_that_is_not_the_servers_does_not_run(browser, server):
    context = browser.new_context(base_url=server.url)
    page = context.new_page()
    page.goto(f"{server.url}/?token={server.token}")
    page.wait_for_selector(".ce-sidebar-tab", timeout=15000)
    page.evaluate("""() => {
      document.body.insertAdjacentHTML("beforeend", "<img src=x onerror='document.title = 1'>");
      const script = document.createElement("script");
      script.textContent = "document.title = 2";
      document.body.append(script);
    }""")
    page.wait_for_timeout(500)
    assert page.title() == "Fluxa Code"
    context.close()
