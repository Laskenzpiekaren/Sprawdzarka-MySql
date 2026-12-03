from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = [
    "/usr/share/fonts/adwaita-mono-fonts/AdwaitaMono-Regular.ttf",
    "/usr/share/fonts/dejavu-sans-mono-fonts/DejaVuSansMono.ttf",
    "/usr/share/fonts/liberation-mono/LiberationMono-Regular.ttf",
]


def render_sql_screenshot(sql: str, dest: str | Path, *, font_size: int = 26) -> Path:
    """Rysuje zrzut jak z edytora: jasne tło, czarny tekst SQL."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    font = ImageFont.truetype(_font_path(), font_size)
    lines = sql.replace("\r\n", "\n").split("\n") or [""]
    if lines[-1].strip():
        lines.append("")
    padding = 40
    line_h = font_size + 14
    width = max(int(font.getlength(line) if hasattr(font, "getlength") else len(line) * font_size * 0.6) for line in lines)
    width = max(width, 640) + padding * 2
    height = padding * 2 + line_h * len(lines)
    image = Image.new("RGB", (width, height), "#f7f3ea")
    draw = ImageDraw.Draw(image)
    y = padding
    for line in lines:
        draw.text((padding, y), line, fill="#1f1b16", font=font)
        y += line_h
    image.save(dest)
    return dest


def _font_path() -> str:
    for candidate in FONT_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    raise FileNotFoundError("Brak czcionki monospace do zrzutów.")
