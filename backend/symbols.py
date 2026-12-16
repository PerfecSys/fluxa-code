"""The symbols of a file — what "Go to symbol…" (Ctrl+Shift+O) lists.

Python by its syntax tree (classes, functions and methods, with their nesting); the other
languages by line patterns that catch declarations as people write them — good enough to jump
around a file, with no language server. Each symbol: {"name", "kind", "line" (1-based),
"detail" (the parent or the declaration's type, or "")}.
"""

import ast
import re

KINDS_RE: dict[str, list[tuple[str, re.Pattern]]] = {
    "javascript": [
        ("class", re.compile(r"^\s*(?:export\s+)?(?:default\s+)?class\s+([A-Za-z_$][\w$]*)")),
        ("function", re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)")),
        ("function", re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>")),
        ("function", re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s+)?function\b")),
        ("method", re.compile(r"^\s+(?:static\s+)?(?:async\s+)?(?:get\s+|set\s+)?([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*\{\s*$")),
    ],
    "markdown": [
        ("heading", re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")),
    ],
    "yaml": [
        ("key", re.compile(r"^([A-Za-z_][\w.-]*)\s*:")),
        ("key", re.compile(r"^  ([A-Za-z_][\w.-]*)\s*:")),
        ("item", re.compile(r"^\s*-\s+(?:nome|name|id|campo|rotulo|label|titulo|title)\s*:\s*[\"']?([^\"'#\n]+?)[\"']?\s*$")),
    ],
    "sql": [
        ("object", re.compile(r"^\s*CREATE\s+(?:OR\s+REPLACE\s+)?(?:EDITIONABLE\s+|NONEDITIONABLE\s+)?(?:GLOBAL\s+TEMPORARY\s+|TEMPORARY\s+|TEMP\s+|UNIQUE\s+|MATERIALIZED\s+)?"
                             r"(TABLE|VIEW|INDEX|PROCEDURE|FUNCTION|PACKAGE\s+BODY|PACKAGE|TRIGGER|SEQUENCE|TYPE\s+BODY|TYPE|SCHEMA|DATABASE)\s+(?:IF\s+NOT\s+EXISTS\s+)?([\w.\"\[\]`]+)", re.I)),
    ],
    "shell": [
        ("function", re.compile(r"^\s*(?:function\s+)?([A-Za-z_][\w-]*)\s*\(\)\s*\{?\s*$")),
        ("function", re.compile(r"^\s*function\s+([A-Za-z_][\w-]*)\s*\{?\s*$")),
    ],
    "go": [
        ("function", re.compile(r"^func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)")),
        ("type", re.compile(r"^type\s+([A-Za-z_]\w*)")),
    ],
    "rust": [
        ("function", re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?fn\s+([A-Za-z_]\w*)")),
        ("type", re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:struct|enum|trait|union|type)\s+([A-Za-z_]\w*)")),
        ("type", re.compile(r"^\s*impl(?:<[^>]*>)?\s+(?:[\w:<>]+\s+for\s+)?([A-Za-z_][\w:<>]*)")),
        ("module", re.compile(r"^\s*(?:pub\s+)?mod\s+([A-Za-z_]\w*)")),
    ],
    "php": [
        ("class", re.compile(r"^\s*(?:abstract\s+|final\s+)?(?:class|interface|trait|enum)\s+([A-Za-z_]\w*)")),
        ("function", re.compile(r"^\s*(?:(?:public|private|protected|static|abstract|final)\s+)*function\s+&?([A-Za-z_]\w*)")),
    ],
    "lua": [
        ("function", re.compile(r"^\s*(?:local\s+)?function\s+([\w.:]+)")),
        ("function", re.compile(r"^\s*(?:local\s+)?([\w.]+)\s*=\s*function\b")),
    ],
    "perl": [
        ("function", re.compile(r"^\s*sub\s+([A-Za-z_]\w*)")),
        ("module", re.compile(r"^\s*package\s+([\w:]+)")),
    ],
    "powershell": [
        ("function", re.compile(r"^\s*function\s+([\w-]+)", re.I)),
        ("class", re.compile(r"^\s*class\s+(\w+)", re.I)),
    ],
    "css": [
        ("rule", re.compile(r"^([.#@]?[A-Za-z_][\w.#:>\[\]=\"'\s,-]*?)\s*\{\s*$")),
    ],
    "clike": [
        ("class", re.compile(r"^\s*(?:(?:public|private|protected|internal|static|final|abstract|sealed|partial|open|data|export)\s+)*"
                             r"(?:class|interface|enum|struct|record|object|union)\s+([A-Za-z_]\w*)")),
        ("function", re.compile(r"^\s*(?:(?:public|private|protected|internal|static|final|abstract|override|virtual|async|open|inline|suspend|fun|unsafe|extern|constexpr|explicit|friend)\s+)*"
                                r"(?:[\w<>\[\],.?*&:]+\s+)*\*?([A-Za-z_]\w*)\s*\([^;{}]*\)\s*(?:const\s*)?(?:throws\s+[\w,\s]+)?(?::\s*[\w<>?]+\s*)?\{\s*$")),
    ],
}
# CodeMirror modes that share a pattern set
ALIASES = {
    "text/typescript": "javascript",
    "text/x-java": "clike", "text/x-kotlin": "clike", "text/x-csrc": "clike",
    "text/x-c++src": "clike", "text/x-csharp": "clike",
    "htmlmixed": None, "xml": None, "application/json": None, "text/plain": None,
}
CONTROL_WORDS = {"if", "for", "while", "switch", "else", "return", "catch", "function", "elseif", "foreach", "do", "try", "with", "using"}
MAX_SYMBOLS = 2000


def _python(code: str) -> list[dict]:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return _by_patterns(code, [
            ("class", re.compile(r"^\s*class\s+([A-Za-z_]\w*)")),
            ("function", re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)")),
        ])
    out: list[dict] = []

    def visit(nodes, parent: str) -> None:
        for node in nodes:
            if isinstance(node, ast.ClassDef):
                out.append({"name": node.name, "kind": "class", "line": node.lineno, "detail": parent})
                visit(node.body, node.name)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                kind = "method" if parent and out and any(s["name"] == parent and s["kind"] == "class" for s in out) else "function"
                out.append({"name": node.name, "kind": kind, "line": node.lineno, "detail": parent})
                visit(node.body, node.name)
            elif isinstance(node, (ast.If, ast.Try, ast.With, ast.For, ast.While)):
                visit(ast.iter_child_nodes(node), parent)

    visit(tree.body, "")
    return out[:MAX_SYMBOLS]


def _by_patterns(code: str, patterns) -> list[dict]:
    out: list[dict] = []
    for number, line in enumerate(code.split("\n"), start=1):
        for kind, pattern in patterns:
            match = pattern.match(line)
            if not match:
                continue
            groups = [g for g in match.groups() if g is not None]
            if kind == "heading":
                out.append({"name": groups[1].strip(), "kind": kind, "line": number, "detail": f"h{len(groups[0])}"})
            elif kind == "object":
                out.append({"name": groups[1].strip('"`[]'), "kind": groups[0].lower().split()[0], "line": number,
                            "detail": groups[0].upper()})
            else:
                name = groups[-1].strip()
                if name in CONTROL_WORDS or (kind == "rule" and len(name) > 60):
                    continue
                out.append({"name": name, "kind": kind, "line": number, "detail": ""})
            break
        if len(out) >= MAX_SYMBOLS:
            break
    return out


def symbols(code: str, language: str) -> list[dict]:
    if language == "python":
        return _python(code)
    key = ALIASES.get(language, language)
    patterns = KINDS_RE.get(key) if key else None
    return _by_patterns(code, patterns) if patterns else []
