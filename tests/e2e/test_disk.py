"""A file that changed on disk while it has changes here: a save writes nothing over it, and the
person chooses — compare, keep theirs, load the disk's, or decide later (frontend/app.js,
frontend/components/common/DiskConflict.js). Autosave waits for the answer."""

import os
from pathlib import Path

from conftest import api
from test_tabs import TEXT, _ask_the_disk, _fresh, _open

DIALOG = ".m-dialog:has-text('mudou no disco')"


def outside(file: Path, text: str | None = None, seconds: int = 5) -> None:
    """Another program writes the file (or only touches it), seconds after its last version."""
    later = file.stat().st_mtime_ns + seconds * 10**9
    if text is not None:
        file.write_text(text, encoding="utf-8")
    os.utime(file, ns=(later, later))


def _button(page, label: str) -> None:
    page.click(f".m-dialog .ce-dialog-actions button:has-text('{label}')")
    page.wait_for_selector(DIALOG, state="detached")


def _no_question(page, wait: int = 0) -> None:
    page.wait_for_timeout(wait)
    assert page.locator(DIALOG).count() == 0


def test_a_save_over_a_changed_file_writes_nothing_and_asks(page, server):
    file = server.root / "a.txt"
    file.write_text("linha 1\nv1\n", encoding="utf-8")
    _fresh(page)
    _open(page, "a.txt")
    page.evaluate(f"{TEXT}.setValue('linha 1\\nminha\\n')")
    outside(file, "linha 1\nde fora\n")
    page.keyboard.press("Control+s")
    page.wait_for_selector(DIALOG)
    assert "Nada foi gravado" in page.inner_text(".m-dialog")
    assert file.read_text(encoding="utf-8") == "linha 1\nde fora\n"

    page.click(".m-dialog button:has-text('Comparar')")
    page.wait_for_selector(".ce-disk-compare .ce-diff-del:has-text('de fora')")
    assert page.locator(".ce-disk-compare .ce-diff-add:has-text('minha')").count() == 1
    _button(page, "Ficar com a minha")
    page.wait_for_function("!document.querySelector('.ce-tab-dirty')")
    assert file.read_text(encoding="utf-8") == "linha 1\nminha\n"
    _ask_the_disk(page)
    _no_question(page)


def test_the_disks_version_comes_in_and_a_question_put_off_waits_for_the_next_save(page, server):
    file = server.root / "b.txt"
    file.write_text("v1\n", encoding="utf-8")
    _fresh(page)
    _open(page, "b.txt")
    page.evaluate(f"{TEXT}.setValue('minha\\n')")
    outside(file, "de fora 1\n")
    page.keyboard.press("Control+s")
    page.wait_for_selector(DIALOG)
    _button(page, "Carregar a do disco")
    assert page.evaluate(f"{TEXT}.getValue()") == "de fora 1\n"
    assert page.locator(".ce-tab-dirty").count() == 0
    page.click(".ce-editor-group-active .CodeMirror")
    page.keyboard.press("Control+z")  # the person's text, back
    assert page.evaluate(f"{TEXT}.getValue()") == "minha\n"
    page.wait_for_selector(".ce-tab-dirty")

    outside(file, "de fora 2\n")
    page.keyboard.press("Control+s")
    page.wait_for_selector(DIALOG)
    _button(page, "Decidir depois")
    page.wait_for_selector("[class*=toast]:has-text('ainda não foi gravado')")
    assert file.read_text(encoding="utf-8") == "de fora 2\n"
    _ask_the_disk(page)
    _no_question(page)  # the same version: not asked about again
    page.keyboard.press("Control+s")  # saving: the person decides now
    page.wait_for_selector(DIALOG)
    _button(page, "Ficar com a minha")
    page.wait_for_function("!document.querySelector('.ce-tab-dirty')")
    assert file.read_text(encoding="utf-8") == "minha\n"


def test_a_file_only_touched_on_disk_is_saved_without_a_question(page, server):
    file = server.root / "c.txt"
    file.write_text("v1\n", encoding="utf-8")
    _fresh(page)
    _open(page, "c.txt")
    page.evaluate(f"{TEXT}.setValue('minha\\n')")
    outside(file)  # the same text, a later time (a checkout back and forth, a touch)
    page.keyboard.press("Control+s")
    page.wait_for_function("!document.querySelector('.ce-tab-dirty')")
    _no_question(page)
    assert file.read_text(encoding="utf-8") == "minha\n"


def test_saving_again_while_a_save_is_on_its_way_asks_nothing(page, server):
    file = server.root / "d.txt"
    file.write_text("um\n", encoding="utf-8")
    _fresh(page)
    _open(page, "d.txt")
    held = []
    page.route("**/api/fs/file?path=d.txt", lambda route: held.append((route, route.fetch()))
               if route.request.method == "PUT" and not held else route.continue_())
    page.evaluate(f"{TEXT}.setValue('dois\\n')")
    page.keyboard.press("Control+s")
    while not held:
        page.wait_for_timeout(50)
    page.evaluate(f"{TEXT}.setValue('três\\n')")
    page.keyboard.press("Control+s")
    page.wait_for_timeout(300)
    held[0][0].fulfill(response=held[0][1])
    page.wait_for_function("!document.querySelector('.ce-tab-dirty')")
    _no_question(page, 300)
    assert file.read_text(encoding="utf-8") == "três\n"
    page.unroute("**/api/fs/file?path=d.txt")


