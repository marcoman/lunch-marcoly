"""Runtime policy seam for ResilienceBank: one simulated flag per service.

LaunchDarkly insertion point (902-mitigation):
901-base keeps these flags in memory. 902 subclasses ``PolicyEngine`` and
replaces ``evaluate_flag`` and ``_evaluate_transfer_limit`` with SDK calls on
the ``customer`` context:
  - ``<service>-service-mode`` (string: normal | degraded | emergency)
  - ``bank-operations-enabled`` (boolean), a prerequisite of every service flag.
    Turning it off is the emergency stop. An unmet prerequisite serves the off
    variation, so each service flag's off variation must be ``emergency``.
  - ``transfer-approval-limit`` (number)

AUDIT has no flag on purpose. Nothing here can turn it off.

Feature flags — prerequisites:
https://launchdarkly.com/docs/home/flags/prereqs
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import threading
from typing import Any

FLAG_SERVICES = ("AUTH", "XFER", "ACCT", "RPT", "AI", "LOG")
FLAG_KEYS = {svc: f"{svc.lower()}-service-mode" for svc in FLAG_SERVICES}
OPERATIONS_KEY = "bank-operations-enabled"
MODE_RANK = {"normal": 0, "degraded": 1, "emergency": 2}
VARIATIONS = tuple(MODE_RANK)

SESSION_TIMEOUT_MIN = {"normal": 30, "degraded": 5, "emergency": 2}
CAPABILITIES: dict[str, dict[str, str]] = {
    "AUTH": {
        "normal": "standard logon; instant signup; 30m timeout",
        "degraded": "step-up MFA; account creation queued; 5m timeout",
        "emergency": "re-auth required; account creation disabled; 2m timeout",
    },
    "XFER": {
        "normal": "enabled",
        "degraded": "extra verification (<limit); manual approval (>=limit)",
        "emergency": "disabled",
    },
    "ACCT": {
        "normal": "balances and contact updates",
        "degraded": "balances only; contact updates refused",
        "emergency": "balances only; contact updates refused",
    },
    "RPT": {
        "normal": "full analytical reports",
        "degraded": "essential summaries only",
        "emergency": "disabled",
    },
    "AI": {
        "normal": "standard analysis + actions authorized",
        "degraded": "read-only conservative; actions disabled",
        "emergency": "read-only conservative; actions disabled",
    },
    "LOG": {
        "normal": "existing (demo_logger)",
        "degraded": "safe-fallback (no-op)",
        "emergency": "off",
    },
}


def rollout_bucket(flag_key: str, customer_key: str) -> int:
    """Return a fixed 0-99 bucket, so a customer keeps its answer as a ramp grows.

    LaunchDarkly hashes the context key. With only 20 sample customers a hash is
    lumpy, so numbered keys are spread evenly: 5% is exactly one customer.
    """
    offset = int(hashlib.sha256(flag_key.encode()).hexdigest(), 16)
    digits = customer_key.rpartition("-")[2]
    if digits.isdigit():
        return (int(digits) * 7 + offset) % 20 * 5
    return int(hashlib.sha256(f"{flag_key}.{customer_key}".encode()).hexdigest(), 16) % 100


@dataclass(frozen=True)
class PolicySnapshot:
    """Every flag evaluated once for one customer."""

    service_modes: dict[str, str]
    reasons: dict[str, str]
    emergency_stop: bool
    local_floor: str
    rollouts: dict[str, int]
    transfer_limit: float

    @property
    def effective_mode(self) -> str:
        """The operating mode is derived: the most restrictive service wins."""
        return max(self.service_modes.values(), key=MODE_RANK.__getitem__)

    @property
    def session_timeout_min(self) -> int:
        return SESSION_TIMEOUT_MIN[self.service_modes["AUTH"]]

    @property
    def logging_implementation(self) -> str:
        return "existing" if self.service_modes["LOG"] == "normal" else "safe-fallback"

    @property
    def capabilities(self) -> dict[str, str]:
        caps = {svc: CAPABILITIES[svc][mode] for svc, mode in self.service_modes.items()}
        caps["AUDIT"] = "enabled (independent, no flag)"
        return caps

    @property
    def reason(self) -> str:
        if self.emergency_stop:
            return "Emergency stop engaged: every service on emergency"
        groups = []
        for mode in ("emergency", "degraded"):
            services = [svc for svc, value in self.service_modes.items() if value == mode]
            if len(services) == len(FLAG_SERVICES):
                return f"All service flags serve {mode}"
            if services:
                groups.append(f"{mode.capitalize()}: {', '.join(services)}")
        return " · ".join(groups) or "All service flags serve normal"

    def to_dict(self) -> dict[str, Any]:
        return {
            "effectiveMode": self.effective_mode,
            "serviceModes": dict(self.service_modes),
            "emergencyStop": self.emergency_stop,
            "localFloor": self.local_floor,
            "transferLimit": self.transfer_limit,
            "loggingImplementation": self.logging_implementation,
            "reason": self.reason,
            "capabilities": self.capabilities,
            "sessionTimeoutMin": self.session_timeout_min,
        }


class PolicyEngine:
    """Holds the simulated flags, the emergency stop, and the local safety floor."""

    DEFAULT_TRANSFER_LIMIT = 1000.0

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._flags = dict.fromkeys(FLAG_SERVICES, "normal")
        self._rollouts: dict[str, int] = {}
        self._emergency_stop = False
        self._local_floor = "normal"

    def set_flag(self, service: str, variation: str) -> None:
        """Set one flag for everybody. The last write wins and ends any ramp."""
        if service not in FLAG_SERVICES:
            raise ValueError(f"No flag for service {service!r}")
        if variation not in VARIATIONS:
            raise ValueError(f"Invalid variation {variation!r}; expected one of {VARIATIONS}")
        with self._lock:
            self._rollouts.pop(service, None)
            self._flags[service] = variation

    def tighten(self, service: str, variation: str) -> None:
        """Containment may only tighten, so it never loosens an emergency setting."""
        with self._lock:
            if MODE_RANK[variation] > MODE_RANK[self._flags[service]]:
                self.set_flag(service, variation)

    def tighten_all(self, services: tuple[str, ...], variation: str) -> None:
        for service in services:
            self.tighten(service, variation)

    def set_emergency_stop(self, engaged: bool) -> None:
        with self._lock:
            self._emergency_stop = bool(engaged)

    def emergency_stop(self) -> bool:
        with self._lock:
            return self._emergency_stop

    def set_local_floor(self, mode: str) -> None:
        """Local safety floor. A stale or disconnected SDK can never go below it."""
        if mode not in VARIATIONS:
            raise ValueError(f"Invalid floor {mode!r}; expected one of {VARIATIONS}")
        with self._lock:
            self._local_floor = mode

    def set_rollout(self, service: str, percent: int) -> None:
        """Serve ``normal`` to a share of customers. 100 finishes the rollout."""
        with self._lock:
            if percent >= 100:
                self.set_flag(service, "normal")
            else:
                self._rollouts[service] = percent

    def set_rollouts(self, services: list[str], percent: int) -> str | None:
        """Move several ramps together. Returns a problem, or None."""
        for service in services:
            self.set_rollout(service, percent)
        return None

    def cancel_rollouts(self) -> None:
        """Roll back: everybody returns to the variation from before the ramp."""
        with self._lock:
            self._rollouts.clear()

    def rollouts(self) -> dict[str, int]:
        with self._lock:
            return dict(self._rollouts)

    def visible_rollouts(self) -> dict[str, int]:
        """Percentages for the dashboard. 902 measures these from the SDK."""
        return self.rollouts()

    def _floor_for(self, service: str) -> str:
        """The strictest local requirement. 902 can also hold a single service."""
        return self._local_floor

    def flag_values(self) -> dict[str, str]:
        with self._lock:
            return dict(self._flags)

    def reset(self) -> None:
        """Release the stop, end ramps, and return every flag to normal."""
        with self._lock:
            self._flags = dict.fromkeys(FLAG_SERVICES, "normal")
            self._rollouts.clear()
            self._emergency_stop = False
            self._local_floor = "normal"

    def evaluate_flag(self, service: str, customer: dict[str, Any] | None) -> tuple[str, str]:
        """Return (variation, reason) for one service flag.

        LaunchDarkly: string variation with detail, replaced by the SDK in 902.
        """
        with self._lock:
            if self._emergency_stop:
                return "emergency", "PREREQUISITE_FAILED"
            percent = self._rollouts.get(service)
            if percent is not None and customer is not None:
                if rollout_bucket(FLAG_KEYS[service], customer["key"]) < percent:
                    return "normal", f"ROLLOUT ({percent}%)"
            return self._flags[service], "FALLTHROUGH"

    def _evaluate_transfer_limit(self, customer: dict[str, Any] | None) -> float:
        """Return company transfer limit. Replaced by an LD number flag in 902."""
        _ = customer
        return self.DEFAULT_TRANSFER_LIMIT

    def evaluate(self, customer: dict[str, Any] | None = None) -> PolicySnapshot:
        """Evaluate every flag for one customer, then apply the local safety floor.

        With no customer, a ramping flag reports its pre-ramp variation.
        """
        with self._lock:
            modes: dict[str, str] = {}
            reasons: dict[str, str] = {}
            for svc in FLAG_SERVICES:
                mode, reason = self.evaluate_flag(svc, customer)
                if mode not in MODE_RANK:
                    mode, reason = "degraded", "CONSERVATIVE_FALLBACK"
                floor = self._floor_for(svc)
                if MODE_RANK[floor] > MODE_RANK[mode]:
                    mode, reason = floor, "LOCAL_SAFETY_FLOOR"
                modes[svc], reasons[svc] = mode, reason
            return PolicySnapshot(
                service_modes=modes,
                reasons=reasons,
                emergency_stop=self.emergency_stop(),
                local_floor=self._local_floor,
                rollouts=self.visible_rollouts(),
                transfer_limit=self._evaluate_transfer_limit(customer),
            )
