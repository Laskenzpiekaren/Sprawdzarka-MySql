from __future__ import annotations

from pathlib import Path

from sprawdzarka.compare import (
    content_words,
    punctuation_issues,
    similarity,
    split_statements,
    token_keys,
    tokens_equal,
)
from sprawdzarka.ingest import ingest
from sprawdzarka.models import Assignment, CheckResult, InputSource, Task, Verdict
from sprawdzarka.normalize import collapse_whitespace, strip_comments

_MATCH_THRESHOLD = 0.52


def check_assignment(
    assignment: Assignment,
    *,
    sql_text: str | None = None,
    image_path: str | Path | None = None,
) -> CheckResult:
    """Jedna odpowiedź (tekst lub jeden obraz) vs cały wzorzec — zwraca zbiorczy werdykt."""
    report = check_student_sql(assignment, sql_text=sql_text, image_path=image_path)
    if not report:
        return CheckResult(
            ok=False,
            verdict=Verdict.OCR_EMPTY,
            source=InputSource.IMAGE if image_path else InputSource.TEXT,
            student_sql_raw="",
            student_sql_normalized="",
            expected_sql_normalized=collapse_whitespace(assignment.expected_sql),
            details="Brak SQL do sprawdzenia.",
        )
    failed = [item for item in report if not item.ok]
    if not failed:
        return report[0] if len(report) == 1 else CheckResult(
            ok=True,
            verdict=Verdict.MATCH_NORMALIZED,
            source=report[0].source,
            student_sql_raw="\n\n".join(item.student_sql_raw for item in report if item.student_sql_raw),
            student_sql_normalized="",
            expected_sql_normalized="",
            details=f"Zgodne: {len(report)}/{len(report)} zdań SQL.",
            warnings=report[0].warnings,
            filename=report[0].filename,
        )
    worst = failed[0]
    worst.details = f"{sum(1 for item in report if item.ok)}/{len(report)} OK. " + worst.details
    return worst


def check_student_sql(
    assignment: Assignment,
    *,
    sql_text: str | None = None,
    image_path: str | Path | None = None,
    filename: str | None = None,
    extra_warnings: list[str] | None = None,
    ocr_confidence: float | None = None,
) -> list[CheckResult]:
    try:
        ingested = ingest(sql_text=sql_text, image_path=image_path)
    except RuntimeError as exc:
        return [
            CheckResult(
                ok=False,
                verdict=Verdict.OCR_ERROR,
                source=InputSource.IMAGE if image_path else InputSource.TEXT,
                student_sql_raw="",
                student_sql_normalized="",
                expected_sql_normalized="",
                details=str(exc),
                filename=filename,
            )
        ]
    warnings = list(ingested.warnings)
    if extra_warnings:
        warnings.extend(extra_warnings)
    confidence = ocr_confidence if ocr_confidence is not None else ingested.ocr_confidence
    return check_tasks(
        assignment,
        ingested.raw_sql,
        source=ingested.source,
        filename=filename,
        warnings=warnings,
        ocr_confidence=confidence,
    )


def tasks_from_sql(sql: str, titles: list[str] | None = None) -> list[Task]:
    """Rozbija skrypt na osobne zadania — po jednym na zdanie SQL."""
    statements = split_statements(sql)
    tasks: list[Task] = []
    for index, statement in enumerate(statements, start=1):
        label = ""
        if titles and index - 1 < len(titles):
            label = titles[index - 1].strip()
        tasks.append(Task(title=label or f"Zadanie {index}", expected_sql=statement))
    return tasks


def helper_sql_from_script(sql: str) -> str:
    """CREATE/INSERT z początku skryptu — materiał pomocniczy, nie osobna ocena."""
    parts: list[str] = []
    for statement in split_statements(sql):
        if _is_query(statement):
            break
        parts.append(statement)
    return "\n\n".join(parts)


