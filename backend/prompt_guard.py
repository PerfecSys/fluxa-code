"""What a message to an AI assistant may not carry: the company's rules, looked for in the text.

The vault's policy names the rules (vault.py: prompt_detectors, prompt_terms, prompt_patterns);
what each one finds is here, and findings(text, detectors, terms, patterns) says which of them a
message breaks — the names, in a fixed order, never the piece of text that broke them:

    cpf      a CPF whose check digits are right (with or without its dots and dash)
    cnpj     a CNPJ whose check digits are right — the numeric one, and the alphanumeric one
             (2026), written with its dots, slash and dash
    ssn      a US Social Security number as it is written, with its dashes (078-05-1120), each
             part in the range the Social Security Administration issues
    card     a payment card number: 13 to 19 digits, spaced or not, that pass Luhn
    email    an e-mail address
    secret   a private key, a credential in a URL, or a token of a cloud, a Git host or an AI
             provider, by the shape each one has
    term     one of the company's own words or phrases, whole, ignoring case and accents
    rule:…   one of the company's own rules — a name and a regular expression it wrote
             ({"name": "Customer id", "pattern": "CLI-\\d{6}"}): "rule:Customer id"

A company's rule also holds for what an assistant reads through the editor's tools — a file of
the person's machine, a search, a command's output, a query's rows (routers/mcp.py): withhold()
gives the text with each piece a rule finds replaced by a mark that names the rule, and
marked() tells a call that carries such a mark back, so that it never gets written to a file.
The detectors and the terms hold there too when the policy says so (prompt_rules_on_reads) —
an option, because what is read is the machine's data: every valid CPF of a file, every
address in the code. A private key is withheld from its first line to its last.

The company's expressions are run by the `regex` package, not Python's own `re`: `re` can't be
told to give up, and one expression written carelessly would hold the editor at every message.
A rule that can't be checked — its expression doesn't compile, doesn't finish in time, or
`regex` isn't there (an editor built before these rules) — counts as broken: the message is
held, the text an assistant would read is withheld whole, and both say which rule.

The checks look for what can be told apart in the text itself: a CPF with wrong digits, a
16-digit number that fails Luhn, or nine digits with no dashes, is let through, so a message
full of ids and order numbers isn't held for nothing. It is the company's rule applied to what the person writes, not a
proof against someone who spells a number out to get it past.
"""

import functools
import re
import time
import unicodedata
from collections.abc import Iterable
from typing import Any

DETECTORS = ("cpf", "cnpj", "ssn", "card", "email", "secret")
ORDER = (*DETECTORS, "term")
RULE = "rule:"  # one of the company's own rules, in what findings() gives: "rule:" and its name
NAME, PATTERN, RULES = 40, 200, 200  # a rule's name and expression, in characters; how many rules are run
BUDGET = 2.0  # seconds for all of the company's rules over one text
MARKED = "⟦withheld by the company's policy"  # how a mark starts, whatever the rule
MARK = MARKED + ": {}⟧"
UNCHECKED = MARK + " — the whole answer: this rule of the company's couldn't be checked on it"
# What a mark says was withheld, for a detector and a term (a rule of the company's says its
# name): what an assistant reads, in English as the tools' answers are — never the term itself.
LABELS = {"cpf": "CPF", "cnpj": "CNPJ", "ssn": "SSN", "card": "card number", "email": "e-mail address",
          "secret": "key or token", "term": "forbidden term"}

_CPF = re.compile(r"(?<![\w.])(\d{3})\.?(\d{3})\.?(\d{3})-?(\d{2})(?![\w])")
_CNPJ = re.compile(r"(?<![\w.])(\d{2})\.?(\d{3})\.?(\d{3})/?(\d{4})-?(\d{2})(?!\w)")
# The alphanumeric CNPJ only as written, punctuation and all: 14 letters and digits in a row
# are too often something else (a hash, a code).
# Either case: the check digits are computed on the capitals.
_CNPJ_ALNUM = re.compile(
    r"(?<![\w.])([0-9A-Za-z]{2})\.([0-9A-Za-z]{3})\.([0-9A-Za-z]{3})/([0-9A-Za-z]{4})-(\d{2})(?!\w)")