def test_autosave_waits_for_the_persons_answer(page, server):
    api(page, "put", "/api/config", data={"autoSave": True})
    try:
        file = server.root / "e.txt"
        file.write_text("v1\n", encoding="utf-8")
        _fresh(page)
        _open(page, "e.txt")
        page.evaluate(f"{TEXT}.setValue('minha 1\\n')")
        page.wait_for_selector(".ce-tab-dirty")
        page.wait_for_function("!document.querySelector('.ce-tab-dirty')")
        assert file.read_text(encoding="utf-8") == "minha 1\n"

        # changed outside before autosave's turn: autosave asks, and writes nothing meanwhile
        page.evaluate(f"{TEXT}.setValue('minha 2\\n')")
        outside(file, "de fora 1\n")
        page.wait_for_selector(DIALOG)
        page.wait_for_timeout(2500)
        assert file.read_text(encoding="utf-8") == "de fora 1\n"
        _button(page, "Decidir depois")
        page.evaluate(f"{TEXT}.setValue('minha 2 e mais\\n')")  # typing goes on: autosave leaves the file alone
        page.wait_for_timeout(2500)
        _ask_the_disk(page)
        _no_question(page)
        assert file.read_text(encoding="utf-8") == "de fora 1\n"
        page.keyboard.press("Control+s")
        page.wait_for_selector(DIALOG)
        _button(page, "Ficar com a minha")
        page.wait_for_function("!document.querySelector('.ce-tab-dirty')")
        assert file.read_text(encoding="utf-8") == "minha 2 e mais\n"

        # the check of the disk asked first: autosave waits for that answer too
        page.evaluate(f"{TEXT}.setValue('minha 3\\n')")
        outside(file, "de fora 2\n")
        _ask_the_disk(page)
        page.wait_for_selector(DIALOG)
        page.wait_for_timeout(2500)
        assert file.read_text(encoding="utf-8") == "de fora 2\n"
        _button(page, "Ficar com a minha")
        page.wait_for_function("!document.querySelector('.ce-tab-dirty')")
        assert file.read_text(encoding="utf-8") == "minha 3\n"
    finally:
        api(page, "put", "/api/config", data={"autoSave": False})


def test_save_all_says_whether_everything_was_written(page, server):
    (server.root / "f.txt").write_text("f\n", encoding="utf-8")
    (server.root / "g.txt").write_text("g\n", encoding="utf-8")
    _fresh(page)
    _open(page, "f.txt")
    page.evaluate(f"{TEXT}.setValue('f2\\n')")
    _open(page, "g.txt")
    page.evaluate(f"{TEXT}.setValue('g2\\n')")
    save_all = "() => window.seenApp.saveAll()"
    page.evaluate("""async () => {  // what an extension sees as app
        const { contributions } = await import("/plugins.js");
        contributions.editors.push({ plugin: "teste", id: "olha", match: (file, app) => { window.seenApp = app; return 0; } });
    }""")
    _open(page, "f.txt")  # any render: the services reach the page
    page.wait_for_function("!!window.seenApp")
    page.route("**/api/fs/file?path=g.txt", lambda route: route.fulfill(status=507, json={"detail": "Disco cheio"})
               if route.request.method == "PUT" else route.continue_())
    assert page.evaluate(save_all) is False
    page.wait_for_selector("[class*=toast]:has-text('Disco cheio')")
    assert (server.root / "f.txt").read_text(encoding="utf-8") == "f2\n"
    page.unroute("**/api/fs/file?path=g.txt")
    assert page.evaluate(save_all) is True
    assert (server.root / "g.txt").read_text(encoding="utf-8") == "g2\n"


def test_the_question_shows_the_file_it_is_about(page, server):
    """A file in another tab, changed on disk: its tab comes to the front with the question, and the
    disk's text it takes can be undone there."""
    (server.root / "h.txt").write_text("h1\n", encoding="utf-8")
    (server.root / "i.txt").write_text("i1\n", encoding="utf-8")
    _fresh(page)
    _open(page, "h.txt")
    page.evaluate(f"{TEXT}.setValue('h minha\\n')")
    _open(page, "i.txt")
    outside(server.root / "h.txt", "h de fora\n")
    _ask_the_disk(page)
    page.wait_for_selector(DIALOG)
    page.wait_for_selector(".ce-editor-group-active .ce-tab-active:has-text('h.txt')")
    _button(page, "Carregar a do disco")
    assert page.evaluate(f"{TEXT}.getValue()") == "h de fora\n"
    page.click(".ce-editor-group-active .CodeMirror")
    page.keyboard.press("Control+z")
    assert page.evaluate(f"{TEXT}.getValue()") == "h minha\n"


def test_a_file_made_right_after_the_folder_opens_shows_in_the_tree(page, server):
    """Before, the first look at the disk (4 s after opening) took the tree as it was then: a
    file made in between waited for the next change to show."""
    from conftest import reload
    reload(page)
    page.wait_for_selector(".ce-filetree")
    (server.root / "logo-depois.txt").write_text("x\n", encoding="utf-8")
    os.utime(server.root, None)
    page.wait_for_selector(".ce-sidebar >> text='logo-depois.txt'", timeout=10000)
