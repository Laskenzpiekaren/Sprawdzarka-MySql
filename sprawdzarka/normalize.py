from __future__ import annotations

import re

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

DIALECT = "mysql"

_WHITESPACE_RE = re.compile(r"\s+")
_LINE_COMMENT_RE = re.compile(r"--.*?$", re.MULTILINE)
_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)


def collapse_whitespace(sql: str) -> str:
    """Ignoruje entery, taby i wielokrotne spacje — zostaje jeden odstęp."""
    return _WHITESPACE_RE.sub(" ", sql.replace("\r\n", "\n").replace("\r", "\n")).strip()


def strip_comments(sql: str) -> str:
    sql = _BLOCK_COMMENT_RE.sub(" ", sql)
    sql = _LINE_COMMENT_RE.sub(" ", sql)
    return sql


def strip_trailing_semicolons(sql: str) -> str:
    return sql.rstrip().rstrip(";").rstrip()


def normalize_text(sql: str) -> str:
    """Normalizacja tekstowa: komentarze, średniki, entery, taby i wielokrotne spacje.

    Wielkości liter nie ruszamy — w SQL `'Warszawa'` i `'warszawa'` to różne stałe.
    Porównanie bez względu na case słów kluczowych robi warstwa AST.
    """
    cleaned = strip_trailing_semicolons(strip_comments(sql))
    return collapse_whitespace(cleaned)


def canonical_sql(sql: str, dialect: str = DIALECT) -> str | None:
    """Kanoniczna postać AST (sqlglot). None gdy SQL się nie parsuje."""
    cleaned = strip_trailing_semicolons(strip_comments(sql))
    cleaned = collapse_whitespace(cleaned)
    if not cleaned:
        return None
    try:
        expression = sqlglot.parse_one(cleaned, read=dialect)
    except ParseError:
        return None
    return expression.sql(dialect=dialect, pretty=False, identify=False)


def looks_like_write(sql: str) -> bool:
    """Prosta blokada zapisów — uczeń ma tylko odpytywać bazę zadania."""
    cleaned = strip_trailing_semicolons(strip_comments(sql))
    collapsed = collapse_whitespace(cleaned).casefold()
    blocked = (
        "insert ",
        "update ",
        "delete ",
        "drop ",
        "alter ",
        "create ",
        "attach ",
        "pragma ",
        "replace ",
        "truncate ",
        "vacuum ",
        "reindex ",
        "grant ",
        "revoke ",
        "load ",
    )
    return any(collapsed.startswith(prefix) or f"; {prefix}" in collapsed for prefix in blocked)


def is_select(sql: str, dialect: str = DIALECT) -> bool:
    cleaned = strip_trailing_semicolons(strip_comments(sql))
    try:
        expression = sqlglot.parse_one(cleaned, read=dialect)
    except ParseError:
        return not looks_like_write(sql)
    return isinstance(expression, (exp.Select, exp.Union, exp.With))
