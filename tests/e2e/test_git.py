"""The Git panel and the editor's conflict tools: a merge that conflicts, resolved with the
buttons, marked resolved and finished; the blame column; cloning; what git does outside the editor."""

import json

from conftest import api, reload, wait_for


def diverged_repo(server):
    server.git("init", "-q", "-b", "main")
    server.git("config", "user.email", "t@example.com")
    server.git("config", "user.name", "Teste")
    (server.root / "a.txt").write_text("linha 1\nlinha 2\nlinha 3\n", encoding="utf-8")
    server.git("add", ".")
    server.git("commit", "-qm", "primeiro")
    server.git("checkout", "-qb", "outro")
    (server.root / "a.txt").write_text("linha 1\ndo outro\nlinha 3\n", encoding="utf-8")
    server.git("commit", "-qam", "no outro")
    server.git("checkout", "-q", "main")
    (server.root / "a.txt").write_text("linha 1\ndo main\nlinha 3\n", encoding="utf-8")
    server.git("commit", "-qam", "no main")


def test_a_merge_with_conflicts_is_resolved_in_the_editor(page, server):
    diverged_repo(server)
    page.keyboard.press("Control+Shift+g")
    page.wait_for_selector(".ce-git-branch")
    page.click('.ce-git-tools button[aria-label="Mais ações"]')
    page.click(".ce-fit-menu >> text=Mesclar branch no atual…")
    page.click(".ce-fit-menu >> text=outro")
    page.click('.m-dialog .ce-dialog-actions button:has-text("Confirmar")')
    # the conflicted file opens with the bar and the block's buttons
    page.wait_for_selector(".ce-conflict-bar")
    page.wait_for_selector(".ce-conflict-actions")
    assert "1 conflito" in page.inner_text(".ce-conflict-bar")
    assert "Merge de outro" in page.inner_text(".ce-git-operation")
    page.click(".ce-conflict-actions .ce-conflict-btn-theirs")
    page.wait_for_selector(".ce-conflict-bar.is-resolved")
    assert page.evaluate("document.querySelector('.CodeMirror').CodeMirror.getValue()") == "linha 1\ndo outro\nlinha 3\n"
    page.click('.ce-conflict-bar button:has-text("Marcar resolvido")')
    page.wait_for_function("!document.querySelector('.ce-git-operation.has-conflicts')")
    page.click('.ce-git-operation button:has-text("Concluir")')
    page.wait_for_function("!document.querySelector('.ce-git-operation')")
    assert api(page, "get", "/api/git/log")["commits"][0]["subject"] == "Merge branch 'outro'"
    assert (server.root / "a.txt").read_text(encoding="utf-8") == "linha 1\ndo outro\nlinha 3\n"


