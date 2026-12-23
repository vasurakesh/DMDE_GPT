import re
from dataclasses import dataclass, field
from pathlib import Path

ASSET_NAME = re.compile(r"[0-9a-f-]{36}")


def rgb(value, fallback: str | None = None) -> str | None:
    """RRGGBB from a CSS colour such as #0f766e, #abc or rgb(1, 2, 3)."""
    text = str(value or "").strip().lower()
    if match := re.fullmatch(r"#?([0-9a-f]{6})(?:[0-9a-f]{2})?", text):
        return match[1].upper()
    if match := re.fullmatch(r"#?([0-9a-f])([0-9a-f])([0-9a-f])", text):
        return "".join(c * 2 for c in match.groups()).upper()
    if match := re.match(r"rgba?\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)", text):
        return "".join(f"{min(255, int(c)):02X}" for c in match.groups())
    return fallback


def asset(folder: Path, name) -> Path | None:
    """The picture that a content names, if it is there. The name cannot lead out of the folder."""
    if not ASSET_NAME.fullmatch(str(name or "")):
        return None
    path = folder / str(name)
    return path if path.is_file() else None


def number(value, fallback: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback


def clean(text) -> str:
    """Characters that XML cannot hold would make the whole file unreadable."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "", str(text or ""))


@dataclass
class Pictures:
    """Saves pictures found in a file under names that the content then uses."""

    folder: Path
    saved: dict[str, str] = field(default_factory=dict)

    def add(self, blob: bytes) -> str | None:
        import hashlib
        import io

        from PIL import Image

        key = hashlib.sha256(blob).hexdigest()
        if key not in self.saved:
            try:
                with Image.open(io.BytesIO(blob)) as image:
                    image.load()
                    kept = image if image.mode in {"RGB", "RGBA", "L"} else image.convert("RGBA")
                    kept.thumbnail((2400, 2400))
                    # Written again, so that nothing hidden in the original file comes along.
                    name = f"import-{len(self.saved) + 1}"
                    kept.save(self.folder / name, "PNG")
            except Exception:  # Drawings in formats of Windows cannot be shown in a browser.
                return None
            self.saved[key] = name
        return self.saved[key]
