"""Prompts and skills as files — what the assistants' plugins (Claude Code, Codex) share.

A prompt is Markdown with YAML front matter (description, argument-hint, lang; the labels in
each language as description-en…), used as /name; what is typed after the name takes the place
of $ARGUMENTS. A skill is a folder with its SKILL.md (name, description), and a .skill — the zip
Claude makes — carries one. Each assistant keeps them in its own folders; the plugins' (the
Bíblia's commands, the Bancos' skills) are in their `claude` folder.
"""

import io
import re
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from i18n import language

PROMPT_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")  # a new prompt's name, typed as /name

# A new prompt, to be written in the editor.
NEW_PROMPT = {
    "pt-BR": """---
description: O que este prompt faz (aparece na lista)
argument-hint: <o que você digita depois de /{name}>
---
Escreva o prompt aqui. $ARGUMENTS é o que você digita depois de /{name}.
""",
    "en": """---
description: What this prompt does (shown in the list)
argument-hint: <what you type after /{name}>
---
Write the prompt here. $ARGUMENTS is what you type after /{name}.
""",
}

# Example prompts, as files the user can change.
STARTERS = {
    "pt-BR": {
        "revisar": """---
description: Revisar as mudanças ainda não commitadas
argument-hint: [no que prestar atenção]
---
Revise as mudanças ainda não commitadas (git diff e arquivos novos). Aponte bugs, casos
que faltam e o que pode ficar mais simples, do mais grave para o menos grave. Não mude
nada: só o relatório. $ARGUMENTS
""",
        "explicar": """---
description: Explicar um arquivo ou uma pasta do projeto
argument-hint: <arquivo ou pasta>
---
Explique $ARGUMENTS para alguém que vai mexer nele pela primeira vez: o que faz, as partes
principais, de onde vem e para onde vão os dados, e os pontos delicados. Não mude nada.
""",
        "testes": """---
description: Escrever testes, no padrão que o projeto já usa
argument-hint: <o que testar>
---
Escreva testes para $ARGUMENTS no padrão dos testes que o projeto já tem (leia alguns
antes). Rode os testes e só termine quando passarem.
""",
    },
    "en": {
        "review": """---
description: Review the changes not committed yet
argument-hint: [what to look at]
---
Review the changes not committed yet (git diff and new files). Point out bugs, missing
cases and what could be simpler, from the most serious to the least. Change nothing:
only the report. $ARGUMENTS
""",
        "explain": """---
description: Explain a file or a folder of the project
argument-hint: <file or folder>
---
Explain $ARGUMENTS to someone about to work on it for the first time: what it does, its
main parts, where the data comes from and goes to, and the delicate spots. Change nothing.
""",
        "tests": """---
description: Write tests, in the style the project already uses
argument-hint: <what to test>
---
Write tests for $ARGUMENTS in the style of the tests the project already has (read a few
first). Run the tests and only finish when they pass.
""",
    },
}


def front_matter(text: str) -> tuple[dict[str, Any], str]:
    if text.startswith("---"):
        head, sep, body = text[3:].partition("\n---")
        if sep:
            try:
                meta = yaml.safe_load(head)
            except yaml.YAMLError:
                meta = None
            return (meta if isinstance(meta, dict) else {}), body.partition("\n")[2]
    return {}, text


def entry(path: Path, name: str, source: str, shown: str | None) -> dict[str, Any] | None:
    """The prompt as the interface lists it, or None: not invocable by the user, or written
    for another language (front matter `lang: en`, as a plugin's commands in two languages
    are). A prompt for both languages says its labels in each: `description` and
    `description-en`, `argument-hint` and `argument-hint-en`; the interface's win."""
    try:
        meta, body = front_matter(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return None
    if meta.get("user-invocable") is False:
        return None
    lang = str(meta.get("lang") or "")
    ui = language()
    if lang and lang.split("-")[0].lower() != ui.split("-")[0]:
        return None
    first = next((line.strip() for line in body.splitlines() if line.strip()), "")
    return {"name": str(meta.get("name") or name),
            "description": str(label(meta, "description", ui) or first)[:200],
            "hint": _written(label(meta, "argument-hint", ui)), "source": source, "path": shown, "lang": lang}


def _written(value: Any) -> str:
    """A label as it was written: YAML reads `argument-hint: [foco]` as a list."""
    if isinstance(value, list):
        return "[" + ", ".join(str(v) for v in value) + "]"
    return str(value or "")


def label(meta: dict[str, Any], key: str, ui: str) -> Any:
    """`<key>-<locale>` (description-en, argument-hint-en) for the interface's language,
    else the plain key — what a prompt written for both languages carries."""
    return meta.get(f"{key}-{ui}") or meta.get(f"{key}-{ui.split('-')[0]}") or meta.get(key)


def expand(body: str, args: str) -> str:
    """A prompt's text with what was typed after /name: in place of $ARGUMENTS, else after it."""
    args = args.strip()
    if "$ARGUMENTS" in body:
        return body.replace("$ARGUMENTS", args).strip()
    return f"{body.strip()}\n\n{args}".strip()


# --- a .skill: the zip Claude makes, a folder with its SKILL.md ---------------------------

class SkillError(ValueError):
    """What is wrong with a .skill: `code` names the message (each assistant says it its way)."""

    def __init__(self, code: str, **params: Any):
        super().__init__(code)
        self.code, self.params = code, params


SKILL_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
SKILL_LIMIT = 20 * 1024 * 1024  # unpacked: a skill is text and a few scripts


def read_skill(data: bytes) -> tuple[str, str, dict[str, bytes]]:
    """(name, description, {path inside the skill's folder: bytes}) of a .skill — its
    SKILL.md at the top or in its one folder."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise SkillError("skillNotZip")
    entries = [i for i in archive.infolist() if not i.is_dir() and not i.filename.startswith("__MACOSX/")]
    found = [i.filename for i in entries if i.filename.rsplit("/", 1)[-1] == "SKILL.md" and i.filename.count("/") <= 1]
    if len(found) != 1:
        raise SkillError("skillNoSkillMd")
    if sum(i.file_size for i in entries) > SKILL_LIMIT:
        raise SkillError("skillTooBig")
    prefix = found[0][: -len("SKILL.md")]
    files: dict[str, bytes] = {}
    for info in entries:
        if not info.filename.startswith(prefix):
            continue  # beside the skill's folder: not part of it
        rel = PurePosixPath(info.filename[len(prefix):])
        if rel.is_absolute() or ".." in rel.parts or "\\" in info.filename or ":" in info.filename:
            raise SkillError("skillBadPath", name=info.filename)
        files[rel.as_posix()] = archive.read(info)
    meta, body = front_matter(files["SKILL.md"].decode("utf-8", errors="replace"))
    name = str(meta.get("name") or prefix.strip("/"))
    if not SKILL_NAME.match(name):
        raise SkillError("skillBadName", name=repr(name))
    first = next((line.strip() for line in body.splitlines() if line.strip()), "")
    return name, str(meta.get("description") or first), files


def gist(text: str, limit: int = 240) -> str:
    """For a dialog: the first sentence, else the text cut at a word."""
    first = text.split(". ", 1)[0]
    if len(first) < len(text) and len(first) <= limit:
        return first + "."
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"