def check_tasks(
    assignment: Assignment,
    student_sql: str,
    *,
    source: InputSource = InputSource.TEXT,
    filename: str | None = None,
    warnings: list[str] | None = None,
    ocr_confidence: float | None = None,
) -> list[CheckResult]:
    """Sprawdza każde zadanie osobno; zdania ucznia są rozdzielane między zadania (kolejność nieważna)."""
    tasks = assignment.tasks or [Task(title="Wzorzec", expected_sql=assignment.expected_sql)]
    expected_sql = "\n\n".join(task.expected_sql.strip() for task in tasks if task.expected_sql.strip())
    inner = compare_scripts(
        expected_sql,
        student_sql,
        source=source,
        filename=filename,
        warnings=warnings,
        ocr_confidence=ocr_confidence,
    )
    owners: list[int] = []
    for index, task in enumerate(tasks):
        owners.extend([index] * len(split_statements(task.expected_sql)))
    by_task: list[list[CheckResult]] = [[] for _ in tasks]
    for item in inner:
        if item.verdict == Verdict.EXTRA:
            continue
        if 0 <= item.query_index < len(owners):
            by_task[owners[item.query_index]].append(item)
    return [
        _summarize_task(
            index,
            task,
            by_task[index],
            source=source,
            filename=filename,
            warnings=list(warnings or []),
            ocr_confidence=ocr_confidence,
        )
        for index, task in enumerate(tasks)
    ]


def _summarize_task(
    index: int,
    task: Task,
    inner: list[CheckResult],
    *,
    source: InputSource,
    filename: str | None,
    warnings: list[str],
    ocr_confidence: float | None,
) -> CheckResult:
    expected_norm = collapse_whitespace(task.expected_sql)
    student_raw = "\n\n".join(item.student_sql_raw for item in inner if item.student_sql_raw)
    if not inner:
        return CheckResult(
            ok=False,
            verdict=Verdict.MISSING,
            source=source,
            student_sql_raw="",
            student_sql_normalized="",
            expected_sql_normalized=expected_norm,
            details="Brak odpowiedzi do tego zadania.",
            ocr_confidence=ocr_confidence,
            warnings=warnings,
            filename=filename,
            query_index=index,
            task_title=task.title,
        )
    fails = [item for item in inner if not item.ok]
    if not fails:
        details = "Zadanie OK (treść zgodna, entery/spacje ignorowane)."
        return CheckResult(
            ok=True,
            verdict=Verdict.MATCH_NORMALIZED,
            source=source,
            student_sql_raw=student_raw,
            student_sql_normalized=collapse_whitespace(student_raw),
            expected_sql_normalized=expected_norm,
            details=details,
            ocr_confidence=ocr_confidence,
            warnings=warnings,
            filename=filename,
            query_index=index,
            task_title=task.title,
        )
    if all(item.verdict == Verdict.MISSING for item in inner):
        verdict = Verdict.MISSING
        details = "Brak tego zadania w zrzutach / tekście ucznia."
    elif any(item.verdict == Verdict.PUNCTUATION for item in fails):
        verdict = Verdict.PUNCTUATION
        details = " ".join(item.details for item in fails)
    elif any(item.verdict == Verdict.OCR_EMPTY for item in inner):
        verdict = Verdict.OCR_EMPTY
        details = "OCR nie wyciągnął SQL do tego zadania."
    else:
        verdict = fails[0].verdict if fails[0].verdict != Verdict.MISSING else Verdict.FAIL
        details = " ".join(item.details for item in fails)
    return CheckResult(
        ok=False,
        verdict=verdict,
        source=source,
        student_sql_raw=student_raw,
        student_sql_normalized=collapse_whitespace(student_raw),
        expected_sql_normalized=expected_norm,
        details=details,
        ocr_confidence=ocr_confidence,
        warnings=warnings,
        filename=filename,
        query_index=index,
        task_title=task.title,
    )


