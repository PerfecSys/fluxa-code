"""What a message to an assistant may not carry (backend/prompt_guard.py): each detector finds
what it names, and lets through what only looks like it."""

import unicodedata

import pytest

from prompt_guard import DETECTORS, MARK, UNCHECKED, findings, marked, plain, rules, withhold

ALL = DETECTORS


@pytest.mark.parametrize("text, rules", [
    ("o CPF dela é 529.982.247-25", ["cpf"]),
    ("cpf 52998224725, sem pontos", ["cpf"]),
    ("a empresa: 11.222.333/0001-81", ["cnpj"]),
    ("cnpj 11222333000181", ["cnpj"]),
    ("o novo, alfanumérico: 12.ABC.345/01DE-35", ["cnpj"]),
    ("the customer's SSN is 078-05-1120", ["ssn"]),
    ("cartão 4111 1111 1111 1111 vence em 12/30", ["card"]),
    ("5500-0000-0000-0004", ["card"]),
    ("escreva para ana.souza@empresa.com.br", ["email"]),
    ("-----BEGIN RSA PRIVATE KEY-----\nMIIE...", ["secret"]),
    ("aws: AKIAIOSFODNN7EXAMPLE", ["secret"]),
    ("export GH=ghp_" + "a1" * 18, ["secret"]),
    ("ANTHROPIC_API_KEY=sk-ant-api03-" + "x" * 40, ["secret"]),
    ("postgres://app:s3nh4-forte@db.interno:5432/erp", ["secret"]),
    ("o token do cofre: sse_" + "k" * 30, ["secret"]),
    ("CPF 529.982.247-25 e cartão 4111111111111111", ["cpf", "card"]),
])
def test_each_detector_finds_what_it_names(text, rules):
    assert findings(text, ALL) == rules


@pytest.mark.parametrize("text", [
    "o pedido 52998224724 (dígito errado não é CPF)",
    "000.000.000-00 e 111.111.111-11",
    "11.222.333/0001-80",                      # a CNPJ with the wrong digit
    "ABCDEFGHIJKL12",                          # 14 letters and digits, without a CNPJ's punctuation
    "order 078051120, ticket 123456789",       # nine digits without the dashes: not how an SSN is written
    "000-05-1120, 666-05-1120 e 900-05-1120",  # areas never issued
    "078-00-1120 e 078-05-0000",               # group and serial all zeros
    "part no. 1078-05-1120 and 078-05-11205",  # more digits attached: another number
    "número de série 4111111111111112",        # fails Luhn
    "o timestamp 1733000000000",               # 13 digits no card brand starts with
    "git clone git@github.com:org/repo.git",   # a Git remote, not an e-mail
    "DATABASE_URL=postgres://app:${SENHA}@db/erp",  # the password's place, not the password
    "def main() -> int:\n    return 0\n",
    "",
])
def test_what_only_looks_like_it_goes_through(text):
    assert findings(text, ALL) == []


def test_only_the_detectors_the_policy_names_look():
    text = "CPF 529.982.247-25, e-mail ana@empresa.com.br"
    assert findings(text, ["email"]) == ["email"]
    assert findings(text, []) == []
    assert findings(text, ["rg", "cpf"]) == ["cpf"]  # a name it doesn't know looks for nothing


def test_terms_are_whole_ignoring_case_and_accents():
    terms = ["Projeto Atlas", "cliente Ômega"]
    assert findings("sobre o PROJETO  atlas", (), terms) == ["term"]
    assert findings("o Cliente Omega ligou", (), terms) == ["term"]
    assert findings("o projetoatlas e o Atlântico", (), terms) == []  # whole words only
    assert findings("nada aqui", (), ["", "  "]) == []
    # a term with what a regular expression would take as its own is just text
    assert findings("custa R$ 10.00 (bruto)", (), ["R$ 10.00 (bruto)"]) == ["term"]
    assert findings("custa R$ 10400 bruto", (), ["R$ 10.00 (bruto)"]) == []


