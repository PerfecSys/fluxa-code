"""The project's own files, served as they are (GET /api/fs/raw): an image shows in the editor, and a
page of the project opened in the window is only looked at — no script of it runs (backend/guard.py)."""

import base64

from conftest import reload

SCRIPT = """fetch("/api/fs/create", {method: "POST", headers: {"Content-Type": "application/json"},
  body: JSON.stringify({path: "made.txt", isDir: false})});"""
PAGE = f"<p id=shown>hi</p><script>document.title = 'ran'; {SCRIPT}</script>"
DRAWING = f"""<svg xmlns="http://www.w3.org/2000/svg" width="40" height="20"><rect width="40" height="20"/>
<script><![CDATA[document.documentElement.setAttribute("data-ran", "1"); {SCRIPT}]]></script></svg>"""

DOT = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="


def test_a_page_of_the_project_runs_nothing_in_the_editors_window(page, server):
    (server.root / "page.html").write_text(PAGE)
    (server.root / "drawing.svg").write_text(DRAWING)
    page.goto("/api/fs/raw?path=page.html")
    assert page.inner_text("#shown") == "hi"
    page.wait_for_timeout(500)
    assert page.title() != "ran"
    page.goto("/api/fs/raw?path=drawing.svg")
    page.wait_for_timeout(500)
    assert page.locator("[data-ran]").count() == 0
    assert not (server.root / "made.txt").exists()


def test_an_image_still_shows_in_the_editor(page, server):
    (server.root / "drawing.svg").write_text(DRAWING)
    (server.root / "dot.png").write_bytes(base64.b64decode(DOT))
    reload(page)
    page.click("text=dot.png")
    page.wait_for_function("[...document.images].some((i) => i.src.includes('/api/fs/raw') && i.naturalWidth === 1)", timeout=10000)
    width = page.evaluate("""async () => {
      const image = new Image();  // as a document shows its drawings
      image.src = "/api/fs/raw?path=drawing.svg";
      await image.decode();
      return image.naturalWidth;
    }""")
    assert width == 40