def compare_scripts(
    expected_sql: str,
    student_sql: str,
    *,
    source: InputSource = InputSource.TEXT,
    filename: str | None = None,
    warnings: list[str] | None = None,
    ocr_confidence: float | None = None,
) -> list[CheckResult]:
    """Porównuje wzorzec z OCR/tekstem ucznia: kolejność zdań nieważna, średniki i przecinki ważne."""
    expected = split_statements(expected_sql)
    student = split_statements(student_sql)
    warning_list = list(warnings or [])
    if not collapse_whitespace(strip_comments(student_sql)):
        return [
            CheckResult(
                ok=False,
                verdict=Verdict.OCR_EMPTY if source is InputSource.IMAGE else Verdict.PARSE_ERROR,
                source=source,
                student_sql_raw=student_sql,
                student_sql_normalized="",
                expected_sql_normalized="",
                details="OCR / plik nie zawiera SQL.",
                ocr_confidence=ocr_confidence,
                warnings=warning_list,
                filename=filename,
            )
        ]

    used: set[int] = set()
    assigned: list[tuple[int, str] | None] = [None] * len(expected)

    for index, expected_stmt in enumerate(expected):
        for j, candidate in enumerate(student):
            if j in used:
                continue
            if tokens_equal(expected_stmt, candidate):
                assigned[index] = (j, "exact")
                used.add(j)
                break

    for index, expected_stmt in enumerate(expected):
        if assigned[index] is not None:
            continue
        for j, candidate in enumerate(student):
            if j in used:
                continue
            if content_words(expected_stmt) == content_words(candidate):
                assigned[index] = (j, "punct")
                used.add(j)
                break

    for index, expected_stmt in enumerate(expected):
        if assigned[index] is not None:
            continue
        merged = _merged_semicolon_miss(expected, index, student, used)
        if merged is None:
            continue
        student_stmt, taken = merged
        taken_j = next(iter(taken))
        assigned[index] = (taken_j, "merge")
        used.update(taken)
        if index + 1 < len(expected) and assigned[index + 1] is None:
            assigned[index + 1] = (taken_j, "merge")

    for index, expected_stmt in enumerate(expected):
        if assigned[index] is not None:
            continue
        match_j = _best_unused(expected_stmt, student, used)
        if match_j is not None:
            assigned[index] = (match_j, "fuzzy")
            used.add(match_j)

    results: list[CheckResult] = []
    for index, expected_stmt in enumerate(expected):
        pair = assigned[index]
        if pair is None:
            results.append(
                _result(
                    False,
                    Verdict.MISSING,
                    source,
                    "",
                    expected_stmt,
                    "Brak tego zdania SQL w odpowiedziach ucznia (żaden screen go nie zawiera).",
                    filename,
                    index,
                    warning_list,
                    ocr_confidence,
                )
            )
            continue
        student_j, kind = pair
        student_stmt = student[student_j]
        if kind == "exact":
            results.append(
                _result(
                    True,
                    Verdict.MATCH_NORMALIZED,
                    source,
                    student_stmt,
                    expected_stmt,
                    "Zgodne (entery/spacje ignorowane, treść i interpunkcja takie same).",
                    filename,
                    index,
                    warning_list,
                    ocr_confidence,
                )
            )
            continue
        if kind == "merge":
            results.append(
                _result(
                    False,
                    Verdict.PUNCTUATION,
                    source,
                    student_stmt,
                    expected_stmt,
                    "Brak średnika między kwerendami — dwa zdania skleiły się w jedno.",
                    filename,
                    index,
                    warning_list,
                    ocr_confidence,
                )
            )
            continue
        punct = punctuation_issues(expected_stmt, student_stmt)
        if kind == "punct" and punct:
            results.append(
                _result(
                    False,
                    Verdict.PUNCTUATION,
                    source,
                    student_stmt,
                    expected_stmt,
                    "Błąd interpunkcji: " + ", ".join(punct) + ".",
                    filename,
                    index,
                    warning_list,
                    ocr_confidence,
                )
            )
            continue
        extra = f" ({', '.join(punct)})" if punct else ""
        results.append(
            _result(
                False,
                Verdict.FAIL,
                source,
                student_stmt,
                expected_stmt,
                "Treść SQL różni się od wzorca." + extra,
                filename,
                index,
                warning_list,
                ocr_confidence,
            )
        )

    for extra_index, leftover in enumerate(student):
        if extra_index in used:
            continue
        results.append(
            _result(
                False,
                Verdict.EXTRA,
                source,
                leftover,
                "",
                "Dodatkowe zdanie SQL, którego nie ma we wzorcu.",
                filename,
                len(expected),
                warning_list,
                ocr_confidence,
            )
        )
    return results


def _best_unused(expected_stmt: str, student: list[str], used: set[int]) -> int | None:
    best_j: int | None = None
    best_score = -1.0
    expected_keys = token_keys(expected_stmt)
    for index, candidate in enumerate(student):
        if index in used:
            continue
        if token_keys(candidate) == expected_keys:
            return index
        score = similarity(expected_stmt, candidate)
        if score > best_score:
            best_score = score
            best_j = index
    if best_j is None or best_score < _MATCH_THRESHOLD:
        return None
    return best_j