# An SSN has no check digit: only with its dashes, or any nine digits in a row would be one.
_SSN = re.compile(r"(?<![\w-])(\d{3})-(\d{2})-(\d{4})(?![\w-])")
_CARD = re.compile(r"(?<![\d-])(?:\d[ -]?){12,18}\d(?![\d-])")
# Not one followed by ":" — git@github.com:org/repo is a Git remote, not someone's address.
_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![\w:-])")
_KEY_BEGIN = r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"
_KEY_STARTS = re.compile(_KEY_BEGIN)
_KEY_ENDS = re.compile(r"-----END (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----")
# What a line of a key is, between its first and its last: the key itself (base64), the headers
# an armored or an encrypted one has, nothing. A line of anything else, and the key is over —
# lines that only come one after the other (a search's matches) aren't taken for a key's.
_KEY_LINE = re.compile(r"\s*(?:[A-Za-z0-9+/=]+|(?:Proc-Type|DEK-Info|Version|Comment|Hash|Charset): .*)?\s*")
_SECRETS = re.compile("|".join((
    _KEY_BEGIN,
    r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",                          # AWS access key id
    r"\bAIza[0-9A-Za-z_-]{35}\b",                               # Google API key
    r"\bgh[pousr]_[A-Za-z0-9]{36,}\b",                          # GitHub
    r"\bgithub_pat_[A-Za-z0-9_]{60,}\b",
    r"\bglpat-[A-Za-z0-9_-]{20,}\b",                            # GitLab
    r"\bxox[abposr]-[A-Za-z0-9-]{10,}\b",                       # Slack
    r"\bsk-ant-[A-Za-z0-9_-]{20,}",                             # Anthropic
    r"\bsk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_-]{32,}",       # OpenAI
    r"\b(?:sk|rk)_live_[A-Za-z0-9]{20,}\b",                     # Stripe
    r"\bsse_[A-Za-z0-9_-]{20,}",                                # SearSteel: an editor's key at the vault
    r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}",  # a JWT
    r"AccountKey=[A-Za-z0-9+/=]{40,}",                          # Azure storage
    # user:password@ in a URL — not ${VAR}, <senha>, {password}: a placeholder isn't one
    r"\b[a-z][a-z0-9+.-]*://[^\s:/@]+:(?![$<{%])[^\s@/]{3,}@[^\s/]+",
)))


def _cpf_ok(digits: str) -> bool:
    if len(set(digits)) == 1:  # 000.000.000-00 and the like pass the arithmetic, and are no CPF
        return False
    for size in (9, 10):
        total = sum(int(d) * w for d, w in zip(digits[:size], range(size + 1, 1, -1)))
        if (total * 10 % 11) % 10 != int(digits[size]):
            return False
    return True


def _cnpj_ok(chars: str) -> bool:
    """The check digits of a CNPJ — numeric or alphanumeric: a character counts as its code
    point minus 48 (the Receita's rule, the same as the digit itself for 0-9)."""
    if len(set(chars)) == 1:
        return False
    values = [ord(c) - 48 for c in chars]
    for size in (12, 13):
        weights = [*range(size - 7, 1, -1), *range(9, 1, -1)]
        remainder = sum(v * w for v, w in zip(values[:size], weights)) % 11
        if (0 if remainder < 2 else 11 - remainder) != values[size]:
            return False
    return True


def _luhn(digits: str) -> bool:
    total = 0
    for i, d in enumerate(reversed(digits)):
        n = int(d)
        if i % 2:
            n = n * 2 - 9 if n > 4 else n * 2
        total += n
    return total % 10 == 0


Span = tuple[int, int]


def _cpf(text: str) -> list[Span]:
    return [m.span() for m in _CPF.finditer(text) if _cpf_ok("".join(m.groups()))]


def _cnpj(text: str) -> list[Span]:
    return [m.span() for m in _CNPJ.finditer(text) if _cnpj_ok("".join(m.groups()))] + \
        [m.span() for m in _CNPJ_ALNUM.finditer(text) if _cnpj_ok("".join(m.groups()).upper())]


def _card(text: str) -> list[Span]:
    found = []
    for m in _CARD.finditer(text):
        digits = re.sub(r"\D", "", m.group())
        # 2-6: the networks' first digits (Mastercard, Visa, Amex, Elo, Hipercard, Discover…)
        if 13 <= len(digits) <= 19 and digits[0] in "23456" and len(set(digits)) > 1 and _luhn(digits):
            found.append(m.span())
    return found


