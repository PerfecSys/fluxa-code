#!/usr/bin/env python3
"""Checks the interface's translations — Python, no node.

For the editor (frontend/locales/<locale>/*.js) and the backend's messages
(backend/locales/<locale>.py — pt_BR.py is pt-BR) — or, given folders of extensions, for each
extension with a locales/ folder (<id>/locales/<locale>.js and <locale>.py) — it reports:
  - keys a locale lacks that another one has (pt-BR is the source language),
  - message keys used in the code that no catalog defines,
  - catalog keys nothing uses (a hint — dynamic keys can't be seen).

A key is "used" when its literal ("area.thing") appears in the code. Exit status 1
when a locale is missing keys or the code uses an undefined one.

    python3 scripts/check_i18n.py                       # the editor and the backend
    python3 scripts/check_i18n.py ../fluxa-code-plugins/plugins   # the extensions in a folder
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEY = re.compile(r'^\s*"([A-Za-z][\w-]*(?:\.[\w-]+)+)"\s*:', re.MULTILINE)
PY_CODE_SKIP = {"locales", "assets", "__pycache__", ".venv"}
# in Python a key is used where a message is made: t("k"), http_error(400, "k"), DocxError("k", …)
PY_LITERAL = re.compile(r'''(?:\bt\(|http_error\(\s*\d+\s*,\s*|Error\()["']([A-Za-z][\w-]*(?:\.[\w-]+)+)["']''')
LITERAL = re.compile(r'["`]([A-Za-z][\w-]*(?:\.[\w-]+)+)["`]')


def catalog(files):
    keys = set()
    for path in files:
        keys |= set(KEY.findall(path.read_text(encoding="utf-8")))
    return keys


def check(name, locales, code_files, literal=LITERAL):
    """locales: {locale: [catalog files]}"""
    ok = True
    keys = {loc: catalog(files) for loc, files in locales.items()}
    every = set().union(*keys.values()) if keys else set()
    areas = {k.split(".")[0] for k in every}
    for loc, have in keys.items():
        missing = sorted(every - have)
        if missing:
            ok = False
            print(f"[{name}] {loc} lacks {len(missing)}: {', '.join(missing)}")
    used = set()
    for path in code_files:
        for lit in literal.findall(path.read_text(encoding="utf-8")):
            if lit.split(".")[0] in areas:
                used.add(lit)
    undefined = sorted(k for k in used - every if not k.startswith("fx."))
    if undefined:
        ok = False
        print(f"[{name}] used but not defined: {', '.join(undefined)}")
    unused = sorted(every - used)
    if unused:
        print(f"[{name}] defined but not seen in the code (dynamic?): {', '.join(unused)}")
    print(f"[{name}] {len(every)} keys, {len(keys)} locales" + ("" if ok else " — PROBLEMS"))
    return ok


def check_plugins(folder: Path) -> bool:
    """Each extension in a folder: its interface's catalogs and its backend's."""
    ok = True
    for plugin in sorted(p for p in folder.iterdir() if p.is_dir()):
        locales = plugin / "locales"
        if not locales.is_dir():
            continue
        files = {p.stem: [p] for p in sorted(locales.glob("*.js"))}
        if files:
            code = [p for p in plugin.rglob("*.js") if "assets" not in p.parts and "locales" not in p.parts]
            ok &= check(plugin.name, files, code)
        files = {p.stem.replace("_", "-"): [p] for p in sorted(locales.glob("*.py"))}
        if files:
            code = [p for p in plugin.rglob("*.py") if not PY_CODE_SKIP & set(p.relative_to(plugin).parts) and not p.name.startswith("test_")]
            ok &= check(f"{plugin.name} backend", files, code, PY_LITERAL)
    return ok


def main(folders: list[str]):
    if folders:
        sys.exit(0 if all([check_plugins(Path(f)) for f in folders]) else 1)
    ok = True
    front = ROOT / "frontend"
    locales = {d.name: sorted(d.glob("*.js")) for d in sorted((front / "locales").iterdir()) if d.is_dir()}
    code = [p for p in front.rglob("*.js") if "dist" not in p.parts and "assets" not in p.parts and "locales" not in p.parts]
    ok &= check("editor", locales, code)
    # the backend's messages: Python catalogs, Python code
    back = ROOT / "backend"
    files = {p.stem.replace("_", "-"): [p] for p in sorted((back / "locales").glob("*.py")) if p.stem != "__init__"}
    code = [p for p in back.rglob("*.py") if not PY_CODE_SKIP & set(p.relative_to(back).parts)]
    ok &= check("backend", files, code, PY_LITERAL)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1:])