def test_mark_resolved_stops_when_the_file_was_not_saved(page, server):
    """What goes to the index is what is on disk: with the save refused, the conflict markers."""
    if not (server.root / ".git").exists():  # run alone
        diverged_repo(server)
    server.git("checkout", "-qb", "quarto")
    (server.root / "a.txt").write_text("linha 1\ndo quarto\nlinha 3\n", encoding="utf-8")
    server.git("commit", "-qam", "no quarto")
    server.git("checkout", "-q", "main")
    (server.root / "a.txt").write_text("linha 1\nde novo no main\nlinha 3\n", encoding="utf-8")
    server.git("commit", "-qam", "de novo no main")
    reload(page)
    page.keyboard.press("Control+Shift+g")
    page.wait_for_selector(".ce-git-branch")
    page.click('.ce-git-tools button[aria-label="Mais ações"]')
    page.click(".ce-fit-menu >> text=Mesclar branch no atual…")
    page.click(".ce-fit-menu >> text=quarto")
    page.click('.m-dialog .ce-dialog-actions button:has-text("Confirmar")')
    page.wait_for_selector(".ce-conflict-actions")
    page.click(".ce-conflict-actions .ce-conflict-btn-theirs")
    page.wait_for_selector(".ce-conflict-bar.is-resolved")
    page.route("**/api/fs/file?path=a.txt", lambda route: route.fulfill(status=507, json={"detail": "Disco cheio"})
               if route.request.method == "PUT" else route.continue_())
    page.click('.ce-conflict-bar button:has-text("Marcar resolvido")')
    page.wait_for_selector("[class*=toast]:has-text('Disco cheio')")
    page.wait_for_timeout(800)
    assert server.git("diff", "--name-only", "--diff-filter=U").split() == ["a.txt"]  # still a conflict
    assert "<<<<<<<" in (server.root / "a.txt").read_text(encoding="utf-8")
    page.unroute("**/api/fs/file?path=a.txt")
    page.click('.ce-conflict-bar button:has-text("Marcar resolvido")')
    page.wait_for_function("!document.querySelector('.ce-git-operation.has-conflicts')")
    assert server.git("diff", "--name-only", "--diff-filter=U").split() == []
    assert server.git("show", ":a.txt") == "linha 1\ndo quarto\nlinha 3\n"
    page.click('.ce-git-operation button:has-text("Concluir")')
    page.wait_for_function("!document.querySelector('.ce-git-operation')")


def _merge_with_the_file_open(page, server, branch: str) -> None:
    """a.txt open, as it was before a merge that leaves it with a conflict."""
    if not (server.root / ".git").exists():  # run alone
        diverged_repo(server)
    server.git("checkout", "-qb", branch)
    (server.root / "a.txt").write_text(f"linha 1\ndo {branch}\nlinha 3\n", encoding="utf-8")
    server.git("commit", "-qam", f"no {branch}")
    server.git("checkout", "-q", "main")
    (server.root / "a.txt").write_text(f"linha 1\nantes do {branch}\nlinha 3\n", encoding="utf-8")
    server.git("commit", "-qam", f"antes do {branch}")
    reload(page)
    page.click("text=a.txt")
    page.wait_for_selector(".CodeMirror")
    page.keyboard.press("Control+Shift+g")
    page.wait_for_selector(".ce-git-branch")
    page.click('.ce-git-tools button[aria-label="Mais ações"]')
    page.click(".ce-fit-menu >> text=Mesclar branch no atual…")
    page.click(f".ce-fit-menu >> text={branch}")
    page.click('.m-dialog .ce-dialog-actions button:has-text("Confirmar")')


def test_mark_resolved_looks_at_the_disk_before_the_index(page, server):
    """The open file's text is still the one from before the merge: the button said there were no
    markers, and put them in the index."""
    page.route("**/api/fs/stat", lambda route: route.abort())  # the tab doesn't hear of the disk by itself
    _merge_with_the_file_open(page, server, "quinto")
    page.wait_for_selector(".ce-conflict-bar.is-resolved")
    page.click('.ce-conflict-bar button:has-text("Marcar resolvido")')
    page.wait_for_selector(".ce-conflict-actions")  # the two sides are here now
    page.wait_for_selector("[class*=toast]:has-text('mudou no disco')")
    assert server.git("diff", "--name-only", "--diff-filter=U").split() == ["a.txt"]  # still a conflict
    page.click(".ce-conflict-actions .ce-conflict-btn-ours")
    page.wait_for_selector(".ce-conflict-bar.is-resolved")
    page.click('.ce-conflict-bar button:has-text("Marcar resolvido")')
    page.wait_for_function("!document.querySelector('.ce-git-operation.has-conflicts')")
    assert server.git("show", ":a.txt") == "linha 1\nantes do quinto\nlinha 3\n"
    server.git("merge", "--abort")


