from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANSWERS_DIR = Path(os.environ.get("ODPOWIEDZI_DIR", ROOT / "data" / "odpowiedzi"))


@dataclass(frozen=True)
class MysqlConfig:
    host: str = os.environ.get("MYSQL_HOST", "127.0.0.1")
    port: int = int(os.environ.get("MYSQL_PORT", "3306"))
    user: str = os.environ.get("MYSQL_USER", "root")
    password: str = os.environ.get("MYSQL_PASSWORD", "sprawdzarka")
    database: str = os.environ.get("MYSQL_DATABASE", "sprawdzarka")


def mysql_config() -> MysqlConfig:
    return MysqlConfig()
