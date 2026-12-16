"""The spell checker (routers/spell.py): pt-BR words, the folder's dicionario.txt and the
user's own word list."""

import pytest
from fastapi.testclient import TestClient

import config_store
from main import app


@pytest.fixture
def ide(tmp_path, monkeypatch):
    monkeypatch.setattr(config_store, "CONFIG_PATH", tmp_path / "config.json")
    workspace = tmp_path / "ws"
    workspace.mkdir()
    config_store.save_config({"workspaceRoot": str(workspace)})
    with TestClient(app) as client:
        yield client, workspace, tmp_path


def test_marks_unknown_words_and_suggests(ide):
    client, _, _ = ide
    words = ["farol", "excessão", "Marta", "Zyrandor", "caminhava", "MAR", "guarda-chuva"]
    first = client.post("/api/spell", json={"words": words}).json()
    assert first["supported"] is True
    assert set(first["wrong"]) == {"excessão", "Zyrandor"}
    assert "exceção" in client.get("/api/spell/suggest?word=excessão").json()["suggestions"]


def test_a_word_goes_to_the_users_list_unless_the_folder_has_its_own(ide):
    client, ws, home = ide
    assert client.post("/api/spell/dictionary", json={"word": "Zyrandor"}).json() == {"ok": True}
    assert client.post("/api/spell/dictionary", json={"word": "Zyrandor"}).json() == {"ok": True}  # once
    user_words = (home / "dicionario.txt").read_text(encoding="utf-8")
    assert user_words.startswith("#") and user_words.count("Zyrandor") == 1
    assert not (ws / "dicionario.txt").exists()

    (ws / "dicionario.txt").write_text("# do livro\nMarvin\n", encoding="utf-8")
    client.post("/api/spell/dictionary", json={"word": "Quorlak"})
    assert "Quorlak" in (ws / "dicionario.txt").read_text(encoding="utf-8")

    again = client.post("/api/spell", json={"words": ["ZYRANDOR", "zyrandor", "Quorlak", "excessão"]}).json()
    assert again["wrong"] == ["excessão"]
    assert client.post("/api/spell/dictionary", json={"word": "duas palavras"}).status_code == 400


def test_a_language_without_a_dictionary_is_not_checked(ide):
    client, _, _ = ide
    assert client.post("/api/spell", json={"words": ["excessão"], "lang": "en-US"}).json() == {
        "supported": False, "wrong": []}
