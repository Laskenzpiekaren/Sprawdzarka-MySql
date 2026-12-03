from __future__ import annotations

import pymysql
from pymysql.connections import Connection

from sprawdzarka.config import MysqlConfig, mysql_config

APP_SCHEMA = """
CREATE TABLE IF NOT EXISTS assignments (
    id VARCHAR(64) PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    description TEXT,
    schema_sql LONGTEXT NOT NULL,
    seed_sql LONGTEXT,
    expected_queries_json JSON NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS check_runs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    assignment_id VARCHAR(64) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX (assignment_id),
    FOREIGN KEY (assignment_id) REFERENCES assignments(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS answer_results (
    id INT AUTO_INCREMENT PRIMARY KEY,
    run_id INT NOT NULL,
    student_name VARCHAR(255) NOT NULL,
    query_index INT NOT NULL,
    filename VARCHAR(255),
    ok TINYINT NOT NULL,
    verdict VARCHAR(64) NOT NULL,
    student_sql LONGTEXT,
    student_sql_normalized TEXT,
    details TEXT,
    ocr_confidence FLOAT,
    warnings_json JSON,
    INDEX (run_id, student_name),
    FOREIGN KEY (run_id) REFERENCES check_runs(id) ON DELETE CASCADE
);
"""


def connect(cfg: MysqlConfig | None = None, *, database: str | None = None) -> Connection:
    cfg = cfg or mysql_config()
    return pymysql.connect(
        host=cfg.host,
        port=cfg.port,
        user=cfg.user,
        password=cfg.password,
        database=cfg.database if database is None else database,
        charset="utf8mb4",
        autocommit=False,
        connect_timeout=5,
    )


def connect_server(cfg: MysqlConfig | None = None) -> Connection:
    """Połączenie bez wybranej bazy — do CREATE DATABASE piaskownicy."""
    cfg = cfg or mysql_config()
    return pymysql.connect(
        host=cfg.host,
        port=cfg.port,
        user=cfg.user,
        password=cfg.password,
        charset="utf8mb4",
        autocommit=False,
        connect_timeout=5,
    )


def ping(cfg: MysqlConfig | None = None) -> str | None:
    """None gdy MySQL działa, w przeciwnym razie komunikat błędu."""
    try:
        connection = connect(cfg)
        connection.close()
        return None
    except pymysql.Error as exc:
        return str(exc)


def init_app_db(cfg: MysqlConfig | None = None) -> None:
    cfg = cfg or mysql_config()
    server = connect_server(cfg)
    try:
        with server.cursor() as cursor:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{cfg.database}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        server.commit()
    finally:
        server.close()

    connection = connect(cfg)
    try:
        with connection.cursor() as cursor:
            for statement in [chunk.strip() for chunk in APP_SCHEMA.split(";") if chunk.strip()]:
                cursor.execute(statement)
        connection.commit()
    finally:
        connection.close()