# --- the company's own rules: a name and an expression -------------------------------------------

CUSTOMER = {"name": "ID do cliente", "pattern": r"\bCLI-\d{6}\b"}
ORDER_ID = {"name": "Pedido", "pattern": r"PED\d{4}"}


def test_a_rule_of_the_companys_holds_a_message_by_its_own_name():
    assert findings("o cliente CLI-123456 reclamou", patterns=[CUSTOMER]) == ["rule:ID do cliente"]
    assert findings("o cliente CLI-12345 reclamou", patterns=[CUSTOMER]) == []  # five digits: not one
    # the first rules keep their order, the company's come after, in the policy's
    assert findings("CPF 529.982.247-25, PED0042 do CLI-123456", ["cpf"], [], [CUSTOMER, ORDER_ID]) == [
        "cpf", "rule:ID do cliente", "rule:Pedido"]
    assert findings("nada aqui", patterns=[CUSTOMER, ORDER_ID]) == []
    assert findings("CLI-123456") == []  # no rule given, nothing held
    # a rule that matches the empty text finds only what has some size, as in what is read
    digits = {"name": "Dígitos", "pattern": r"\d*"}
    assert findings("sem número nenhum", patterns=[digits]) == []
    assert findings("pedido 42", patterns=[digits]) == ["rule:Dígitos"]


def test_rules_are_kept_as_they_can_be_run():
    kept = rules([CUSTOMER, {"name": " id do  cliente ", "pattern": "x"},  # the same name, once
                  {"name": "A, B\n", "pattern": "y"}, {"name": "", "pattern": "z"}, {"name": "sem expressão"},
                  "texto", None, {"name": "N" * 90, "pattern": "p" * 900}])
    assert [r["name"] for r in kept] == ["ID do cliente", "A B", "N" * 40]
    assert len(kept[-1]["pattern"]) == 200
    assert rules(None) == [] and rules("x") == []


def test_a_rule_that_cant_be_checked_counts_as_broken(monkeypatch):
    import prompt_guard
    monkeypatch.setattr(prompt_guard, "BUDGET", 0.2)  # seconds: the test doesn't wait the real ones
    broken = {"name": "Mal escrita", "pattern": "(abc"}
    endless = {"name": "Sem fim", "pattern": r"(a|aa)+$"}
    assert findings("qualquer coisa", patterns=[broken]) == ["rule:Mal escrita"]
    text = "a" * 60 + "b"
    assert findings(text, patterns=[endless, CUSTOMER]) == ["rule:Sem fim"]  # it gave up, and said so
    held, names = withhold(text, [endless])
    assert held == UNCHECKED.format("Sem fim") and names == ["rule:Sem fim"] and "aaa" not in held
    assert withhold("o texto todo", [broken]) == (UNCHECKED.format("Mal escrita"), ["rule:Mal escrita"])


def test_without_the_expressions_engine_every_rule_holds(monkeypatch):
    import prompt_guard
    monkeypatch.setattr(prompt_guard, "_engine", lambda: None)
    prompt_guard._compiled.cache_clear()
    try:
        assert not prompt_guard.knows_rules()
        assert findings("nada de mais", ["cpf"], [], [CUSTOMER]) == ["rule:ID do cliente"]
        assert withhold("nada de mais", [CUSTOMER])[1] == ["rule:ID do cliente"]
        assert findings("nada de mais", ["cpf"]) == []  # no rule of the company's: as ever
    finally:
        prompt_guard._compiled.cache_clear()


