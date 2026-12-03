from pathlib import Path

import pytest

from sprawdzarka.checker import check_tasks, compare_scripts, helper_sql_from_script, tasks_from_sql
from sprawdzarka.db import ping
from sprawdzarka.models import Assignment, Verdict
from sprawdzarka.storage import AssignmentStore

MYSQL = ping()

EXPECTED = Path("examples/klienci/wzorzec.sql").read_text(encoding="utf-8")


def test_whitespace_differences_pass() -> None:
    messy = """
    select
        imie,
        miasto
    from   klienci
    order by imie
    ;
    """
    result = compare_scripts("SELECT imie, miasto FROM klienci ORDER BY imie;", messy)[0]
    assert result.ok
    assert result.verdict == Verdict.MATCH_NORMALIZED


def test_keyword_case_passes() -> None:
    results = compare_scripts(
        "SELECT imie FROM klienci;",
        "select imie from klienci;",
    )
    assert results[0].ok


def test_missing_comma_fails_punctuation() -> None:
    results = compare_scripts(
        "SELECT k.imie, z.kwota FROM t;",
        "SELECT k.imie z.kwota FROM t;",
    )
    assert not results[0].ok
    assert results[0].verdict == Verdict.PUNCTUATION
    assert "przecinka" in results[0].details


def test_missing_semicolon_between_queries() -> None:
    expected = "SELECT 1; SELECT 2;"
    student = "SELECT 1 SELECT 2;"
    results = compare_scripts(expected, student)
    assert any(item.verdict == Verdict.PUNCTUATION for item in results)
    assert any("średnika" in item.details for item in results)


def test_screenshot_order_does_not_matter() -> None:
    expected = "SELECT a FROM t; SELECT b FROM t;"
    student = "select b from t;\n\nselect a from t;"
    results = [item for item in compare_scripts(expected, student) if item.verdict != Verdict.EXTRA]
    assert all(item.ok for item in results)


def _klienci() -> Assignment:
    return Assignment(
        id="klienci",
        title="Klienci",
        helper_sql=helper_sql_from_script(EXPECTED),
        tasks=tasks_from_sql(EXPECTED),
    )


def test_check_tasks_scores_each_task() -> None:
    assignment = _klienci()
    assert len(assignment.tasks) == 8
    results = check_tasks(assignment, EXPECTED)
    assert len(results) == 8
    assert all(item.ok for item in results)

    missing_last = "\n\n".join(task.expected_sql for task in assignment.tasks[:-1])
    partial = check_tasks(assignment, missing_last)
    assert partial[-1].verdict == Verdict.MISSING
    assert sum(1 for item in partial if item.ok) == 7

    broken = EXPECTED.replace("k.imie, z.kwota", "k.imie z.kwota")
    punct = check_tasks(assignment, broken)
    assert any(item.verdict == Verdict.PUNCTUATION for item in punct)
    assert any("przecinka" in item.details for item in punct)


@pytest.mark.skipif(MYSQL is not None, reason=f"MySQL niedostępny: {MYSQL}")
def test_store_roundtrip() -> None:
    store = AssignmentStore()
    assignment = _klienci()
    store.save(assignment)
    loaded = store.load("klienci")
    assert "CREATE TABLE klienci" in loaded.expected_sql
    assert len(loaded.tasks) == 8
    assert loaded.tasks[4].expected_sql.strip().upper().startswith("SELECT")
