from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from sprawdzarka.batch import check_answers_folder
from sprawdzarka.checker import check_assignment, helper_sql_from_script, tasks_from_sql
from sprawdzarka.config import ANSWERS_DIR
from sprawdzarka.models import Assignment
from sprawdzarka.storage import AssignmentStore

_KLIENCI_TITLES = [
    "CREATE TABLE klienci",
    "CREATE TABLE zamowienia",
    "INSERT klienci",
    "INSERT zamowienia",
    "Lista klientów",
    "Suma zamówień z Warszawy",
    "Liczba klientów wg miasta",
    "Najdroższe zamówienie",
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="sprawdzarka",
        description="Sprawdzarka zadań SQL (MySQL, foldery uczniów, OCR Tesseract).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("zadanie", help="Zarządzanie zadaniami nauczyciela")
    create_sub = create.add_subparsers(dest="zadanie_cmd", required=True)

    utworz = create_sub.add_parser("utworz", help="Zapisz zadanie w MySQL")
    utworz.add_argument("--id", required=True)
    utworz.add_argument("--tytul", default="")
    utworz.add_argument("--wzorzec", required=True, help="Pełny poprawny SQL (od CREATE TABLE do końca)")
    utworz.add_argument("--schema", default="", help="Opcjonalnie doklejany na początek")
    utworz.add_argument("--dane", default="", help="Opcjonalnie doklejany po schemacie")
    utworz.add_argument("--opis", default="")

    create_sub.add_parser("lista", help="Pokaż zapisane zadania")

    sprawdz = sub.add_parser("sprawdz", help="Sprawdź jedną odpowiedź")
    sprawdz.add_argument("--zadanie", required=True)
    sprawdz.add_argument("--tekst", help="SQL wklejony jako tekst")
    sprawdz.add_argument("--tekst-plik", help="Plik .sql z odpowiedzią")
    sprawdz.add_argument("--obraz", help="Zrzut ekranu (png/jpg) — OCR Tesseract")
    sprawdz.add_argument("--json", action="store_true")

    folder = sub.add_parser("sprawdz-folder", help="Sprawdź podfoldery uczniów")
    folder.add_argument("--zadanie", required=True)
    folder.add_argument("--folder", help="Domyślnie data/odpowiedzi/<id>")
    folder.add_argument("--json", action="store_true")

    sub.add_parser("ui", help="Proste UI na http://127.0.0.1:8000")
    sub.add_parser("seed", help="Wczytaj przykładowe zadanie klienci")

    args = parser.parse_args(argv)

    if args.command == "ui":
        from sprawdzarka.web import run

        run()
        return 0

    store = AssignmentStore()

    if args.command == "seed":
        assignment = _example_assignment()
        store.save(assignment)
        source = Path(__file__).resolve().parent.parent / "examples" / "odpowiedzi" / "klienci"
        target = ANSWERS_DIR / assignment.id
        if source.exists():
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(source, target)
        print(f"Zapisano sprawdzian {assignment.id} ({len(assignment.tasks)} zadań)")
        print(f"Przykładowe odpowiedzi: {target}")
        return 0

    if args.command == "zadanie" and args.zadanie_cmd == "utworz":
        helper_parts = []
        if args.schema:
            helper_parts.append(_read(args.schema))
        if args.dane:
            helper_parts.append(_read(args.dane))
        script = _read(args.wzorzec)
        helper = "\n\n".join(helper_parts) or helper_sql_from_script(script)
        assignment = Assignment(
            id=args.id,
            title=args.tytul or args.id,
            helper_sql=helper,
            tasks=tasks_from_sql(script),
            description=args.opis,
        )
        store.save(assignment)
        print(f"Zapisano sprawdzian {assignment.id} w MySQL ({len(assignment.tasks)} zadań)")
        return 0

    if args.command == "zadanie" and args.zadanie_cmd == "lista":
        items = store.list_all()
        if not items:
            print("Brak zadań.")
            return 0
        for item in items:
            print(f"{item.id}\t{item.title}\t{len(item.tasks)} zadań")
        return 0

    if args.command == "sprawdz":
        sources = [bool(args.tekst), bool(args.tekst_plik), bool(args.obraz)]
        if sum(sources) != 1:
            parser.error("Podaj dokładnie jedno z: --tekst, --tekst-plik, --obraz")
        assignment = store.load(args.zadanie)
        sql_text = args.tekst
        if args.tekst_plik:
            sql_text = _read(args.tekst_plik)
        result = check_assignment(assignment, sql_text=sql_text, image_path=args.obraz)
        if args.json:
            print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2, default=str))
        else:
            _print_result(result)
        return 0 if result.ok else 1

    if args.command == "sprawdz-folder":
        assignment = store.load(args.zadanie)
        root = Path(args.folder) if args.folder else ANSWERS_DIR / assignment.id
        reports = check_answers_folder(assignment, root)
        store.save_run(assignment.id, reports)
        if args.json:
            payload = [
                {"uczen": report.student, "ok": report.ok_count, "total": report.total,
                 "wyniki": [item.to_dict() for item in report.checks]}
                for report in reports
            ]
            print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
        else:
            if not reports:
                print(f"Brak podfolderów uczniów w {root}")
                return 1
            for report in reports:
                print(f"{report.student}: {report.ok_count}/{report.total}")
                for item in report.checks:
                    mark = "OK" if item.ok else "BŁĄD"
                    print(f"  [{mark}] Z{item.query_index + 1} {item.task_title or item.filename or ''} — {item.details}")
        return 0

    return 1


def _read(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


def _example_assignment() -> Assignment:
    base = Path(__file__).resolve().parent.parent / "examples" / "klienci"
    script = _read(str(base / "wzorzec.sql"))
    return Assignment(
        id="klienci",
        title="Klienci i zamówienia",
        helper_sql=helper_sql_from_script(script),
        tasks=tasks_from_sql(script, _KLIENCI_TITLES),
        description="Przykład: 8 zadań, każde z własną oczekiwaną odpowiedzią; zrzuty w dowolnej kolejności",
    )


def _print_result(result) -> None:
    status = "OK" if result.ok else "BŁĄD"
    print(f"[{status}] {result.verdict}")
    print(result.details)
    if result.ocr_confidence is not None:
        print(f"Pewność OCR: {result.ocr_confidence:.0f}%")
    for warning in result.warnings:
        print(f"uwaga: {warning}")
    print()
    print("SQL ucznia (surowy):")
    print(result.student_sql_raw or "(pusto)")


if __name__ == "__main__":
    sys.exit(main())