def test_what_an_assistant_reads_loses_only_the_piece_a_rule_finds():
    mark = MARK.format("ID do cliente")
    text = "def envia():\n    cliente = 'CLI-123456'  # e o CLI-000001\n    return cliente"
    got, names = withhold(text, [CUSTOMER, ORDER_ID])
    assert got == f"def envia():\n    cliente = '{mark}'  # e o {mark}\n    return cliente"
    assert names == ["rule:ID do cliente"]  # the rule that found something, once, named as in findings()
    assert withhold("nada aqui", [CUSTOMER]) == ("nada aqui", [])
    assert withhold("CLI-123456", []) == ("CLI-123456", []) and withhold("", [CUSTOMER]) == ("", [])


def test_a_lines_number_and_a_files_name_arent_content():
    digits = {"name": "Quatro dígitos", "pattern": r"\b\d{4}\b"}
    mark = MARK.format("Quatro dígitos")
    read = "  1234\ttotal = 5678\n  1235\tfim"
    assert withhold(read, [digits], r"\s*\d+\t") == (f"  1234\ttotal = {mark}\n  1235\tfim", ["rule:Quatro dígitos"])
    found = "loja/pedidos.py:2024:senha = 9999\nloja/2025.py:7:nada"
    assert withhold(found, [digits], r".*?:\d+:")[0] == f"loja/pedidos.py:2024:senha = {mark}\nloja/2025.py:7:nada"
    # what of the prefix is content after all (the file's name) is checked by itself: the line's number stays
    assert withhold(found, [digits], r"(?P<checked>.*?):\d+:") == (
        f"loja/pedidos.py:2024:senha = {mark}\nloja/{mark}.py:7:nada", ["rule:Quatro dígitos"])
    # with no prefix the whole line is content: a command's output
    assert withhold("saiu 1234", [digits])[0] == f"saiu {mark}"


def test_two_rules_on_the_same_piece_leave_one_mark_and_an_empty_match_none():
    wide = {"name": "Larga", "pattern": r"CLI-\d{6}-X"}
    got, names = withhold("ref CLI-123456-X fim", [CUSTOMER, wide])
    assert got == f"ref {MARK.format('ID do cliente')} fim"  # one mark, over all that either found
    assert names == ["rule:ID do cliente", "rule:Larga"]  # and both said to have found something
    assert withhold("abc", [{"name": "Vazia", "pattern": r"\d*"}]) == ("abc", [])  # it finds nothing of any size


# ── the detectors and the terms, in what an assistant reads (the policy's option) ───────────────

def test_the_detectors_and_the_terms_take_their_piece_out_of_what_is_read_when_asked():
    text = ("nome,cpf,email\n"
            "Ana,529.982.247-25,ana.souza@empresa.com.br\n"
            "Bia,111.111.111-11,sem e-mail\n"               # digits that are no CPF stay
            "nota: o Projeto  ATLÂS atrasou")
    # not asked (the option is off): what is read is what is there — and no rule of the company's is needed
    assert withhold(text, []) == (text, [])
    got, names = withhold(text, [], None, ["cpf", "email"], ["projeto atlas"])
    assert got == ("nome,cpf,email\n"
                   f"Ana,{MARK.format('CPF')},{MARK.format('e-mail address')}\n"
                   "Bia,111.111.111-11,sem e-mail\n"
                   f"nota: o {MARK.format('forbidden term')} atrasou")
    assert names == ["cpf", "email", "term"]  # as findings() names them, in its order
    assert "atlas" not in got.casefold()  # the mark says a term was there, never which
    # with a rule of the company's too: its mark has its name, and it comes last
    got, names = withhold("CLI-123456 é a Ana, 529.982.247-25", [CUSTOMER], None, ["cpf"])
    assert got == f"{MARK.format('ID do cliente')} é a Ana, {MARK.format('CPF')}"
    assert names == ["cpf", "rule:ID do cliente"]
    # and a line's number isn't a card's first digits
    assert withhold("  4111\t1111 1111 1111 é pouco", [], r"\s*\d+\t", ["card"]) == ("  4111\t1111 1111 1111 é pouco", [])


