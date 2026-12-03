from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from sprawdzarka.normalize import strip_comments

_PUNCT_NAMES = {
    ";": "średnika",
    ",": "przecinka",
    "(": "nawiasu otwierającego",
    ")": "nawiasu zamykającego",
    ".": "kropki",
    "*": "gwiazdki",
    "=": "znaku równości",
    "<": "znaku <",
    ">": "znaku >",
    "!": "wykrzyknika",
    "'": "cudzysłowu",
    '"': "cudzysłowu",
    "`": "backticka",
}

_TWOCHAR = ("<=", ">=", "<>", "!=", "||", "&&")
_TOKEN_WORD = re.compile(r"[A-Za-z_ąćęłńóśźżĄĆĘŁŃÓŚŹŻ][\wąćęłńóśźżĄĆĘŁŃÓŚŹŻ]*", re.UNICODE)
_TOKEN_NUMBER = re.compile(r"\d+(?:\.\d+)?")


@dataclass(frozen=True)
class Token:
    raw: str
    kind: str  # word, string, number, punct

    @property
    def key(self) -> str:
        if self.kind in {"string", "punct", "number"}:
            return self.raw
        return self.raw.casefold()

    @property
    def is_punct(self) -> bool:
        return self.kind == "punct"


def tokenize(sql: str) -> list[Token]:
    """Tokeny SQL: białe znaki i komentarze znikają, przecinki i średniki zostają."""
    text = strip_comments(sql)
    tokens: list[Token] = []
    i = 0
    length = len(text)
    while i < length:
        ch = text[i]
        if ch.isspace():
            i += 1
            continue
        if ch in {"'", '"', "`"}:
            chunk, i = _read_quoted(text, i)
            tokens.append(Token(chunk, "string"))
            continue
        two = text[i : i + 2]
        if two in _TWOCHAR:
            tokens.append(Token(two, "punct"))
            i += 2
            continue
        word = _TOKEN_WORD.match(text, i)
        if word:
            tokens.append(Token(word.group(), "word"))
            i = word.end()
            continue
        number = _TOKEN_NUMBER.match(text, i)
        if number:
            tokens.append(Token(number.group(), "number"))
            i = number.end()
            continue
        tokens.append(Token(ch, "punct"))
        i += 1
    return tokens


def token_keys(sql: str) -> list[str]:
    return [token.key for token in tokenize(sql)]


def split_statements(sql: str) -> list[str]:
    """Dzieli skrypt na zdania po średniku (poza stringami). Średnik zostaje przy zdaniu."""
    text = strip_comments(sql)
    statements: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    i = 0
    while i < len(text):
        ch = text[i]
        if quote:
            buf.append(ch)
            if ch == quote:
                if quote != "`" and i + 1 < len(text) and text[i + 1] == quote:
                    buf.append(text[i + 1])
                    i += 2
                    continue
                quote = None
            elif ch == "\\" and quote != "`":
                if i + 1 < len(text):
                    buf.append(text[i + 1])
                    i += 2
                    continue
            i += 1
            continue
        if ch in {"'", '"', "`"}:
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch == ";":
            buf.append(";")
            statement = "".join(buf).strip()
            if statement:
                statements.append(statement)
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def tokens_equal(left: str, right: str) -> bool:
    return token_keys(left) == token_keys(right)


def similarity(left: str, right: str) -> float:
    return SequenceMatcher(None, token_keys(left), token_keys(right)).ratio()


def punctuation_issues(expected: str, student: str) -> list[str]:
    expected_tokens = tokenize(expected)
    student_tokens = tokenize(student)
    matcher = SequenceMatcher(
        None,
        [token.key for token in expected_tokens],
        [token.key for token in student_tokens],
    )
    issues: list[str] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag == "delete":
            issues.extend(_punct_labels(expected_tokens[i1:i2], "brak"))
        elif tag == "insert":
            issues.extend(_punct_labels(student_tokens[j1:j2], "zbędny"))
        elif tag == "replace":
            issues.extend(_punct_labels(expected_tokens[i1:i2], "brak"))
            issues.extend(_punct_labels(student_tokens[j1:j2], "zbędny"))
    # unikalne, zachowaj kolejność
    seen: set[str] = set()
    unique: list[str] = []
    for item in issues:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


def content_words(sql: str) -> list[str]:
    return [token.key for token in tokenize(sql) if not token.is_punct]


def _punct_labels(tokens: list[Token], prefix: str) -> list[str]:
    labels: list[str] = []
    for token in tokens:
        if not token.is_punct:
            continue
        name = _PUNCT_NAMES.get(token.raw, f"znaku «{token.raw}»")
        if prefix == "brak":
            labels.append(f"brak {name}")
        else:
            labels.append(f"zbędny {name}")
    return labels


def _read_quoted(text: str, start: int) -> tuple[str, int]:
    quote = text[start]
    i = start + 1
    chars = [quote]
    while i < len(text):
        ch = text[i]
        chars.append(ch)
        if quote != "`" and ch == "\\" and i + 1 < len(text):
            chars.append(text[i + 1])
            i += 2
            continue
        if ch == quote:
            if quote != "`" and i + 1 < len(text) and text[i + 1] == quote:
                chars.append(text[i + 1])
                i += 2
                continue
            return "".join(chars), i + 1
        i += 1
    return "".join(chars), len(text)
