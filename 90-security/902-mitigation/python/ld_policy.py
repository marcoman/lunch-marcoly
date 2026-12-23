"""The 901 policy seam, answered by LaunchDarkly.

This is the file to read in 902. ``evaluate_flag`` and
``_evaluate_transfer_limit`` ask the SDK about one customer. The rest of the
bank is the same code as 901-base.

Feature flags — string variations, contexts, evaluation reasons:
https://launchdarkly.com/docs/sdk/features/evaluating
https://launchdarkly.com/docs/sdk/features/evaluation-reasons
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import time
from typing import Any, Callable, Iterable

from ldclient import Context

from ld_api import CONTEXT_KIND, LaunchDarklyAPI, LDApiError
from policy_engine import (
    FLAG_KEYS,
    FLAG_SERVICES,
    MODE_RANK,
    OPERATIONS_KEY,
    VARIATIONS,
    PolicyEngine,
)

TRANSFER_LIMIT_KEY = "transfer-approval-limit"

# Fallback values. The SDK serves these only when it has no flag data at all,
# so they are deliberately cautious.
FALLBACK_MODE = "degraded"
FALLBACK_LIMIT = 500.0

# LaunchDarkly runs the recovery of this service as a progressive rollout.
PROGRESSIVE_SERVICE = "XFER"

# How long to trust our own write before the SDK stream confirms it.
PENDING_SECONDS = 5.0


def build_context(customer: dict[str, Any]) -> Context:
    """Turn one simulated customer into a LaunchDarkly context.

    Contexts — kind ``customer``. The ``large-customers`` segment matches ``tier``.
    https://launchdarkly.com/docs/home/flags/contexts
    """
    return (
        Context.builder(customer["key"])
        .kind(CONTEXT_KIND)
        .name(customer["name"])
        .set("tier", customer["tier"])
        .set("balanceBucket", customer["balanceBucket"])
        .set("accountBalance", customer["accountBalance"])
        .build()
    )


class LaunchDarklyPolicy(PolicyEngine):
    """Reads flags through the SDK and changes them through the REST API."""

    def __init__(
        self,
        client: Any | None,
        api: LaunchDarklyAPI,
        customers: list[dict[str, Any]],
    ) -> None:
        super().__init__()
        self._client = client
        self._api = api
        self._contexts = {c["key"]: build_context(c) for c in customers}
        self._standard = next(c["key"] for c in customers if c["tier"] == "standard")
        self._large = next(c["key"] for c in customers if c["tier"] == "large")
        self._observed: dict[str, Any] | None = None
        self._floors: dict[str, str] = {}
        self._bases: dict[str, str] = {}
        self._pending: dict[str, tuple[str, float]] = {}
        self._written: dict[str, float] = {}
        self._local_stop = False
        self.last_problem: str | None = None
        self.on_problem: Callable[[str], None] = lambda problem: None
        if client is not None:
            # A flag change streams in. Measure the dashboard again next time.
            client.flag_tracker.add_listener(self._forget)

    # --- Reading: the LaunchDarkly insertion points ---------------------------

    def _ready(self) -> bool:
        return self._client is not None and self._client.is_initialized()

    def evaluate_flag(self, service: str, customer: dict[str, Any] | None) -> tuple[str, str]:
        """Which mode does this customer get for this service?

        LaunchDarkly: string variation with its evaluation reason. An unmet
        prerequisite (``bank-operations-enabled`` is off) serves ``emergency``.
        """
        if self._local_stop:
            return "emergency", "LOCAL_EMERGENCY_STOP"
        if customer is None:
            seen = self._observe()["services"][service]
            return seen["mode"], seen["reason"]
        if not self._ready():
            return FALLBACK_MODE, "CLIENT_NOT_READY"
        detail = self._client.variation_detail(
            FLAG_KEYS[service], self._contexts[customer["key"]], FALLBACK_MODE
        )
        return detail.value, (detail.reason or {}).get("kind", "UNKNOWN")

    def _evaluate_transfer_limit(self, customer: dict[str, Any] | None) -> float:
        """At what amount does a degraded transfer need approval?

        LaunchDarkly: number variation. The ``large-customers`` segment gets a
        lower limit. https://launchdarkly.com/docs/home/segments
        """
        if customer is None:
            return self._observe()["limits"]["standard"]
        if not self._ready():
            return FALLBACK_LIMIT
        context = self._contexts[customer["key"]]
        return float(self._client.variation(TRANSFER_LIMIT_KEY, context, FALLBACK_LIMIT))

    # --- Measuring for the dashboard -----------------------------------------

    def _forget(self, _change: Any = None) -> None:
        with self._lock:
            self._observed = None

    def observe(self) -> dict[str, Any]:
        """What the sample customers are served right now."""
        return self._observe()

    def read_setting(self, flag_key: str) -> dict[str, Any]:
        return self._api.read_setting(flag_key)

    def wrote_recently(self, flag_key: str) -> bool:
        """True if this app made the last change. Used only to label the feed."""
        return time.monotonic() - self._written.get(flag_key, -PENDING_SECONDS) < PENDING_SECONDS

    def _observe(self) -> dict[str, Any]:
        """Ask the SDK about every sample customer, and summarize.

        ``all_flags_state`` evaluates in memory and sends no analytics events,
        so the dashboard does not inflate the flag's evaluation counts.
        """
        with self._lock:
            if self._observed is not None:
                return self._observed
            if not self._ready():
                return self._unavailable()

            states = {key: self._client.all_flags_state(ctx, with_reasons=True)
                      for key, ctx in self._contexts.items()}
            first = next(iter(states.values()))
            services = {}
            for svc in FLAG_SERVICES:
                key = FLAG_KEYS[svc]
                strictest, reason, normal = "normal", "", 0
                for state in states.values():
                    mode = state.get_flag_value(key)
                    if mode not in MODE_RANK:
                        mode = FALLBACK_MODE
                    normal += mode == "normal"
                    if not reason or MODE_RANK[mode] > MODE_RANK[strictest]:
                        strictest = mode
                        reason = (state.get_flag_reason(key) or {}).get("kind", "FLAG_NOT_FOUND")
                partial = 0 < normal < len(states)
                services[svc] = {
                    "mode": strictest,
                    "reason": reason,
                    "percent": round(100 * normal / len(states)) if partial else None,
                }

            def limit(key: str) -> float:
                value = states[key].get_flag_value(TRANSFER_LIMIT_KEY)
                return FALLBACK_LIMIT if value is None else float(value)

            wanted = (*FLAG_KEYS.values(), OPERATIONS_KEY, TRANSFER_LIMIT_KEY)
            self._observed = {
                "ready": True,
                "services": services,
                "stopped": first.get_flag_value(OPERATIONS_KEY) is False,
                "limits": {"standard": limit(self._standard), "large": limit(self._large)},
                "missing": [key for key in wanted if first.get_flag_value(key) is None],
            }
            return self._observed

    @staticmethod
    def _unavailable() -> dict[str, Any]:
        unknown = {"mode": FALLBACK_MODE, "reason": "CLIENT_NOT_READY", "percent": None}
        return {
            "ready": False,
            "services": {svc: dict(unknown) for svc in FLAG_SERVICES},
            "stopped": False,
            "limits": {"standard": FALLBACK_LIMIT, "large": FALLBACK_LIMIT},
            "missing": [],
        }

    def visible_rollouts(self) -> dict[str, int]:
        """The share of sample customers on normal, measured and not assumed."""
        services = self._observe()["services"]
        return {svc: seen["percent"] for svc, seen in services.items() if seen["percent"] is not None}

    def large_transfer_limit(self) -> float:
        return self._observe()["limits"]["large"]

    def emergency_stop(self) -> bool:
        return self._local_stop or self._observe()["stopped"]

    def flag_values(self) -> dict[str, str]:
        """Current value per service, counting a write the stream has not echoed yet."""
        services = self._observe()["services"]
        now = time.monotonic()
        with self._lock:
            values = {}
            for svc in FLAG_SERVICES:
                value = services[svc]["mode"]
                pending = self._pending.get(svc)
                if pending and now - pending[1] < PENDING_SECONDS:
                    value = pending[0]
                values[svc] = max(value, self._floor_for(svc), key=MODE_RANK.__getitem__)
            return values

    def connection(self) -> dict[str, Any]:
        """SDK stream status and setup problems, for the drawer."""
        if self._client is None:
            stream = "NO_SDK_KEY"
        else:
            stream = self._client.data_source_status_provider.status.state.name
        return {
            "stream": stream,
            "ready": self._ready(),
            "canWrite": self._api.configured,
            "missingFlags": self._observe()["missing"],
            "lastProblem": self.last_problem,
            "heldLocally": sorted(self._floors),
        }

    # --- Local safety floor ---------------------------------------------------

    def _floor_for(self, service: str) -> str:
        return max(
            self._local_floor, self._floors.get(service, "normal"), key=MODE_RANK.__getitem__
        )

    # --- Changing flags -------------------------------------------------------

    def set_flag(self, service: str, variation: str) -> None:
        if service not in FLAG_SERVICES:
            raise ValueError(f"No flag for service {service!r}")
        if variation not in VARIATIONS:
            raise ValueError(f"Invalid variation {variation!r}; expected one of {VARIATIONS}")
        self._report([self._write(service, variation)])

    def tighten(self, service: str, variation: str) -> None:
        self.tighten_all((service,), variation)

    def tighten_all(self, services: Iterable[str], variation: str) -> None:
        # Before the SDK connects, its cautious fallback is not a flag value, so
        # it must not make us skip the write.
        ready = self._ready()
        current = self.flag_values() if ready else dict.fromkeys(FLAG_SERVICES, "normal")
        targets = [svc for svc in services if MODE_RANK[variation] > MODE_RANK[current[svc]]]
        self._report(self._each(targets, lambda svc: self._write(svc, variation)))

    def set_emergency_stop(self, engaged: bool) -> None:
        """Turn the prerequisite flag off to stop, on to resume."""
        self._written[OPERATIONS_KEY] = time.monotonic()
        try:
            self._api.set_on(OPERATIONS_KEY, not engaged)
            self._local_stop = False
            self._report([None])
        except LDApiError as exc:
            self._local_stop = engaged
            effect = "stopped locally instead" if engaged else "the flag was not turned back on"
            self._report([f"{OPERATIONS_KEY}: {effect}. {exc}"])

    def set_rollouts(self, services: list[str], percent: int) -> str | None:
        """One step of the app's own ramp: a percentage rollout per service."""
        if percent >= 100:
            with self._lock:
                bases = dict(self._bases)
            problems = self._each(services, lambda svc: self._write(svc, "normal"))
            if any(problems):
                with self._lock:
                    self._bases = bases  # The caller rolls back to these.
        else:
            current = self.flag_values()
            with self._lock:
                for svc in services:
                    self._bases.setdefault(svc, current[svc])

            def raise_percent(svc: str) -> str | None:
                self._written[FLAG_KEYS[svc]] = time.monotonic()
                try:
                    self._api.set_percent(FLAG_KEYS[svc], "normal", percent, self._bases[svc])
                except LDApiError as exc:
                    return f"{FLAG_KEYS[svc]}: {exc}"
                with self._lock:
                    self._rollouts[svc] = percent
                    self._floors.pop(svc, None)
                return None

            problems = self._each(services, raise_percent)
        found = [problem for problem in problems if problem]
        return "; ".join(found) or None

    def cancel_rollouts(self) -> None:
        """Roll back every ramp to the mode it started from."""
        with self._lock:
            bases = dict(self._bases)
        self._report(self._each(list(bases), lambda svc: self._write(svc, bases[svc])))

    def reset(self) -> None:
        """Turn operations on and serve normal everywhere. Skips flags that already do."""
        stopped = self.emergency_stop()
        values = self.flag_values()
        with self._lock:
            ramping = set(self._bases) | set(self.visible_rollouts())
            held = set(self._floors)
        self._local_stop = False
        if stopped:
            self.set_emergency_stop(False)
            # While stopped, every flag reported emergency. Rewrite them all.
            targets = list(FLAG_SERVICES)
        else:
            targets = [
                svc for svc in FLAG_SERVICES if values[svc] != "normal" or svc in ramping | held
            ]
        self._local_floor = "normal"
        self._report(self._each(targets, lambda svc: self._write(svc, "normal")))
        with self._lock:
            self._floors.clear()
            self._bases.clear()

    # --- LaunchDarkly progressive rollout --------------------------------------

    def start_progressive(self, service: str) -> dict[str, Any]:
        """LaunchDarkly raises the percentage on its own schedule from here."""
        base = self.flag_values()[service]
        self._written[FLAG_KEYS[service]] = time.monotonic()
        release = self._api.start_progressive(FLAG_KEYS[service], base, "normal")
        with self._lock:
            self._bases[service] = base
            self._rollouts[service] = release["percent"]
            self._floors.pop(service, None)
        return release

    def progressive_release(self, service: str) -> dict[str, Any] | None:
        return self._api.latest_progressive(FLAG_KEYS[service])

    def finish_progressive(self, service: str) -> None:
        with self._lock:
            self._bases.pop(service, None)
            self._rollouts.pop(service, None)
            self._pending[service] = ("normal", time.monotonic())

    # --- Shared write path ----------------------------------------------------

    def _write(self, service: str, variation: str) -> str | None:
        """Serve one variation to everyone. Returns a problem, or None.

        A failed write must not leave the bank open. If it was a tightening,
        the local safety floor applies it here until LaunchDarkly accepts it.
        """
        key = FLAG_KEYS[service]
        before = self.flag_values()[service]
        self._written[key] = time.monotonic()
        with self._lock:
            self._rollouts.pop(service, None)
            self._bases.pop(service, None)
        try:
            if service == PROGRESSIVE_SERVICE:
                self._api.stop_progressive(key)
            self._api.set_variation(key, variation)
        except LDApiError as exc:
            served = self._observe()["services"][service]
            loose = (
                not self._ready() or served["mode"] == "normal" or served["percent"] is not None
            )
            if variation != "normal" and (loose or MODE_RANK[variation] > MODE_RANK[before]):
                with self._lock:
                    self._floors[service] = variation
                return f"{key}: {variation} is held locally. {exc}"
            return f"{key}: not changed. {exc}"
        with self._lock:
            self._floors.pop(service, None)
            self._pending[service] = (variation, time.monotonic())
        return None

    @staticmethod
    def _each(services: list[str], fn: Callable[[str], str | None]) -> list[str | None]:
        """Change several flags at once, so a containment step lands together."""
        if len(services) < 2:
            return [fn(svc) for svc in services]
        with ThreadPoolExecutor(max_workers=len(services)) as pool:
            return list(pool.map(fn, services))

    def _report(self, problems: list[str | None]) -> None:
        found = [problem for problem in problems if problem]
        if found:
            self.last_problem = "; ".join(found)
            self.on_problem(self.last_problem)
        elif problems:
            self.last_problem = None