def _ssn(text: str) -> list[Span]:
    """The parts in the ranges that are issued: no area 000, 666 or 9xx (those are tax ids of
    another kind), no group 00, no serial 0000."""
    return [m.span() for m in _SSN.finditer(text)
            if m[1] not in ("000", "666") and m[1][0] != "9" and m[2] != "00" and m[3] != "0000"]


def plain(text: str) -> str:
    """Text as a term is compared: no accents, no case, one space between words."""
    return _plain(text)[0]


def _plain(text: str) -> tuple[str, list[int]]:
    """plain(text), and where in `text` each of its characters came from."""
    out: list[str] = []
    where: list[int] = []
    for at, char in enumerate(text):
        for piece in unicodedata.normalize("NFKD", char):
            if unicodedata.combining(piece):
                continue
            for c in piece.casefold():
                if not c.isspace():
                    out.append(c)
                    where.append(at)
                elif out and out[-1] != " ":
                    out.append(" ")
                    where.append(at)
    if out and out[-1] == " ":
        out.pop()
        where.pop()
    return "".join(out), where


def _terms(terms: Iterable[str]) -> "re.Pattern[str] | None":
    words = [plain(term) for term in terms]
    words = sorted({w for w in words if w}, key=len, reverse=True)  # the longest first: "projeto atlas" before "projeto"
    return re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, words)) + r")(?!\w)") if words else None


def _term(text: str, pattern: "re.Pattern[str] | None") -> list[Span]:
    """Where the company's terms are in `text` itself, accents and capitals as written."""
    if pattern is None:
        return []
    bare, where = _plain(text)
    found = []
    for m in pattern.finditer(bare):
        end = where[m.end() - 1] + 1
        while end < len(text) and unicodedata.combining(text[end]):  # an accent written by itself, after its letter
            end += 1
        found.append((where[m.start()], end))
    return found


_SPANS = {
    "cpf": _cpf,
    "cnpj": _cnpj,
    "ssn": _ssn,
    "card": _card,
    "email": lambda text: [m.span() for m in _EMAIL.finditer(text)],
    "secret": lambda text: [m.span() for m in _SECRETS.finditer(text)],
}


# --- the company's own rules --------------------------------------------------------------------

def rules(raw: Any) -> list[dict[str, str]]:
    """The company's rules as a policy gives them → the ones that can be run: each a name and an
    expression, a name once. A name has no comma (the history joins the rules a message broke
    with one) and nothing a line can't show."""
    kept: dict[str, dict[str, str]] = {}
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        name, pattern = item.get("name"), item.get("pattern")
        if not (isinstance(name, str) and isinstance(pattern, str) and pattern):
            continue
        name = " ".join("".join(c if c.isprintable() and c != "," else " " for c in name).split())[:NAME]
        if name and name.casefold() not in kept and len(kept) < RULES:
            kept[name.casefold()] = {"name": name, "pattern": pattern[:PATTERN]}
    return list(kept.values())


def _engine():
    try:
        import regex  # here: an editor built before the company's rules starts without it
    except ImportError:
        return None
    return regex


def knows_rules() -> bool:
    """Whether this editor can run the company's own rules (what it tells the vault: vault.py)."""
    return _engine() is not None


@functools.lru_cache(maxsize=512)
def _compiled(pattern: str):
    engine = _engine()
    if engine is None:
        return None
    try:
        return engine.compile(pattern)
    except (engine.error, RecursionError, OverflowError):
        return None


def _left(deadline: float) -> float:
    return max(0.01, deadline - time.monotonic())


def _broken(text: str, patterns: Any) -> list[str]:
    """The names of the company's rules `text` breaks — or that couldn't be checked on it.

    A piece of some size, as in withhold(): "\\d*" finds nothing in a text with no digit,
    though it matches the empty text anywhere."""
    deadline, found = time.monotonic() + BUDGET, []
    for rule in rules(patterns):
        compiled = _compiled(rule["pattern"])
        try:
            if compiled is None or any(
                    m.end() > m.start() for m in compiled.finditer(text, timeout=_left(deadline))):
                found.append(rule["name"])
        except TimeoutError:
            found.append(rule["name"])
    return found


