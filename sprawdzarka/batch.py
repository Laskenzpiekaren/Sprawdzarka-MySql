from __future__ import annotations

import re
from pathlib import Path

from sprawdzarka.checker import check_tasks, verify_execution
from sprawdzarka.ingest import IMAGE_SUFFIXES, SUPPORTED_SUFFIXES, ingest_file
from sprawdzarka.models import Assignment, CheckResult, InputSource, StudentReport, Verdict

_NATURAL_RE = re.compile(r"(\d+)")


def natural_key(name: str) -> list[int | str]:
    parts = _NATURAL_RE.split(name)
    return [int(part) if part.isdigit() else part.casefold() for part in parts]


def list_answer_files(folder: Path) -> list[Path]:
    files = [
        path
        for path in folder.iterdir()
        if path.is_file()
        and not path.name.startswith(".")
        and path.suffix.lower() in SUPPORTED_SUFFIXES
    ]
    return sorted(files, key=lambda path: natural_key(path.name))


def discover_students(root: Path) -> dict[str, list[Path]]:
    """Podfoldery = uczniowie. Kolejność plików nie ma znaczenia — OCR idzie ze wszystkich."""
    if not root.exists():
        return {}
    found: dict[str, list[Path]] = {}
    for child in sorted(root.iterdir(), key=lambda path: natural_key(path.name)):
        if child.is_dir() and not child.name.startswith("."):
            files = list_answer_files(child)
            if files:
                found[child.name] = files
    return found


def collect_student_sql(files: list[Path]) -> tuple[str, list[str], InputSource, float | None, list[str]]:
    chunks: list[str] = []
    names: list[str] = []
    warnings: list[str] = []
    confidences: list[float] = []
    saw_image = False
    for path in files:
        try:
            ingested = ingest_file(path)
        except (OSError, RuntimeError, ValueError) as exc:
            warnings.append(f"{path.name}: {exc}")
            continue
        if path.suffix.lower() in IMAGE_SUFFIXES:
            saw_image = True
        if ingested.ocr_confidence is not None:
            confidences.append(ingested.ocr_confidence)
        warnings.extend(f"{path.name}: {item}" for item in ingested.warnings)
        if ingested.raw_sql.strip():
            chunks.append(ingested.raw_sql.strip())
            names.append(path.name)
    combined = "\n\n".join(chunks)
    confidence = sum(confidences) / len(confidences) if confidences else None
    source = InputSource.IMAGE if saw_image else InputSource.TEXT
    return combined, names, source, confidence, warnings


def check_student_folder(assignment: Assignment, student: str, files: list[Path]) -> StudentReport:
    combined, names, source, confidence, warnings = collect_student_sql(files)
    label = ", ".join(names) if names else None
    checks = check_tasks(
        assignment,
        combined,
        source=source,
        filename=label,
        warnings=warnings,
        ocr_confidence=confidence,
    )
    if not checks:
        checks = [
            CheckResult(
                ok=False,
                verdict=Verdict.OCR_EMPTY,
                source=source,
                student_sql_raw=combined,
                student_sql_normalized="",
                expected_sql_normalized="",
                details="Brak SQL po OCR.",
                filename=label,
                warnings=warnings,
            )
        ]
    else:
        checks = verify_execution(assignment, checks)
    return StudentReport(
        student=student,
        checks=checks,
        ocr_text=combined,
        source_files=names,
    )


def check_answers_folder(assignment: Assignment, root: Path) -> list[StudentReport]:
    students = discover_students(root)
    return [
        check_student_folder(assignment, student, files)
        for student, files in students.items()
    ]
