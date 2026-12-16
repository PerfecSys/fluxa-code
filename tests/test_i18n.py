"""The backend's messages in the interface's language (backend/i18n.py): the config's
"language", or with "auto" the browser's — in async and sync endpoints alike."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import config_store
import i18n
from routers import fs


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config_store, "CONFIG_PATH", tmp_path / "config.json")
    monkeypatch.setattr(config_store, "_pinned_root", None)
    (tmp_path / "ws").mkdir()
    app = FastAPI()
    app.add_middleware(i18n.LanguageMiddleware)
    app.include_router(fs.router, prefix="/api")

    def use(language, workspace=True):
        config_store.save_config({"language": language, "workspaceRoot": str(tmp_path / "ws") if workspace else ""})
        return TestClient(app)
    return use


def detail(res):
    return res.json()["detail"]


def test_the_chosen_language_wins_over_the_browsers(client):
    pt = {"Accept-Language": "en-US,en;q=0.9"}
    assert detail(client("pt-BR").get("/api/fs/file", params={"path": "x.txt"}, headers=pt)) == "Arquivo não encontrado."
    br = {"Accept-Language": "pt-BR"}
    assert detail(client("en").get("/api/fs/file", params={"path": "x.txt"}, headers=br)) == "File not found."


def test_auto_follows_the_browser_and_english_is_the_default_for_others(client):
    http = client("auto")
    ask = lambda lang: detail(http.get("/api/fs/file", params={"path": "x.txt"}, headers={"Accept-Language": lang}))
    assert ask("pt-PT,pt;q=0.9") == "Arquivo não encontrado."
    assert ask("en-GB") == "File not found."
    assert ask("de-DE,fr;q=0.8") == "File not found."  # none of ours: English, as the interface
    assert ask("de-DE,pt-BR;q=0.5") == "Arquivo não encontrado."  # the first one we have


def test_parameters_go_into_the_message(client):
    http = client("en", workspace=False)
    assert detail(http.get("/api/fs/file", params={"path": "x.txt"})) == "No folder is open yet."
    assert detail(client("pt-BR").get("/api/fs/search", params={"q": "(", "regex": True})).startswith(
        "Expressão regular inválida: ")


def test_english_lacking_a_key_says_it_in_portuguese(monkeypatch):
    monkeypatch.setitem(i18n._messages["pt-BR"], "teste.so", "Só em português, {n}.")
    monkeypatch.setattr(i18n, "language", lambda: "en")
    assert i18n.t("teste.so", n=2) == "Só em português, 2."
    assert i18n.t("teste.nenhuma") == "teste.nenhuma"


def test_every_message_has_both_languages_and_the_same_parameters():
    import string
    for loc in i18n.LOCALES:
        assert i18n._messages[loc], loc
    names = lambda text: {f for _, f, _, _ in string.Formatter().parse(text) if f}
    for key, text in i18n._messages["pt-BR"].items():
        assert key in i18n._messages["en"], key
        assert names(text) == names(i18n._messages["en"][key]), key
