"""Python lint and formatting through the ruff binary (backend/ruff_tools.py): the
diagnostics come in the editor's shape, with the severity the rule deserves, and the
formatter honours the line length and reports where the code stopped parsing."""

import pytest

import i18n
import ruff_tools
from ruff_tools import RuffError, format_code, lint

pytestmark = pytest.mark.skipif(ruff_tools.ruff_bin() is None, reason="ruff is not installed")


def test_an_unused_import_is_a_warning_with_the_rule_code():
    [diag] = lint("import os\n\nprint(1)\n")
    assert diag == {"line": 1, "col": 8, "message": "`os` imported but unused (F401)", "severity": "warning"}


def test_an_undefined_name_is_an_error():
    [diag] = lint("print(x)\n")
    assert (diag["line"], diag["col"], diag["severity"]) == (1, 7, "error")
    assert "(F821)" in diag["message"]


def test_a_syntax_error_is_an_error_at_its_position():
    diags = lint("x = 1\ndef f(:\n    pass\n")
    assert diags and all(d["severity"] == "error" for d in diags)
    assert diags[0]["line"] == 2 and diags[0]["col"] == 7
    assert "invalid-syntax" not in diags[0]["message"]


def test_clean_code_has_no_diagnostics():
    assert lint("import os\n\nprint(os.sep)\n") == []


def test_format_normalizes_spacing():
    assert format_code("x=1") == "x = 1\n"


def test_format_reports_the_line_of_a_syntax_error():
    with pytest.raises(RuffError) as err:
        format_code("x = 1\ndef f(:\n    pass\n")
    assert str(err.value).startswith("2:7: ")
    assert "Failed to parse" not in str(err.value)


def test_format_honours_the_line_length():
    call = "foo(aaaaaaaaaaaaaaaa, bbbbbbbbbbbbbbbbbbbb, cccccccccccccccccccc, ddd)\n"
    assert format_code(call) == call  # 71 chars: fits the default 88
    wrapped = format_code(call, line_length=60)
    assert wrapped.startswith("foo(\n    aaaaaaaaaaaaaaaa,\n")
    assert all(len(line) <= 60 for line in wrapped.splitlines())


@pytest.mark.parametrize("language, said", [("pt-BR", "não está disponível"), ("en", "isn't available")])
def test_without_the_binary_lint_defers_and_format_refuses(monkeypatch, language, said):
    monkeypatch.setattr(i18n, "language", lambda: language)
    monkeypatch.setattr(ruff_tools, "ruff_bin", lambda: None)
    assert lint("import os\n") is None
    with pytest.raises(RuffError, match=said):
        format_code("x=1")
