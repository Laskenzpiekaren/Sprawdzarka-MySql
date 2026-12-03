from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pymysql
import sqlglot

from sprawdzarka.db import connect_server

DIALECT = "mysql"


class ExecutionError(RuntimeError):
    pass


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[list[Any]]


def _cell(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.isoformat(sep=" ", timespec="seconds")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="replace")
    return value


def _run_script(cursor, script: str) -> None:
    if not script or not script.strip():
        return
    expressions = sqlglot.parse(script, read=DIALECT)
    statements = [expression.sql(dialect=DIALECT) for expression in expressions if expression]
    if not statements:
        raise ExecutionError("Nie udało się sparsować schematu/danych zadania.")
    for statement in statements:
        cursor.execute(statement)


@dataclass
class MysqlSandbox:
    """Tymczasowa baza MySQL: schema + dane zadania, potem DROP."""

    schema_sql: str
    seed_sql: str = ""
    db_name: str = field(default_factory=lambda: f"chk_{uuid.uuid4().hex[:12]}")

    def __enter__(self) -> MysqlSandbox:
        if not self.db_name.startswith("chk_") or not self.db_name[4:].isalnum():
            raise ExecutionError("Nieprawidłowa nazwa piaskownicy.")
        self._connection = connect_server()
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    f"CREATE DATABASE `{self.db_name}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
                cursor.execute(f"USE `{self.db_name}`")
                _run_script(cursor, self.schema_sql)
                _run_script(cursor, self.seed_sql)
            self._connection.commit()
        except pymysql.Error as exc:
            self._connection.close()
            raise ExecutionError(f"Błąd schematu/danych zadania: {exc}") from exc
        return self

    def run(self, sql: str) -> QueryResult:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(f"USE `{self.db_name}`")
                cursor.execute(sql)
                if cursor.description is None:
                    raise ExecutionError("Kwerenda nie zwróciła wyniku (oczekiwano SELECT).")
                columns = [item[0] for item in cursor.description]
                rows = [[_cell(value) for value in row] for row in cursor.fetchall()]
            return QueryResult(columns=columns, rows=rows)
        except pymysql.Error as exc:
            raise ExecutionError(f"Błąd wykonania SQL: {exc}") from exc

    def __exit__(self, *exc: object) -> None:
        try:
            with self._connection.cursor() as cursor:
                cursor.execute(f"DROP DATABASE IF EXISTS `{self.db_name}`")
            self._connection.commit()
        except pymysql.Error:
            pass
        finally:
            self._connection.close()


def run_query(schema_sql: str, seed_sql: str, sql: str) -> QueryResult:
    with MysqlSandbox(schema_sql, seed_sql) as sandbox:
        return sandbox.run(sql)


def results_equal(expected: QueryResult, actual: QueryResult, *, order_matters: bool) -> bool:
    if len(expected.rows) != len(actual.rows):
        return False
    if order_matters:
        return expected.rows == actual.rows
    return sorted(map(_row_key, expected.rows)) == sorted(map(_row_key, actual.rows))


def _row_key(row: list[Any]) -> tuple[Any, ...]:
    return tuple(row)
