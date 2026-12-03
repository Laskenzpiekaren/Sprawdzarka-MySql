from __future__ import annotations

import json
from pathlib import Path

from sprawdzarka.db import connect, init_app_db
from sprawdzarka.models import Assignment, CheckResult, InputSource, StudentReport, Verdict


class AssignmentStore:
    """Zadania i wyniki sprawdzania w MySQL."""

    def __init__(self) -> None:
        init_app_db()

    def save(self, assignment: Assignment) -> str:
        sql = """
            INSERT INTO assignments (id, title, description, schema_sql, seed_sql, expected_queries_json)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                title = VALUES(title),
                description = VALUES(description),
                schema_sql = VALUES(schema_sql),
                seed_sql = VALUES(seed_sql),
                expected_queries_json = VALUES(expected_queries_json)
        """
        connection = connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    sql,
                    (
                        assignment.id,
                        assignment.title,
                        assignment.description,
                        assignment.helper_sql or assignment.schema_sql,
                        assignment.seed_sql,
                        json.dumps(
                            {
                                "helper_sql": assignment.helper_sql,
                                "tasks": [
                                    {"title": task.title, "expected_sql": task.expected_sql}
                                    for task in assignment.tasks
                                ],
                            },
                            ensure_ascii=False,
                        ),
                    ),
                )
            connection.commit()
        finally:
            connection.close()
        return assignment.id

    def load(self, assignment_id: str) -> Assignment:
        connection = connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT id, title, description, schema_sql, seed_sql, expected_queries_json "
                    "FROM assignments WHERE id = %s",
                    (assignment_id,),
                )
                row = cursor.fetchone()
        finally:
            connection.close()
        if not row:
            raise FileNotFoundError(f"Nie znaleziono zadania: {assignment_id}")
        return _assignment_from_row(row)

    def list_all(self) -> list[Assignment]:
        connection = connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT id, title, description, schema_sql, seed_sql, expected_queries_json "
                    "FROM assignments ORDER BY created_at DESC"
                )
                rows = cursor.fetchall()
        finally:
            connection.close()
        return [_assignment_from_row(row) for row in rows]

    def list_ids(self) -> list[str]:
        return [item.id for item in self.list_all()]

    def save_run(self, assignment_id: str, reports: list[StudentReport]) -> int:
        connection = connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO check_runs (assignment_id) VALUES (%s)",
                    (assignment_id,),
                )
                run_id = cursor.lastrowid
                for report in reports:
                    cursor.execute(
                        """
                        INSERT INTO answer_results (
                            run_id, student_name, query_index, filename, ok, verdict,
                            student_sql, student_sql_normalized, details, ocr_confidence, warnings_json
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            run_id,
                            report.student,
                            -1,
                            ", ".join(report.source_files),
                            0,
                            "ocr_bundle",
                            report.ocr_text,
                            "",
                            "",
                            None,
                            json.dumps([], ensure_ascii=False),
                        ),
                    )
                    for check in report.checks:
                        cursor.execute(
                            """
                            INSERT INTO answer_results (
                                run_id, student_name, query_index, filename, ok, verdict,
                                student_sql, student_sql_normalized, details, ocr_confidence, warnings_json
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            """,
                            (
                                run_id,
                                report.student,
                                check.query_index,
                                check.filename,
                                int(check.ok),
                                str(check.verdict),
                                check.student_sql_raw,
                                check.student_sql_normalized,
                                check.details,
                                check.ocr_confidence,
                                json.dumps(
                                {"warnings": check.warnings, "task_title": check.task_title},
                                ensure_ascii=False,
                            ),
                            ),
                        )
            connection.commit()
            return int(run_id)
        finally:
            connection.close()

    def load_latest_run(self, assignment_id: str) -> list[StudentReport] | None:
        connection = connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT id FROM check_runs WHERE assignment_id = %s ORDER BY id DESC LIMIT 1",
                    (assignment_id,),
                )
                run = cursor.fetchone()
                if not run:
                    return None
                cursor.execute(
                    """
                    SELECT student_name, query_index, filename, ok, verdict, student_sql,
                           student_sql_normalized, details, ocr_confidence, warnings_json
                    FROM answer_results
                    WHERE run_id = %s
                    ORDER BY student_name, query_index, id
                    """,
                    (run[0],),
                )
                rows = cursor.fetchall()
        finally:
            connection.close()

        grouped: dict[str, list[CheckResult]] = {}
        ocr_by_student: dict[str, str] = {}
        files_by_student: dict[str, list[str]] = {}
        for row in rows:
            student = row[0]
            query_index = int(row[1])
            if query_index < 0:
                ocr_by_student[student] = row[5] or ""
                files_by_student[student] = [part.strip() for part in (row[2] or "").split(",") if part.strip()]
                continue
            raw_warnings = json.loads(row[9] or "[]")
            if isinstance(raw_warnings, dict):
                warnings = list(raw_warnings.get("warnings") or [])
                task_title = str(raw_warnings.get("task_title") or "")
            else:
                warnings = list(raw_warnings)
                task_title = ""
            grouped.setdefault(student, []).append(
                CheckResult(
                    ok=bool(row[3]),
                    verdict=Verdict(row[4]),
                    source=InputSource.IMAGE if _looks_image(row[2]) else InputSource.TEXT,
                    student_sql_raw=row[5] or "",
                    student_sql_normalized=row[6] or "",
                    expected_sql_normalized="",
                    details=row[7] or "",
                    ocr_confidence=row[8],
                    warnings=warnings,
                    filename=row[2],
                    query_index=query_index,
                    task_title=task_title,
                )
            )
        reports: list[StudentReport] = []
        for name, items in grouped.items():
            reports.append(
                StudentReport(
                    student=name,
                    checks=items,
                    ocr_text=ocr_by_student.get(name, ""),
                    source_files=files_by_student.get(name, []),
                )
            )
        return reports


def _assignment_from_row(row: tuple) -> Assignment:
    payload = row[5]
    if isinstance(payload, str):
        payload = json.loads(payload)
    data: dict = {
        "id": row[0],
        "title": row[1],
        "description": row[2] or "",
        "schema_sql": row[3] or "",
        "seed_sql": row[4] or "",
        "helper_sql": row[3] or "",
    }
    if isinstance(payload, dict):
        data.update({key: value for key, value in payload.items() if key != "id"})
        if payload.get("script") and not payload.get("tasks"):
            data["expected_sql"] = payload["script"]
    elif isinstance(payload, list):
        data["expected_queries"] = payload
    return Assignment.from_dict(data)


def _looks_image(filename: str | None) -> bool:
    if not filename:
        return False
    return Path(filename).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp", ".gif"}
