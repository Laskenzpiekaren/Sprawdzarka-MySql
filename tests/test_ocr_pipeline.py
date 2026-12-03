from pathlib import Path
from shutil import which

import pytest

from sprawdzarka.batch import check_answers_folder
from sprawdzarka.checker import helper_sql_from_script, tasks_from_sql
from sprawdzarka.models import Assignment, Verdict
from sprawdzarka.ocr import configure_tesseract, extract_sql_from_image
from sprawdzarka.screenshots import render_sql_screenshot

_ROOT = Path(__file__).resolve().parent.parent
_TESS = _ROOT / ".tools" / "usr" / "bin" / "tesseract"

EXPECTED = Path("examples/klienci/wzorzec.sql").read_text(encoding="utf-8")

SHOTS = {
    "zrzut_z.png": """
CREATE TABLE klienci (
    id INT PRIMARY KEY,
    imie VARCHAR(100) NOT NULL,
    miasto VARCHAR(100) NOT NULL);
""",
    "aaa.png": """
CREATE TABLE zamowienia (
    id INT PRIMARY KEY,
    klient_id INT NOT NULL,
    kwota DECIMAL(10, 2) NOT NULL,
    FOREIGN KEY (klient_id) REFERENCES klienci(id)
);
""",
    "srodek.png": """
INSERT INTO klienci (id, imie, miasto) VALUES
    (1, 'Anna', 'Warszawa'),
    (2, 'Bartek', 'Krakow'),
    (3, 'Celina', 'Warszawa');

INSERT INTO zamowienia (id, klient_id, kwota) VALUES
    (1, 1, 120.0),
    (2, 1, 80.0),
    (3, 2, 50.0),
    (4, 3, 300.0);
""",
    "koniec.png": """
select
    imie,
    miasto
from   klienci
order by imie;


SELECT k.imie, SUM(z.kwota) AS suma
FROM klienci k
JOIN zamowienia z ON z.klient_id = k.id
WHERE k.miasto = 'Warszawa'
GROUP BY k.id, k.imie
ORDER BY suma DESC;

SELECT miasto, COUNT(*) AS ile
FROM klienci
GROUP BY miasto
ORDER BY miasto;

SELECT k.imie, z.kwota
FROM klienci k
JOIN zamowienia z ON z.klient_id = k.id
ORDER BY z.kwota DESC
LIMIT 1;
""",
}


@pytest.mark.skipif(not _TESS.exists() and which("tesseract") is None, reason="Brak Tesseract")
def test_ocr_shuffled_screenshots_match_continuous_reference(tmp_path: Path) -> None:
    student = tmp_path / "uczen_ocr"
    student.mkdir()
    for name, sql in SHOTS.items():
        render_sql_screenshot(sql.strip() + "\n", student / name)

    sample = extract_sql_from_image(student / "zrzut_z.png")
    assert "CREATE TABLE klienci" in sample.text
    assert ");" in sample.text or ")" in sample.text

    assignment = Assignment(
        id="klienci",
        title="Klienci",
        helper_sql=helper_sql_from_script(EXPECTED),
        tasks=tasks_from_sql(EXPECTED),
    )
    reports = check_answers_folder(assignment, tmp_path)
    assert len(reports) == 1
    report = reports[0]
    assert report.ok_count == report.total
    assert all(item.ok for item in report.checks if item.verdict != Verdict.EXTRA)
    selects = [item for item in report.checks if "SELECT" in item.expected_sql_normalized.upper()]
    assert selects
    assert any("MySQL" in item.details for item in selects)
