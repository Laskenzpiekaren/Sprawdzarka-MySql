from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

try:
    import pytesseract
except ImportError:  # pragma: no cover
    pytesseract = None

_ROOT = Path(__file__).resolve().parent.parent
_LOCAL_BIN = _ROOT / ".tools" / "usr" / "bin" / "tesseract"
_LOCAL_LIB = _ROOT / ".tools" / "usr" / "lib64"


def configure_tesseract() -> str | None:
    """Ustawia binarkę Tesseract (systemową albo wyciągniętą do .tools/)."""
    if pytesseract is None:
        return None
    if _LOCAL_BIN.exists():
        pytesseract.pytesseract.tesseract_cmd = str(_LOCAL_BIN)
        lib = str(_LOCAL_LIB)
        current = os.environ.get("LD_LIBRARY_PATH", "")
        if lib not in current.split(":"):
            os.environ["LD_LIBRARY_PATH"] = f"{lib}:{current}" if current else lib
        tessdata = Path("/usr/share/tesseract/tessdata")
        os.environ["TESSDATA_PREFIX"] = str(tessdata if tessdata.exists() else "/usr/share/tesseract")
        return str(_LOCAL_BIN)
    return pytesseract.pytesseract.tesseract_cmd


@dataclass
class OcrResult:
    text: str
    confidence: float | None
    warnings: list[str]


def preprocess_image(path: str | Path) -> Image.Image:
    """Przygotowanie zrzutu: orientacja, szarość, lekkie powiększenie drobnego tekstu."""
    image = Image.open(path)
    image = ImageOps.exif_transpose(image)
    image = image.convert("L")
    longest = max(image.size)
    if longest < 1600:
        scale = 1600 / longest
        image = image.resize(
            (int(image.width * scale), int(image.height * scale)),
            Image.Resampling.LANCZOS,
        )
    return image


def extract_sql_from_image(path: str | Path, lang: str = "eng") -> OcrResult:
    """OCR Tesseract — surowy tekst SQL ze zrzutu ekranu."""
    warnings: list[str] = []
    if pytesseract is None:
        raise RuntimeError("Brak pakietu pytesseract. Zainstaluj: pip install pytesseract")

    configure_tesseract()
    image = preprocess_image(path)
    config = "--oem 3 --psm 6"

    try:
        data = pytesseract.image_to_data(
            image, lang=lang, config=config, output_type=pytesseract.Output.DICT
        )
        text = pytesseract.image_to_string(image, lang=lang, config=config)
    except pytesseract.TesseractNotFoundError as exc:
        raise RuntimeError(
            "Nie znaleziono binarki tesseract. Zainstaluj: sudo dnf install tesseract"
        ) from exc

    confidences = [int(c) for c in data.get("conf", []) if str(c).lstrip("-").isdigit() and int(c) >= 0]
    confidence = sum(confidences) / len(confidences) if confidences else None

    cleaned = _cleanup_ocr_sql(text)
    if not cleaned.strip():
        warnings.append("OCR nie rozpoznał żadnego tekstu.")
    elif confidence is not None and confidence < 60:
        warnings.append(f"Niska pewność OCR ({confidence:.0f}%). Warto sprawdzić ręcznie.")

    return OcrResult(text=cleaned, confidence=confidence, warnings=warnings)


def _cleanup_ocr_sql(text: str) -> str:
    """Lekka korekta typowych pomyłek OCR, bez zmiany semantyki kwerendy."""
    text = text.replace("\u00a0", " ").replace("“", '"').replace("”", '"').replace("’", "'")
    text = text.replace("|", "I")
    lines = [line.rstrip() for line in text.splitlines()]
    text = "\n".join(lines).strip()
    # Tesseract bywa myli samotne `);` z `Me` na końcu CREATE TABLE.
    if re.search(r"\bCREATE\s+TABLE\b", text, re.I) and re.search(r"\nMe\s*$", text):
        text = re.sub(r"\nMe\s*$", "\n);", text)
    return text
