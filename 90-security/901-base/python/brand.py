"""Bank name, icon, and account count from the shared ``90-security/bank.json``.

Every example in the series reads the same file. The icon path is relative to
``bank.json``. A missing file or a bad value falls back to the defaults below.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SERIES_DIR = Path(__file__).resolve().parents[2]
BRAND_FILE = SERIES_DIR / "bank.json"
DEFAULTS: dict[str, Any] = {
    "bankName": "ResilienceBank",
    "icon": "assets/bank-icon.svg",
    "accountCount": 1284310,
}
ICON_SUFFIXES = {".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico"}


def load_brand(path: Path = BRAND_FILE) -> dict[str, Any]:
    """Read the file on each call, so an edit shows up without a restart."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    if not isinstance(raw, dict):
        raw = {}

    brand = dict(DEFAULTS)
    for field in ("bankName", "icon"):
        value = raw.get(field)
        if isinstance(value, str) and value.strip():
            brand[field] = value.strip()
    count = raw.get("accountCount")
    if isinstance(count, int) and not isinstance(count, bool) and count >= 0:
        brand["accountCount"] = count
    return brand


def icon_file(path: Path = BRAND_FILE) -> Path | None:
    """Resolve the icon. Only image files beside or below ``bank.json`` are served."""
    root = path.resolve().parent
    candidate = (root / load_brand(path)["icon"]).resolve()
    if (
        candidate.is_relative_to(root)
        and candidate.suffix.lower() in ICON_SUFFIXES
        and candidate.is_file()
    ):
        return candidate
    return None
