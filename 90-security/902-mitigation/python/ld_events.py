"""Turn LaunchDarkly changes into LD rows in the feed, and into the flag tree.

The SDK reports that a flag changed, not who changed it or what it serves now.
So this file compares what the sample customers were served before and after.

Flag changes — subscribe to updates:
https://launchdarkly.com/docs/sdk/features/flag-changes
Flag prerequisites:
https://launchdarkly.com/docs/home/flags/prereqs
"""

from __future__ import annotations

import threading
from typing import Any, Callable

from change_log import describe, served
from ld_api import LDApiError
from ld_policy import PROGRESSIVE_SERVICE, TRANSFER_LIMIT_KEY, LaunchDarklyPolicy
from policy_engine import FLAG_KEYS, FLAG_SERVICES, OPERATIONS_KEY

# One change often arrives as several updates. Wait for them, then report once.
SETTLE_SECONDS = 0.4

# record(bold, summary, italic, severity)
Record = Callable[[str, str, str, str], None]
# note(text, source, number_of_flags) — the proof strip
Note = Callable[[str, str, int], None]


def _describe(seen: dict[str, Any]) -> str:
    if seen["percent"] is None:
        return seen["mode"]
    return f"normal for {seen['percent']}% of customers, {seen['mode']} for the rest"


class FlagWatcher:
    """Listens to the SDK, reports each change once, and remembers flag settings."""

    def __init__(
        self, client: Any | None, policy: LaunchDarklyPolicy, record: Record, note: Note
    ) -> None:
        self._client = client
        self._policy = policy
        self._record = record
        self._note = note
        self._lock = threading.Lock()
        self._changed: set[str] = set()
        self._timer: threading.Timer | None = None
        self._closed = False
        self._settings: dict[str, dict[str, Any]] = {}
        self._before = policy.observe()
        if client is None:
            return
        # LaunchDarkly: called for every flag whose result may have changed,
        # including flags that depend on the one somebody edited.
        client.flag_tracker.add_listener(self._on_flag_change)
        client.data_source_status_provider.add_listener(self._on_status)
        # Read the settings once. Nothing served has changed, so nothing is reported.
        self._schedule({*FLAG_KEYS.values(), OPERATIONS_KEY})

    def _on_flag_change(self, change: Any) -> None:
        self._schedule({change.key})

    def _on_status(self, status: Any) -> None:
        if self._closed:
            return
        connected = status.state.name == "VALID"
        self._record(
            "CONNECTED" if connected else f"CONNECTION {status.state.name}",
            "Flag changes stream to this app" if connected else "The last flag values stay in force",
            "LaunchDarkly SDK",
            "ok" if connected else "warn",
        )

    def _schedule(self, keys: set[str]) -> None:
        with self._lock:
            self._changed |= keys
            if self._timer is None and not self._closed:
                self._timer = threading.Timer(SETTLE_SECONDS, self.flush)
                self._timer.daemon = True
                self._timer.start()

    def flush(self) -> None:
        """Report what changed for customers, then re-read those flags' settings."""
        with self._lock:
            keys, self._changed = self._changed, set()
            self._timer = None
            before, after = self._before, self._policy.observe()
            self._before = after
            if self._closed:
                return
        if before["ready"] and after["ready"]:
            self._report(before, after)
        self._read_settings(keys)

    def _report(self, before: dict[str, Any], after: dict[str, Any]) -> None:
        if before["stopped"] != after["stopped"]:
            # One row, not seven. Every service moved because of this one flag.
            stopped = after["stopped"]
            self._record(
                OPERATIONS_KEY,
                "turned OFF. All six service flags serve emergency"
                if stopped
                else "turned ON. Service flags serve their own settings",
                self._source(OPERATIONS_KEY),
                "error" if stopped else "ok",
            )
            self._note(
                f"Emergency stop {'engaged' if stopped else 'released'}", self._source(OPERATIONS_KEY), 1
            )
        else:
            moved = []
            sources = set()
            for service in FLAG_SERVICES:
                old, new = before["services"][service], after["services"][service]
                if _describe(old) != _describe(new):
                    source = self._source(FLAG_KEYS[service], service)
                    self._record(
                        FLAG_KEYS[service],
                        f"now serves {_describe(new)}",
                        source,
                        "ok" if new["mode"] == "normal" else "audit",
                    )
                    sources.add(source)
                    moved.append(
                        (service, served(old["mode"], old["percent"]), served(new["mode"], new["percent"]))
                    )
            if moved:
                source = sources.pop() if len(sources) == 1 else "changed here and in LaunchDarkly"
                self._note(describe(moved), source, len(moved))
        if before["limits"] != after["limits"]:
            limits = after["limits"]
            self._record(
                TRANSFER_LIMIT_KEY,
                f"now ${limits['standard']:,.0f}, and ${limits['large']:,.0f} for large customers",
                self._source(TRANSFER_LIMIT_KEY),
                "audit",
            )
            self._note(
                f"Transfer limit → ${limits['standard']:,.0f}, large ${limits['large']:,.0f}",
                self._source(TRANSFER_LIMIT_KEY),
                1,
            )

    def _source(self, key: str, service: str | None = None) -> str:
        if self._policy.wrote_recently(key):
            return "changed by this app"
        if service == PROGRESSIVE_SERVICE and service in self._policy.rollouts():
            return "moved by the LaunchDarkly progressive rollout"
        return "changed in LaunchDarkly"

    # --- Flag tree ------------------------------------------------------------

    def _read_settings(self, keys: set[str]) -> None:
        """The SDK gives results. A flag's own setting needs the REST API."""
        for key in keys & {*FLAG_KEYS.values(), OPERATIONS_KEY}:
            try:
                self._settings[key] = self._policy.read_setting(key)
            except LDApiError:
                self._settings.pop(key, None)  # The tree says "unknown".

    def tree(self) -> dict[str, Any]:
        """The prerequisite flag, and each service flag's setting beside its result."""
        serving = self._policy.evaluate(None)
        children = []
        for service in FLAG_SERVICES:
            key = FLAG_KEYS[service]
            setting = self._settings.get(key)
            children.append(
                {
                    "service": service,
                    "key": key,
                    "setTo": setting["value"] if setting else None,
                    "linked": setting is None or OPERATIONS_KEY in setting["prerequisites"],
                    "serving": serving.service_modes[service],
                    "reason": serving.reasons[service],
                    "percent": serving.rollouts.get(service),
                }
            )
        return {"key": OPERATIONS_KEY, "on": not serving.emergency_stop, "children": children}

    def close(self) -> None:
        with self._lock:
            self._closed = True
            if self._timer:
                self._timer.cancel()
