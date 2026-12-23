"""Synthetic security pipeline for ResilienceBank.

SCAN is the resting state: a fictional scanner is always running, and most
findings do not apply to this software. A vulnerability detection means the
finding is in our SBOM. It is not the same thing as active exploitation.

The simulator never bypasses PolicyEngine. Operating-mode and logger changes
are applied by the server when a presenter takes the next legal step.
"""

from __future__ import annotations

import threading
import time
from typing import Any

# The fictional security tool. Change the name here and it changes everywhere.
SCANNER_NAME = "UberSoftSec"
SCANNER_METHODS = ("SCA", "SAST", "Container Scanning")

# Fictional SCA/SBOM advisory. Clearly synthetic so it never collides with a
# real vendor or a real CVE identifier.
FICTIONAL_LOGGER_ADVISORY: dict[str, Any] = {
    "sbomFormat": "CycloneDX 1.5",
    "scanner": f"{SCANNER_NAME} SCA (fictional)",
    "region": "us-east-1",
    "cluster": "bank-prod",
    "image": "diagnostics-api:4.12.0",
    "package": "demo_logger@1.4.2",
    "cve": "DEMO-CVE-2026-0042",
    "cvss": 9.8,
    "severity": "CRITICAL",
    "summary": "Unsafe diagnostic log interpolation in fictional demo_logger@1.4.2",
    "appliesToUs": True,
    "underActiveExploitation": False,
    "recommendedAction": (
        "Finding is in our software. Not under active exploitation. "
        "Authorize degraded mode, or fire the automated reaction."
    ),
}

# The hand-patched build. 901 only announces it, the way many Log4j teams bumped
# the dependency and redeployed. 903-zero-day shows a governed release instead.
PATCHED_LOGGER = "demo_logger@1.4.3"
PATCHED_IMAGE = "diagnostics-api:4.12.1"

PIPELINE_STAGES: tuple[dict[str, str], ...] = (
    {"id": "scan", "label": "SCAN"},
    {"id": "detected", "label": "Vulnerability detected"},
    {"id": "triage", "label": "Triage"},
    {"id": "mitigating", "label": "Mitigating"},
    {"id": "recovering", "label": "Recovering"},
)

RECOVERY_STAGES = [
    "Stage 1: Confirm balances (ACCT) and AUDIT stayed available",
    "Stage 2: Restore AUTH (standard logon & 30m session timeout)",
    "Stage 3: Restore XFER (standard transfer processing)",
    "Stage 4: Patch LOG and restore the remaining services",
]

RECOVERY_FOCUS_SERVICES: tuple[tuple[str, ...], ...] = (
    ("ACCT", "AUDIT"),
    ("AUTH",),
    ("XFER",),
    ("ACCT", "RPT", "AI", "LOG"),
)

_STAGE_INDEX = {stage["id"]: i for i, stage in enumerate(PIPELINE_STAGES)}