def _merged_semicolon_miss(
    expected: list[str],
    index: int,
    student: list[str],
    used: set[int],
) -> tuple[str, set[int]] | None:
    """Uczeń skleił dwa kolejne zdania wzorca, bo nie postawił średnika."""
    if index + 1 >= len(expected):
        return None
    left = expected[index].rstrip().rstrip(";")
    right = expected[index + 1]
    merged = f"{left} {right}"
    for j, candidate in enumerate(student):
        if j in used:
            continue
        if similarity(merged, candidate) >= 0.72:
            return candidate, {j}
    return None


def verify_execution(assignment: Assignment, checks: list[CheckResult]) -> list[CheckResult]:
    """Na bazie schematu (helper + CREATE/INSERT z zadań) odpala SELECT-y i porównuje z referencją."""
    from sprawdzarka.executor import ExecutionError, MysqlSandbox, results_equal

    schema_sql = assignment.helper_sql.strip()
    if not schema_sql:
        schema_sql = "\n\n".join(task.expected_sql for task in assignment.tasks)
    statements = split_statements(schema_sql)
    ddl = [item for item in statements if not _is_query(item)]
    schema = "\n".join(item for item in ddl if _starts_with(item, "create"))
    seed = "\n".join(item for item in ddl if not _starts_with(item, "create"))
    if not schema.strip():
        return checks
    try:
        sandbox = MysqlSandbox(schema, seed)
        sandbox.__enter__()
    except Exception as exc:  # pymysql / ExecutionError
        for check in checks:
            check.warnings.append(f"Pominięto wykonanie na MySQL: {exc}")
        return checks
    try:
        for check in checks:
            if check.verdict in {Verdict.MISSING, Verdict.EXTRA, Verdict.OCR_EMPTY, Verdict.OCR_ERROR}:
                continue
            task = (
                assignment.tasks[check.query_index]
                if 0 <= check.query_index < len(assignment.tasks)
                else None
            )
            expected_queries = [
                item for item in split_statements(task.expected_sql if task else "") if _is_query(item)
            ]
            student_queries = [item for item in split_statements(check.student_sql_raw) if _is_query(item)]
            if not expected_queries or not student_queries:
                continue
            order_matters = any("order by" in item.casefold() for item in expected_queries)
            try:
                expected_result = sandbox.run(expected_queries[0])
                actual_result = sandbox.run(student_queries[0])
            except ExecutionError as exc:
                check.warnings.append(f"MySQL: {exc}")
                if check.ok:
                    check.ok = False
                    check.verdict = Verdict.EXEC_ERROR
                    check.details = f"Tekst zgodny, ale kwerenda nie wykonała się: {exc}"
                continue
            same = results_equal(expected_result, actual_result, order_matters=order_matters)
            if same:
                check.details = check.details.rstrip(".") + ". Wynik na MySQL zgodny z referencją."
                if not check.ok:
                    check.ok = True
                    check.verdict = Verdict.MATCH_RESULT
                    check.details = "Inna treść SQL, ale ten sam wynik co wzorzec na MySQL."
            else:
                check.ok = False
                check.verdict = Verdict.FAIL
                check.details = check.details.rstrip(".") + ". Wynik na MySQL różni się od wzorca."
    finally:
        sandbox.__exit__(None, None, None)
    return checks


def _starts_with(sql: str, keyword: str) -> bool:
    return collapse_whitespace(strip_comments(sql)).casefold().startswith(keyword)


def _is_query(sql: str) -> bool:
    head = collapse_whitespace(strip_comments(sql)).casefold()
    return head.startswith(("select ", "with ", "(")) or " union " in head


def _result(
    ok: bool,
    verdict: Verdict,
    source: InputSource,
    student_sql: str,
    expected_sql: str,
    details: str,
    filename: str | None,
    query_index: int,
    warnings: list[str],
    ocr_confidence: float | None,
) -> CheckResult:
    return CheckResult(
        ok=ok,
        verdict=verdict,
        source=source,
        student_sql_raw=student_sql,
        student_sql_normalized=collapse_whitespace(student_sql),
        expected_sql_normalized=collapse_whitespace(expected_sql),
        details=details,
        ocr_confidence=ocr_confidence,
        warnings=list(warnings),
        filename=filename,
        query_index=query_index,
    )
