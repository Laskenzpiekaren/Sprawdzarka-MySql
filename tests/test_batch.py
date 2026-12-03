from pathlib import Path

from sprawdzarka.batch import check_answers_folder, discover_students, natural_key
from sprawdzarka.checker import helper_sql_from_script, tasks_from_sql
from sprawdzarka.models import Assignment, Verdict

EXPECTED = Path("examples/klienci/wzorzec.sql").read_text(encoding="utf-8")


def test_natural_sort_puts_10_after_2() -> None:
    names = ["10.png", "2.png", "1.png"]
    assert sorted(names, key=natural_key) == ["1.png", "2.png", "10.png"]


def test_discover_students_uses_subfolders(tmp_path: Path) -> None:
    first = tmp_path / "uczen1"
    second = tmp_path / "uczen2"
    first.mkdir()
    second.mkdir()
    (first / "2.png").write_bytes(b"x")
    (first / "10.png").write_bytes(b"x")
    (first / "1.png").write_bytes(b"x")
    (second / "1.sql").write_text("SELECT 1", encoding="utf-8")
    (tmp_path / "ignore.txt").write_text("nope", encoding="utf-8")

    found = discover_students(tmp_path)
    assert list(found) == ["uczen1", "uczen2"]
    assert [path.name for path in found["uczen1"]] == ["1.png", "2.png", "10.png"]
    assert found["uczen2"][0].name == "1.sql"


def test_folder_check_ignores_file_order() -> None:
    assignment = Assignment(
        id="klienci",
        title="Klienci",
        helper_sql=helper_sql_from_script(EXPECTED),
        tasks=tasks_from_sql(EXPECTED),
    )
    reports = {
        item.student: item
        for item in check_answers_folder(assignment, Path("examples/odpowiedzi/klienci"))
    }
    uczen1 = reports["uczen1"]
    assert uczen1.ok_count == 7
    punct = [item for item in uczen1.checks if item.verdict == Verdict.PUNCTUATION]
    assert punct
    assert any("przecinka" in item.details for item in punct)

    uczen2 = reports["uczen2"]
    assert uczen2.ok_count == 2
    assert sum(1 for item in uczen2.checks if item.verdict == Verdict.MISSING) >= 4
