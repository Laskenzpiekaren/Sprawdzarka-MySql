from __future__ import annotations

from dataclasses import InitVar, asdict, dataclass, field
from enum import StrEnum
from typing import Any


class Verdict(StrEnum):
    MATCH_NORMALIZED = "match_normalized"
    MATCH_RESULT = "match_result"
    PUNCTUATION = "punctuation"
    FAIL = "fail"
    PARSE_ERROR = "parse_error"
    EXEC_ERROR = "exec_error"
    OCR_EMPTY = "ocr_empty"
    OCR_ERROR = "ocr_error"
    MISSING = "missing"
    EXTRA = "extra"


class InputSource(StrEnum):
    TEXT = "text"
    IMAGE = "image"


@dataclass
class Task:
    """Jedno zadanie sprawdzianu — oczekiwana odpowiedź tylko do tego punktu."""

    title: str
    expected_sql: str


def _tasks_from_payload(data: dict[str, Any]) -> list[Task]:
    raw_tasks = data.get("tasks")
    if isinstance(raw_tasks, list) and raw_tasks:
        tasks: list[Task] = []
        for index, item in enumerate(raw_tasks, start=1):
            if isinstance(item, str):
                sql = item.strip()
                title = f"Zadanie {index}"
            else:
                sql = str(item.get("expected_sql") or "").strip()
                title = str(item.get("title") or f"Zadanie {index}").strip()
            if sql:
                tasks.append(Task(title=title, expected_sql=sql))
        if tasks:
            return tasks
    script = str(data.get("expected_sql") or data.get("script") or "").strip()
    if not script and isinstance(data.get("expected_queries"), dict):
        script = str(data["expected_queries"].get("script") or "").strip()
    if script:
        return [Task(title="Wzorzec", expected_sql=script)]
    queries = data.get("expected_queries")
    if isinstance(queries, list):
        return [
            Task(title=f"Zadanie {index}", expected_sql=str(item).strip())
            for index, item in enumerate(queries, start=1)
            if str(item).strip()
        ]
    return []


@dataclass
class Assignment:
    """Sprawdzian: opcjonalny schemat pomocniczy + lista osobnych zadań."""

    id: str
    title: str
    tasks: list[Task] = field(default_factory=list)
    helper_sql: str = ""
    description: str = ""
    schema_sql: str = ""
    seed_sql: str = ""
    source_sql: InitVar[str] = ""

    def __post_init__(self, source_sql: str) -> None:
        if source_sql.strip() and not self.tasks:
            self.tasks = [Task(title="Wzorzec", expected_sql=source_sql.strip())]
        if not self.helper_sql and self.schema_sql:
            self.helper_sql = self.schema_sql

    @property
    def expected_sql(self) -> str:
        parts = [self.helper_sql] + [task.expected_sql for task in self.tasks]
        return "\n\n".join(part.strip() for part in parts if part.strip())

    @property
    def expected_queries(self) -> list[str]:
        return [task.expected_sql for task in self.tasks]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "helper_sql": self.helper_sql,
            "description": self.description,
            "tasks": [{"title": task.title, "expected_sql": task.expected_sql} for task in self.tasks],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Assignment:
        helper = str(data.get("helper_sql") or data.get("schema_sql") or "").strip()
        return cls(
            id=data["id"],
            title=data.get("title") or data["id"],
            tasks=_tasks_from_payload(data),
            helper_sql=helper,
            description=data.get("description") or "",
            schema_sql=helper,
            seed_sql=data.get("seed_sql") or "",
            source_sql=str(data.get("expected_sql") or ""),
        )


@dataclass
class CheckResult:
    ok: bool
    verdict: Verdict
    source: InputSource
    student_sql_raw: str
    student_sql_normalized: str
    expected_sql_normalized: str
    details: str
    ocr_confidence: float | None = None
    warnings: list[str] = field(default_factory=list)
    filename: str | None = None
    query_index: int = 0
    task_title: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["verdict"] = str(self.verdict)
        data["source"] = str(self.source)
        return data


@dataclass
class StudentReport:
    student: str
    checks: list[CheckResult]
    ocr_text: str = ""
    source_files: list[str] = field(default_factory=list)

    @property
    def ok_count(self) -> int:
        return sum(1 for item in self.checks if item.ok)

    @property
    def total(self) -> int:
        return sum(1 for item in self.checks if item.verdict != Verdict.EXTRA)