def test_an_open_file_shows_the_conflict_as_soon_as_git_does(page, server):
    """Not at the next look at the disk, up to 4 s later."""
    page.add_init_script("const every = window.setInterval;"
                         "window.setInterval = (run, ms, ...rest) => (ms === 4000 ? 0 : every(run, ms, ...rest));")
    _merge_with_the_file_open(page, server, "sexto")
    page.wait_for_selector(".ce-conflict-actions", timeout=5000)
    assert "1 conflito" in page.inner_text(".ce-conflict-bar")
    server.git("merge", "--abort")


def test_the_blame_column_names_the_authors_and_opens_the_commit(page, server):
    page.click("text=a.txt")
    page.wait_for_selector(".CodeMirror")
    page.keyboard.press("Control+Shift+p")
    page.keyboard.type("blame")
    page.keyboard.press("Enter")
    page.wait_for_selector(".ce-blame-line.ce-blame-first")
    texts = page.eval_on_selector_all(".ce-blame-line.ce-blame-first", "els => els.map(e => e.textContent)")
    assert texts and all(t.startswith("Teste ·") for t in texts)
    page.click(".ce-blame-line.is-link")
    page.wait_for_selector(".ce-git-commit-row.is-open")


def test_the_panel_sees_what_git_does_outside_the_editor(page, server):
    """Nothing here touches a folder the tree looks at: a tracked file edited, staged and
    committed by another program."""
    for args in (("init", "-q", "-b", "main"), ("config", "user.email", "t@example.com"), ("config", "user.name", "Teste")):
        server.git(*args)
    (server.root / "fora.txt").write_text("um\n", encoding="utf-8")
    server.git("add", "fora.txt")
    server.git("commit", "-qm", "antes", "--", "fora.txt")
    reload(page)
    page.keyboard.press("Control+Shift+g")
    page.wait_for_selector(".ce-git-branch")
    page.wait_for_load_state("networkidle")
    statuses = []
    page.on("request", lambda r: statuses.append(r.url) if r.url.endswith("/api/git/status") else None)
    page.wait_for_timeout(5000)
    assert statuses == []  # nothing changed: the panel isn't loaded again
    (server.root / "fora.txt").write_text("dois\n", encoding="utf-8")
    page.wait_for_function("document.querySelector('.ce-git').innerText.includes('fora.txt')", timeout=8000)
    server.git("commit", "-qam", "feito no terminal")
    page.wait_for_function("document.querySelector('.ce-git').innerText.includes('feito no terminal')", timeout=8000)
    page.wait_for_timeout(300)
    assert 2 <= len(statuses) <= 3  # one for each change (the commit moves the index, then the branch)


def test_clone_makes_a_new_workspace(page, server):
    parent = server.tmp / "projetos"
    parent.mkdir()
    page.keyboard.press("Control+Shift+p")
    page.keyboard.type("clonar")
    page.keyboard.press("Enter")
    page.wait_for_selector(".ce-clone")
    page.fill(".ce-clone input >> nth=0", str(server.root))
    page.fill(".ce-clone input >> nth=1", str(parent))
    page.click('.ce-clone button:has-text("Clonar")')
    page.wait_for_selector(".ce-clone", state="detached", timeout=30000)  # closes when the clone is done
    wait_for(lambda: api(page, "get", "/api/config")["workspaceRoot"] == str(parent / "ws"))
    assert (parent / "ws" / ".git").is_dir()



def _here(page, server):
    """The test's own folder open again (cloning opens the clone) and a repository in it."""
    if api(page, "get", "/api/config")["workspaceRoot"] != str(server.root):
        api(page, "put", "/api/config", data={"workspaceRoot": str(server.root)})
    if not (server.root / ".git").exists():
        for args in (("init", "-q", "-b", "main"), ("config", "user.email", "t@example.com"), ("config", "user.name", "Teste")):
            server.git(*args)