def test_a_term_is_taken_from_where_it_is_written_accents_and_all():
    mark = MARK.format("forbidden term")
    assert withhold("O Cliente Ômega e o cliente  omega.", [], None, (), ["cliente ômega"])[0] == f"O {mark} e o {mark}."
    decomposed = "cliente o\u0302mega fim"  # the accent written by itself, after its letter
    assert withhold(decomposed, [], None, (), ["Cliente Omega"])[0] == f"{mark} fim"
    assert withhold("ﬁnanças do grupo", [], None, (), ["finanças"])[0] == f"{mark} do grupo"  # one letter that is two
    assert withhold("os clientes omegas", [], None, (), ["cliente omega"]) == ("os clientes omegas", [])  # whole words
    # the longer term wins over the one it starts with
    assert withhold("projeto atlas norte", [], None, (), ["projeto", "projeto atlas"])[0] == f"{mark} norte"
    # and what a term is compared with is still the text with no accents, no case, one space between words
    for text in ("  Ação\tRÁPIDA \n ", "ﬁm", "o\u0302", "", "   "):
        bare = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
        assert plain(text) == " ".join(bare.casefold().split())


def test_an_alphanumeric_cnpj_is_found_in_either_case_where_it_is():
    assert findings("cnpj 12.abc.345/01de-35", ["cnpj"]) == ["cnpj"]
    assert withhold("ßß cnpj 12.abc.345/01de-35.", [], None, ["cnpj"])[0] == f"ßß cnpj {MARK.format('CNPJ')}."


def test_a_private_key_is_withheld_from_its_first_line_to_its_last():
    mark = MARK.format("key or token")
    pem = ("# a chave do serviço\n"
           "-----BEGIN RSA PRIVATE KEY-----\n"
           "Proc-Type: 4,ENCRYPTED\n"
           "\n"
           "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7\n"
           "  q8Zx+0aB/cD==\n"
           "-----END RSA PRIVATE KEY-----\n"
           "porta = 8443")
    got, names = withhold(pem, [], None, ["secret"])
    assert got == f"# a chave do serviço\n{mark}\n{mark}\n\n{mark}\n{mark}\n{mark}\nporta = 8443"
    assert names == ["secret"]
    # read with its lines' numbers: each number stays, each line of the key goes
    numbered = "\n".join(f"{n:>6}\t{line}" for n, line in enumerate(pem.split("\n"), 1))
    got, _ = withhold(numbered, [], r"\s*\d+\t", ["secret"])
    assert got.split("\n")[4] == f"     5\t{mark}" and got.split("\n")[7] == "     8\tporta = 8443"
    # in one line, as a JSON file keeps it: from the first dash to the last
    one = '{"private_key": "-----BEGIN PRIVATE KEY-----\\nMIIEvQ\\n-----END PRIVATE KEY-----\\n", "id": 7}'
    assert withhold(one, [], None, ["secret"])[0] == '{"private_key": "' + mark + '\\n", "id": 7}'
    # a search's matches only come one after the other: the line after a key's first isn't the key's
    found = "chaves/a.pem:1:-----BEGIN PRIVATE KEY-----\nloja/config.py:9:CHAVE = ler('chaves/a.pem')"
    assert withhold(found, [], r"(?P<checked>.*?):\d+:", ["secret"])[0] == (
        f"chaves/a.pem:1:{mark}\nloja/config.py:9:CHAVE = ler('chaves/a.pem')")
    # and without the detector, a key is a text like any other
    assert withhold(pem, [CUSTOMER]) == (pem, [])


def test_a_mark_coming_back_in_a_call_is_told():
    mark = MARK.format("ID do cliente")
    assert marked({"arquivo": "a.py", "conteudo": f"x = '{mark}'"}) and marked(["a", {"b": (mark,)}])
    assert not marked({"arquivo": "a.py", "conteudo": "x = 'CLI-123456'"}) and not marked(None) and not marked(3)