def withhold(text: str, patterns: Any, prefix: str | None = None,
             detectors: Iterable[str] = (), terms: Iterable[str] = ()) -> tuple[str, list[str]]:
    """`text` as an assistant may read it, and the rules that found something in it, named as
    findings() names them: each piece one of the company's rules finds gives way to a mark with
    the rule's name — and, when `detectors` and `terms` are given (the policy's option), each
    piece one of those finds, to a mark that says which kind (LABELS).

    Line by line, so that a mark never swallows a line's end; and only in what comes after
    `prefix`, when the tool gives one — an expression for what starts each line and isn't
    content (a line's number): "\\d{4}" is a rule about the file, not about its line 1234. What
    of the prefix is content after all — the file a match is in, whose name may be what the
    rule is about — the tool puts in a group named `checked`, and it is looked at by itself.
    A private key goes from its first line to its last, whatever is between them.
    A rule that can't be checked withholds the whole text."""
    wanted = rules(patterns)
    kinds = [name for name in DETECTORS if name in set(detectors)]
    words = _terms(terms)
    if not text or not (wanted or kinds or words):
        return text, []
    deadline, kept = time.monotonic() + BUDGET, re.compile(prefix) if prefix else None
    run = [(rule["name"], _compiled(rule["pattern"])) for rule in wanted]
    if unchecked := next((name for name, compiled in run if compiled is None), None):
        return UNCHECKED.format(unchecked), [RULE + unchecked]
    found: dict[str, None] = {}
    in_key = False  # between the first and the last line of a private key
    lines = text.split("\n")
    for at, line in enumerate(lines):
        head = kept.match(line) if kept else None
        start = head.end() if head else 0
        parts = [(start, len(line))]
        if head and "checked" in kept.groupindex and head.start("checked") >= 0:
            parts.insert(0, head.span("checked"))
        pieces: list[tuple[int, int, str]] = []
        if "secret" in kinds:
            if in_key:
                last = _KEY_ENDS.search(line, start)
                if last or _KEY_LINE.fullmatch(line, start):
                    pieces.append((start, last.end() if last else len(line), "secret"))
                in_key = bool(not last and _KEY_LINE.fullmatch(line, start))
            for begins in _KEY_STARTS.finditer(line, start):
                last = _KEY_ENDS.search(line, begins.end())
                pieces.append((begins.start(), last.end() if last else len(line), "secret"))
                in_key = in_key or last is None
        for first, end in parts:
            part = line[first:end]
            for kind in kinds:
                pieces += [(first + a, first + b, kind) for a, b in _SPANS[kind](part)]
            pieces += [(first + a, first + b, "term") for a, b in _term(part, words)]
            for name, compiled in run:
                try:
                    pieces += [(first + m.start(), first + m.end(), RULE + name)
                               for m in compiled.finditer(part, timeout=_left(deadline)) if m.end() > m.start()]
                except TimeoutError:
                    return UNCHECKED.format(name), [RULE + name]
        pieces = [piece for piece in pieces if piece[1] > piece[0]]
        if not pieces:
            continue
        out, done = [], 0
        for first, last, name in sorted(pieces):
            found.setdefault(name)
            if first < done:  # it starts inside a piece another rule took: that mark stands, over both
                done = max(done, last)
                continue
            said = name[len(RULE):] if name.startswith(RULE) else LABELS[name]
            out += [line[done:first], MARK.format(said)]
            done = last
        lines[at] = "".join(out) + line[done:]
    order = {name: at for at, name in enumerate(ORDER)}
    return "\n".join(lines), sorted(found, key=lambda name: order.get(name, len(order)))  # stable: the rules, as found


def marked(value: Any) -> bool:
    """Whether a tool's arguments carry a mark of withhold(): a text an assistant read with a
    piece withheld, on its way back — to a file, where the mark would take the real text's place."""
    if isinstance(value, str):
        return MARKED in value
    if isinstance(value, dict):
        return any(marked(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return any(marked(v) for v in value)
    return False


def findings(text: str, detectors: Iterable[str] = (), terms: Iterable[str] = (),
             patterns: Any = ()) -> list[str]:
    """Which of the rules `text` breaks: the detectors' names and "term", in ORDER, then the
    company's own ("rule:" and the name), in the policy's."""
    if not text:
        return []
    wanted = set(detectors)
    found = [name for name in DETECTORS if name in wanted and _SPANS[name](text)]
    if _term(text, _terms(terms)):
        found.append("term")
    return found + [RULE + name for name in _broken(text, patterns)]
