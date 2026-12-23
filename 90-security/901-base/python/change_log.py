"""What the proof strip shows: flag changes, redeploys, and how long the app ran.

The point of the strip: a flag changes a running service. The redeploy count
stays at 0 until the logger is patched, and the start time never moves.
"""

from __future__ import annotations

import threading
import time
from typing import Any


def served(mode: str, percent: int | None) -> str:
    """What customers get from one flag, in a few words."""
    return mode if percent is None else f"normal for {percent}%"


def describe(changes: list[tuple[str, str, str]]) -> str:
    """One line for flags that moved together. Each change is (service, old, new)."""
    names = ", ".join(service for service, _, _ in changes)
    old = {before for _, before, _ in changes}
    new = {after for _, _, after in changes}
    if len(new) > 1:
        shares = [int(after[len("normal for "):-1]) for after in new if after.endswith("%")]
        if len(shares) == len(new):
            return f"{names} → normal for {min(shares)}–{max(shares)}%"
        return f"{names} changed"
    if len(old) == 1 and "%" not in "".join(old | new):
        return f"{names} {old.pop()} → {new.pop()}"
    return f"{names} → {new.pop()}"


class ChangeLog:
    """Counts flag changes since the app started, or since the last incident began."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._started_at = time.time()
        self._count = 0
        self._last: dict[str, Any] | None = None

    def note(self, text: str, source: str, count: int = 1) -> None:
        with self._lock:
            self._count += count
            self._last = {"text": text, "source": source, "ts": time.time()}

    def restart(self) -> None:
        """A new incident counts from zero. The start time stays."""
        with self._lock:
            self._count = 0
            self._last = None

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {"flagChanges": self._count, "last": self._last, "startedAt": self._started_at}