class IncidentSimulator:
    """Ordered incident pipeline. Illegal jumps raise ValueError."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stage: str = "scan"
        self._decision: str | None = None
        self._logger_vuln_active: bool = False
        self._logger_patched: bool = False
        self._patched_at: float | None = None
        self._incident_started_at: float | None = None
        self._incident_ended_at: float | None = None
        self._baseline_error_rate: float | None = None
        self._recovery_stage_index: int = -1
        self._stages_completed: list[str] = []
        self._step_times: dict[str, float] = {}

    def pipeline_stage(self) -> str:
        with self._lock:
            return self._stage

    def detect_vulnerability(self, baseline_error_rate: float) -> dict[str, Any]:
        """SCAN → vulnerability detected. The CVE applies to our software."""
        with self._lock:
            self._require("scan", "Detect a vulnerability only from SCAN")
            now = time.time()
            self._stage = "detected"
            self._decision = None
            self._logger_vuln_active = True
            self._logger_patched = False
            self._recovery_stage_index = -1
            self._stages_completed = []
            self._incident_ended_at = None
            self._incident_started_at = now
            self._step_times = {"detected": now}
            self._baseline_error_rate = baseline_error_rate
            return self._snapshot_unlocked()

    def start_triage(self) -> dict[str, Any]:
        """Vulnerability detected → triage, where someone decides how to respond."""
        with self._lock:
            self._require("detected", "Start triage only after a vulnerability is detected")
            self._stage = "triage"
            self._step_times["triage"] = time.time()
            return self._snapshot_unlocked()

    def authorize(self) -> dict[str, Any]:
        """Human authorization to operate in degraded mode."""
        with self._lock:
            self._require("triage", "Authorize degraded mode only during triage")
            self._stage = "mitigating"
            self._step_times["mitigating"] = time.time()
            self._decision = "human"
            return self._snapshot_unlocked()

    def automate(self) -> dict[str, Any]:
        """Simulated automated reaction. In 902 this is a LaunchDarkly flag."""
        with self._lock:
            self._require("triage", "Fire the automated reaction only during triage")
            self._stage = "mitigating"
            self._step_times["mitigating"] = time.time()
            self._decision = "automated"
            return self._snapshot_unlocked()

    def recover(self) -> tuple[dict[str, Any], str]:
        """Start recovery or advance one stage. The server ramps the services."""
        with self._lock:
            if self._stage == "mitigating":
                self._stage = "recovering"
                self._recovery_stage_index = 0
                self._step_times["recovering0"] = time.time()
                stage = RECOVERY_STAGES[0]
                self._stages_completed = [stage]
                return self._snapshot_unlocked(), stage
            if self._stage != "recovering":
                raise ValueError("Begin recovery only while mitigating")
            nxt = self._recovery_stage_index + 1
            if nxt < len(RECOVERY_STAGES):
                self._recovery_stage_index = nxt
                self._step_times[f"recovering{nxt}"] = time.time()
                stage = RECOVERY_STAGES[nxt]
                self._stages_completed.append(stage)
                return self._snapshot_unlocked(), stage
            raise ValueError("Recovery is already complete")

    def on_last_recovery_stage(self) -> bool:
        with self._lock:
            return (
                self._stage == "recovering"
                and self._recovery_stage_index == len(RECOVERY_STAGES) - 1
            )

    def patch_logger(self) -> None:
        """Mark the dependency as patched. The finding no longer applies."""
        with self._lock:
            self._logger_patched = True
            self._patched_at = time.time()
            self._logger_vuln_active = False

    def is_logger_patched(self) -> bool:
        with self._lock:
            return self._logger_patched

    def seconds_since_patch(self) -> float | None:
        """How long ago the patched image started rolling out, if it did."""
        with self._lock:
            if not self._logger_patched or self._patched_at is None:
                return None
            return time.time() - self._patched_at

    def complete_recovery(self) -> dict[str, Any]:
        """Return to SCAN once the last stage has finished its ramp."""
        with self._lock:
            self._require("recovering", "Complete recovery only while recovering")
            self._return_to_scan_unlocked()
            return self._snapshot_unlocked()

    def clear_threat(self) -> dict[str, Any]:
        """Stand down the signal and return to SCAN. Event history stays."""
        with self._lock:
            if self._stage == "scan":
                raise ValueError("Already scanning. Clear threat signal keeps history; Reset wipes it.")
            self._return_to_scan_unlocked()
            return self._snapshot_unlocked()

    def reset(self) -> None:
        """Return the pipeline to a fresh SCAN with no recorded incident."""
        with self._lock:
            self._stage = "scan"
            self._decision = None
            self._logger_vuln_active = False
            self._logger_patched = False
            self._incident_started_at = None
            self._incident_ended_at = None
            self._baseline_error_rate = None
            self._recovery_stage_index = -1
            self._stages_completed = []
            self._step_times = {}

    def is_cyber_active(self) -> bool:
        """Active exploitation is intentionally out of this pipeline."""
        return False

    def is_logger_vuln_active(self) -> bool:
        with self._lock:
            return self._logger_vuln_active

    def summary_inputs(self) -> dict[str, Any]:
        with self._lock:
            return {
                "incident_started_at": self._incident_started_at,
                "incident_ended_at": self._incident_ended_at,
                "baseline_error_rate": self._baseline_error_rate,
                "stages_completed": list(self._stages_completed),
            }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return self._snapshot_unlocked()

    def _require(self, stage: str, message: str) -> None:
        if self._stage != stage:
            raise ValueError(message)

    def _return_to_scan_unlocked(self) -> None:
        self._stage = "scan"
        self._decision = None
        self._logger_vuln_active = False
        self._recovery_stage_index = -1
        if self._incident_started_at is not None and self._incident_ended_at is None:
            self._incident_ended_at = time.time()

    def _snapshot_unlocked(self) -> dict[str, Any]:
        current = _STAGE_INDEX[self._stage]
        threat = {
            "scan": "SCAN",
            "detected": "VULNERABILITY",
            "triage": "TRIAGE",
            "mitigating": "MITIGATING",
            "recovering": "RECOVERING",
        }[self._stage]
        recommended = "degraded" if self._stage in ("detected", "triage", "mitigating", "recovering") else "normal"
        actions = {
            "detect": self._stage == "scan",
            "startTriage": self._stage == "detected",
            "authorize": self._stage == "triage",
            "automate": self._stage == "triage",
            "beginRecovery": self._stage == "mitigating",
            "advanceRecovery": self._stage == "recovering",
            "clear": self._stage != "scan",
        }
        return {
            "threatLevel": threat,
            "cyberIncidentActive": False,
            "loggerVulnActive": self._logger_vuln_active,
            "loggerPatched": self._logger_patched,
            "patchedPackage": PATCHED_LOGGER,
            "patchedImage": PATCHED_IMAGE,
            "advisory": dict(FICTIONAL_LOGGER_ADVISORY) if self._logger_vuln_active else None,
            "recommendedMode": recommended,
            "pipeline": {
                "current": self._stage,
                "decision": self._decision,
                "stepTimes": dict(self._step_times),
                "stages": [
                    {
                        "id": stage["id"],
                        "label": stage["label"],
                        "state": (
                            "current"
                            if stage["id"] == self._stage
                            else "done"
                            if _STAGE_INDEX[stage["id"]] < current
                            else "upcoming"
                        ),
                    }
                    for stage in PIPELINE_STAGES
                ],
                "actions": actions,
            },
            "recoveryActive": self._stage == "recovering",
            "recoveryStageIndex": self._recovery_stage_index,
            "recoveryStageTotal": len(RECOVERY_STAGES),
            "recoveryCurrentStage": (
                RECOVERY_STAGES[self._recovery_stage_index]
                if self._recovery_stage_index >= 0
                else None
            ),
            "recoveryFocusServices": (
                list(RECOVERY_FOCUS_SERVICES[self._recovery_stage_index])
                if self._recovery_stage_index >= 0
                else []
            ),
            "recoveryStagesCompleted": list(self._stages_completed),
        }
