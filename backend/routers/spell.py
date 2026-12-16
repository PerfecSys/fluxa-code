"""The spell checker's endpoints (see spellcheck.py) — for the plugins' editors and the
Claude Code prompt box."""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

import spellcheck
from routers.fs import _workspace_root
from i18n import http_error

router = APIRouter(prefix="/spell", tags=["spell"])


def _root():
    try:
        return _workspace_root()
    except HTTPException:  # no folder open: the user's word list alone
        return None


class SpellBody(BaseModel):
    words: list[str]
    lang: str = "pt-BR"


@router.post("")
def spell(body: SpellBody):
    """Which of these words the dictionary and the word lists don't know."""
    if not spellcheck.supported(body.lang):
        return {"supported": False, "wrong": []}
    words = [w for w in body.words[:20_000] if 1 < len(w) <= 60]
    return {"supported": True, "wrong": spellcheck.wrong(words, spellcheck.known_words(_root()))}


@router.post("/warmup")
def warmup():
    """An editor with spelling opened: load the dictionary (~2 s) in the background."""
    spellcheck.preload()
    return {"ok": True}


@router.get("/suggest")
def suggest(word: str = Query(..., max_length=60)):
    return {"suggestions": spellcheck.suggest(word)}


class WordBody(BaseModel):
    word: str


@router.post("/dictionary")
def add_to_dictionary(body: WordBody):
    """"Add to dictionary": into the folder's dicionario.txt, else the user's."""
    word = body.word.strip()
    if not word or len(word) > 60 or any(c.isspace() for c in word):
        raise http_error(400, "spell.oneWord")
    spellcheck.add_word(_root(), word)
    return {"ok": True}
