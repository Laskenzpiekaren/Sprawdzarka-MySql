from sprawdzarka.normalize import canonical_sql, collapse_whitespace, normalize_text


def test_collapse_whitespace_ignores_enters_and_tabs() -> None:
    messy = "SELECT\n\t*\r\nFROM   klienci"
    assert collapse_whitespace(messy) == "SELECT * FROM klienci"


def test_normalize_text_ignores_whitespace_but_keeps_literal_case() -> None:
    a = "SELECT  imie\nFROM klienci WHERE miasto = 'Warszawa';"
    b = "SELECT imie FROM klienci WHERE miasto = 'Warszawa'"
    c = "SELECT imie FROM klienci WHERE miasto = 'warszawa'"
    assert normalize_text(a) == normalize_text(b)
    assert normalize_text(a) != normalize_text(c)


def test_canonical_sql_ignores_formatting() -> None:
    a = "SELECT imie FROM klienci WHERE miasto = 'Warszawa'"
    b = "select\nimie\nfrom klienci\nwhere miasto='Warszawa'"
    assert canonical_sql(a) == canonical_sql(b)
