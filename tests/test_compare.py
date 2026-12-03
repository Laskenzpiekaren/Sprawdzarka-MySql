from sprawdzarka.compare import punctuation_issues, split_statements, tokens_equal


def test_whitespace_and_enters_do_not_matter() -> None:
    a = "SELECT imie, miasto\nFROM   klienci\nORDER BY imie;"
    b = "select imie, miasto from klienci order by imie;"
    assert tokens_equal(a, b)


def test_missing_comma_is_detected() -> None:
    expected = "SELECT k.imie, z.kwota FROM t;"
    student = "SELECT k.imie z.kwota FROM t;"
    assert not tokens_equal(expected, student)
    issues = punctuation_issues(expected, student)
    assert any("przecinka" in item for item in issues)


def test_missing_semicolon_is_detected() -> None:
    expected = "SELECT imie FROM klienci;"
    student = "SELECT imie FROM klienci"
    issues = punctuation_issues(expected, student)
    assert any("średnika" in item for item in issues)


def test_split_keeps_semicolon_and_ignores_blank_lines() -> None:
    script = """
    SELECT 1;

    SELECT 2;
    """
    parts = split_statements(script)
    assert len(parts) == 2
    assert parts[0].endswith(";")
    assert parts[1].endswith(";")