def test_discarding_a_new_file_says_it_is_deleted(page, server):
    _here(page, server)
    (server.root / "guardado.txt").write_text("um\n", encoding="utf-8")
    server.git("add", "guardado.txt")
    server.git("commit", "-qm", "guardado", "--", "guardado.txt")
    (server.root / "guardado.txt").write_text("dois\n", encoding="utf-8")
    (server.root / "novo.txt").write_text("só aqui\n", encoding="utf-8")
    reload(page)
    page.keyboard.press("Control+Shift+g")
    page.wait_for_selector(".ce-git-file:has-text('novo.txt')")

    row = page.locator(".ce-git-row:has(.ce-git-file:has-text('novo.txt'))")
    row.hover()  # the row's buttons show on hover
    row.get_by_role("button", name="Excluir o arquivo novo").click()
    question = page.locator(".m-dialog").inner_text()
    assert "Excluir" in question and "apagado do disco" in question
    page.click('.m-dialog .ce-dialog-actions button:has-text("Cancelar")')
    assert (server.root / "novo.txt").exists()

    row = page.locator(".ce-git-row:has(.ce-git-file:has-text('guardado.txt'))")
    row.hover()
    row.get_by_role("button", name="Descartar alterações").click()
    assert "Descartar as alterações" in page.locator(".m-dialog").inner_text()
    page.click('.m-dialog .ce-dialog-actions button:has-text("Confirmar")')
    wait_for(lambda: (server.root / "guardado.txt").read_text(encoding="utf-8") == "um\n")


CONTRAST = """(sel) => {
  const rgb = (c) => { // rgb(…) in 0–255, or color(srgb …) in 0–1 (what color-mix gives)
    const m = c.replace(/^color\\(srgb/, "").match(/[\\d.]+/g).map(Number);
    const k = c.startsWith("color(") ? 255 : 1;
    return { r: m[0] * k, g: m[1] * k, b: m[2] * k, a: m[3] ?? 1 };
  };
  const behind = (el) => { // the colour behind el: its own and those under it, blended
    const layers = [];
    for (let e = el; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor); if (c.a > 0) layers.push(c); if (c.a >= 1) break; }
    let out = { r: 255, g: 255, b: 255 };
    for (const c of layers.reverse()) out = { r: c.r * c.a + out.r * (1 - c.a), g: c.g * c.a + out.g * (1 - c.a), b: c.b * c.a + out.b * (1 - c.a) };
    return out;
  };
  const lum = ({ r, g, b }) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const el = document.querySelector(sel);
  const [a, b] = [lum(rgb(getComputedStyle(el).color)), lum(behind(el))].sort((x, y) => y - x);
  return (a + 0.05) / (b + 0.05);
}"""


def test_a_changed_file_reads_in_every_design_selected_or_not(page, server):
    """A changed file's name in the tree — amber — on the selected row too, in the three designs,
    light and dark: at least as readable as the selection itself (3:1)."""
    _here(page, server)
    for name in ("cor1.txt", "cor2.txt"):
        (server.root / name).write_text("um\n", encoding="utf-8")
        server.git("add", name)
    server.git("commit", "-qm", "cores", "--", "cor1.txt", "cor2.txt")
    for name in ("cor1.txt", "cor2.txt"):
        (server.root / name).write_text("dois\n", encoding="utf-8")
    try:
        for design in ("fluxaway", "bootstrap", "metallic"):
            for theme in ("light", "dark"):
                api(page, "put", "/api/config", data={"design": design, "theme": theme})
                reload(page)
                page.locator(".ce-sidebar >> text='cor1.txt'").first.click()
                page.wait_for_selector(".m-tree-item-selected .ce-git-mark-m")
                page.wait_for_selector(".m-tree-item:not(.m-tree-item-selected) .ce-git-mark-m")
                selected = page.evaluate(CONTRAST, ".m-tree-item-selected .ce-git-mark-m")
                other = page.evaluate(CONTRAST, ".m-tree-item:not(.m-tree-item-selected) .ce-git-mark-m")
                assert selected >= 3 and other >= 3, (design, theme, round(selected, 2), round(other, 2))
    finally:
        api(page, "put", "/api/config", data={"design": "fluxaway", "theme": "system"})
