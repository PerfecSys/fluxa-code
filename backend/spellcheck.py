"""Spell checking: the visual editors of the plugins and the Claude Code prompt box.

Hunspell's pt-BR dictionary (LibreOffice's VERO, frontend/assets/dictionaries) read by
spylls, a pure-Python Hunspell — nothing to install on Windows, which often has no
Portuguese dictionary of its own. Words the dictionary lacks go in a dicionario.txt,
one per line: the open folder's (a book's characters, places, invented terms — Claude
Code reads it too) or, when the folder has none, the user's own beside the config.
"""

import sys
import threading
from functools import lru_cache
from itertools import islice
from pathlib import Path

from spylls.hunspell import Dictionary

import config_store

LANGUAGES = {"pt": "pt-BR", "pt-br": "pt-BR"}  # a document's language → bundled dictionary
WORDS_FILE = "dicionario.txt"
WORDS_HEADER = ("# Palavras que o corretor do editor aceita: nomes de personagens, lugares,\n"
                "# termos inventados. Uma por linha.\n")

_lock = threading.Lock()
_dictionary: Dictionary | None = None


def _dictionary_dir() -> Path:
    # Packaged by PyInstaller the frontend unpacks at _MEIPASS; in dev it's beside backend/.
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "frontend" / "assets" / "dictionaries" / "pt-BR"


def supported(language: str) -> bool:
    return (language or "").lower() in LANGUAGES


def _load() -> Dictionary:
    """~2 s the first time, then kept for the life of the process."""
    global _dictionary
    with _lock:
        if _dictionary is None:
            _dictionary = Dictionary.from_files(str(_dictionary_dir() / "pt_BR"))
        return _dictionary


def preload() -> None:
    """Load in the background, so the first check of an open book doesn't wait."""
    if _dictionary is None:
        threading.Thread(target=_load, daemon=True).start()


@lru_cache(maxsize=200_000)
def _known(word: str) -> bool:
    return bool(_load().lookup(word))


def _words_in(path: Path) -> set[str]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return set()
    return {w.strip().lower() for w in lines if w.strip() and not w.lstrip().startswith("#")}


def user_words_path() -> Path:
    return config_store.CONFIG_PATH.parent / WORDS_FILE


def known_words(root: Path | None) -> set[str]:
    """The open folder's dicionario.txt plus the user's."""
    return _words_in(user_words_path()) | (_words_in(root / WORDS_FILE) if root else set())


def wrong(words: list[str], extra: set[str]) -> list[str]:
    """The words the dictionary (and the word lists) don't know."""
    return [w for w in dict.fromkeys(words) if w.lower() not in extra and not _known(w)]


def suggest(word: str, limit: int = 8) -> list[str]:
    return list(islice(_load().suggest(word), limit))


def add_word(root: Path | None, word: str) -> Path:
    """Into the folder's dicionario.txt if it has one, else the user's. → the file."""
    path = root / WORDS_FILE if root and (root / WORDS_FILE).is_file() else user_words_path()
    if word.lower() in _words_in(path):
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    text = path.read_text(encoding="utf-8") if path.exists() else WORDS_HEADER
    if not text.endswith("\n"):
        text += "\n"
    path.write_text(text + word + "\n", encoding="utf-8")
    return path
