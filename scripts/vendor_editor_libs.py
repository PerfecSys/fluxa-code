#!/usr/bin/env python3
"""Vendors what the editor's extra features need — no npm, no node.

  frontend/assets/codemirror/addon/…   CodeMirror 5 add-ons: code folding, active line,
                                       trailing spaces, rulers, match highlighter, matches
                                       on the scrollbar
  frontend/assets/codemirror/keymap/   the Sublime keymap
  frontend/assets/codemirror/mode/…    modes: toml, properties, powershell, php, lua, perl
  frontend/assets/prettier/            Prettier (MIT) standalone + plugins, as ES modules

The CodeMirror files come from cdnjs, which ships the same minified `.min.js`/`.min.css`
builds the rest of frontend/assets/codemirror already uses. Prettier comes from jsDelivr
as the package's own self-contained ESM files (`standalone.mjs`, `plugins/*.mjs`).

    python3 scripts/vendor_editor_libs.py
"""

import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CM_OUT = ROOT / "frontend" / "assets" / "codemirror"
PRETTIER_OUT = ROOT / "frontend" / "assets" / "prettier"
CDNJS = "https://cdnjs.cloudflare.com/ajax/libs"
JSDELIVR = "https://cdn.jsdelivr.net"

CODEMIRROR = "5.65.18"
PRETTIER = "3.9.10"

# Paths relative to the CodeMirror package root; cdnjs keeps the same layout.
CM_FILES = [
    "addon/fold/foldcode.min.js",
    "addon/fold/foldgutter.min.js",
    "addon/fold/foldgutter.min.css",
    "addon/fold/brace-fold.min.js",
    "addon/fold/indent-fold.min.js",
    "addon/fold/xml-fold.min.js",
    "addon/fold/markdown-fold.min.js",
    "addon/fold/comment-fold.min.js",
    "addon/selection/active-line.min.js",
    "addon/edit/trailingspace.min.js",
    "addon/display/rulers.min.js",
    "addon/search/match-highlighter.min.js",
    "addon/scroll/annotatescrollbar.min.js",
    "addon/search/matchesonscrollbar.min.js",
    "addon/search/matchesonscrollbar.min.css",
    "keymap/sublime.min.js",
    "mode/toml/toml.min.js",
    "mode/properties/properties.min.js",
    "mode/powershell/powershell.min.js",
    "mode/php/php.min.js",
    "mode/lua/lua.min.js",
    "mode/perl/perl.min.js",
]

PRETTIER_FILES = [
    "standalone.mjs",
    "plugins/babel.mjs",
    "plugins/estree.mjs",
    "plugins/typescript.mjs",
    "plugins/postcss.mjs",
    "plugins/html.mjs",
    "LICENSE",
]


def fetch(url: str) -> str:
    with urllib.request.urlopen(url, timeout=120) as res:
        return res.read().decode("utf-8")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"{path.relative_to(ROOT)}  {max(1, path.stat().st_size // 1024)} KB")


def check_esm_self_contained(name: str, code: str) -> None:
    """A vendored module may only import relative files, never the CDN or a bare package.

    Minified parsers carry diagnostic strings such as "import x from '{0}'", so the
    statement must start a statement and the specifier must look like a CDN path
    (`/npm/…`, `https://…`) or a bare package name to count.
    """
    found = re.findall(
        r'(?:^|[;}])\s*(?:import|export)\s*(?:[\w$*{},\s]*?\bfrom\s*)?["\']([^"\']+)["\']',
        code, re.MULTILINE)
    found += re.findall(r'(?<![\w$.\'"])import\s*\(\s*["\']([^"\']+)["\']', code)
    bare = re.compile(r"^(?:@[\w.-]+/)?[\w.-]+(?:/[\w./-]*)?$")
    bad = [s for s in found
           if s.startswith(("/", "http://", "https://"))
           or (bare.match(s) and not s.startswith("."))]
    if bad:
        raise SystemExit(f"{name} is not self-contained; it still imports {sorted(set(bad))}")


def main() -> None:
    for rel in CM_FILES:
        code = fetch(f"{CDNJS}/codemirror/{CODEMIRROR}/{rel}")
        if not code.strip():
            raise SystemExit(f"codemirror {rel} came back empty")
        write(CM_OUT / rel, code)
    write(CM_OUT / "VENDORED.txt",
          f"CodeMirror {CODEMIRROR} (MIT) — https://codemirror.net/5/\n"
          "Minified builds from cdnjs (https://cdnjs.com/libraries/codemirror), the same\n"
          "source as the core, add-ons, modes and theme already in this folder.\n"
          "\n"
          "Added by scripts/vendor_editor_libs.py:\n"
          + "".join(f"  {rel}\n" for rel in CM_FILES))

    for rel in PRETTIER_FILES:
        text = fetch(f"{JSDELIVR}/npm/prettier@{PRETTIER}/{rel}")
        if rel.endswith(".mjs"):
            check_esm_self_contained(f"prettier/{rel}", text)
        write(PRETTIER_OUT / rel, text)
    write(PRETTIER_OUT / "VERSIONS.txt",
          f"prettier {PRETTIER} (MIT) — https://github.com/prettier/prettier\n"
          f"Files: {', '.join(PRETTIER_FILES)}\n"
          f"Source: {JSDELIVR}/npm/prettier@{PRETTIER}/ (the package's own ESM files)\n"
          "Vendored by scripts/vendor_editor_libs.py.\n")


if __name__ == "__main__":
    main()
