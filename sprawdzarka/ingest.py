from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from sprawdzarka.models import InputSource
from sprawdzarka.ocr import extract_sql_from_image

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp", ".gif"}
TEXT_SUFFIXES = {".sql", ".txt"}
SUPPORTED_SUFFIXES = IMAGE_SUFFIXES | TEXT_SUFFIXES


@dataclass
class IngestedSql:
    source: InputSource
    raw_sql: str
    ocr_confidence: float | None = None
    warnings: list[str] = field(default_factory=list)


def ingest(*, sql_text: str | None = None, image_path: str | Path | None = None) -> IngestedSql:
    """Jedno wejście: wklejony SQL albo zrzut ekranu."""
    if image_path:
        ocr = extract_sql_from_image(image_path)
        return IngestedSql(
            source=InputSource.IMAGE,
            raw_sql=ocr.text,
            ocr_confidence=ocr.confidence,
            warnings=ocr.warnings,
        )
    if sql_text is not None:
        return IngestedSql(source=InputSource.TEXT, raw_sql=sql_text)
    raise ValueError("Podaj sql_text albo image_path.")


def ingest_file(path: str | Path) -> IngestedSql:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in IMAGE_SUFFIXES:
        return ingest(image_path=path)
    if suffix in TEXT_SUFFIXES:
        return ingest(sql_text=path.read_text(encoding="utf-8", errors="replace"))
    raise ValueError(f"Nieobsługiwany plik: {path.name}")
