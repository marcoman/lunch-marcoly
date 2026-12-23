"""ResilienceBank 901-base HTTP server (Python stdlib, no LaunchDarkly SDK).

Serves the 5-panel operations dashboard and JSON API on port 8910 by default
(override with ``PORT``). Uses Python's standard library only so it runs cleanly
with zero external dependencies.
"""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
import threading
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

from ai_stub import StubAIAnalyzer
from brand import icon_file, load_brand
from change_log import ChangeLog, describe, served
from engine import SERVICES, SimulationEngine
from incident import (
    PATCHED_LOGGER,
    RECOVERY_FOCUS_SERVICES,
    SCANNER_METHODS,
    SCANNER_NAME,
    IncidentSimulator,
)
from logging_adapter import LoggingAdapter
from policy_engine import FLAG_KEYS, FLAG_SERVICES, OPERATIONS_KEY, PolicyEngine
from store import ResilienceStore

HERE = Path(__file__).resolve().parent
STATIC_DIR = HERE / "static"
DEFAULT_DB = str(HERE / "data" / "resiliencebank.db")
DEFAULT_PORT = 8910

# Automated reaction: three steps, one every REACTION_STEP_SECONDS. Each step
# changes flags and emits its own SEC event so the room can follow along.
REACTION_STEP_SECONDS = 5.0
REACTION_STEPS: tuple[dict[str, Any], ...] = (
    {
        "services": ("LOG",),
        "summary": "Step 1 of 3 · LOG: demo_logger swapped for safe-fallback (no-op)",
        "bold": "STEP 1/3 · LOG",
        "italic": "contains DEMO-CVE-2026-0042 · AUDIT untouched",
    },
    {
        "services": ("AUTH",),
        "summary": "Step 2 of 3 · AUTH: step-up MFA and 5m idle timeout",
        "bold": "STEP 2/3 · AUTH",
        "italic": "customer logons challenged · sessions shorten",
    },
    {
        "services": ("XFER", "ACCT", "RPT", "AI"),
        "summary": "Step 3 of 3 · XFER gated · RPT essential · ACCT & AI read-only",
        "bold": "STEP 3/3 · XFER / ACCT / RPT / AI",
        "italic": "essential services held · AUDIT shielded",
    },
)
REACTION_TOTAL = len(REACTION_STEPS)

# Recovery ramp. AUTH and XFER climb slowly; the last stage climbs together.
# LaunchDarkly: a guarded rollout pairs these percentages with a metric.
# https://launchdarkly.com/docs/home/releases/guarded-rollouts
RAMP_PERCENTS = (5, 10, 20, 50, 100)
RAMP_SECONDS = {1: 20.0, 2: 20.0, 3: 10.0}
GUARDRAIL_MAX_ERROR_RATE = 10.0
GUARDRAIL_MIN_SAMPLE = 20
# Recovery runs at this rate, so the guardrail has enough transfers to judge.
RECOVERY_RATE_PER_MIN = 120

# Simulated Kubernetes. A flag change never touches a pod. Only the patched LOG
# image does, which is the difference between a flag and a deployment.
PODS = {"AUTH": 3, "XFER": 5, "ACCT": 3, "RPT": 2, "AI": 2, "LOG": 3, "AUDIT": 3}
POD_ROLL_SECONDS = 8.0


# (diagram status, short label) for each service and variation.
TOPOLOGY: dict[str, dict[str, tuple[str, str]]] = {
    "AUTH": {
        "normal": ("ok", "standard · 30m"),
        "degraded": ("warn", "step-up · 5m"),
        "emergency": ("warn", "re-auth · 2m"),
    },
    "XFER": {
        "normal": ("ok", "standard"),
        "degraded": ("warn", "approval gate"),
        "emergency": ("cut", "blocked"),
    },
    "ACCT": {
        "normal": ("ok", "read/write"),
        "degraded": ("diode", "read-only"),
        "emergency": ("diode", "read-only"),
    },
    "RPT": {
        "normal": ("ok", "full"),
        "degraded": ("warn", "essential only"),
        "emergency": ("cut", "disabled"),
    },
    "AI": {
        "normal": ("ok", "autonomous"),
        "degraded": ("diode", "read-only"),
        "emergency": ("diode", "read-only"),
    },
    "LOG": {
        "normal": ("ok", "existing"),
        "degraded": ("cut", "safe-fallback"),
        "emergency": ("cut", "off"),
    },
}


class AppContext:
    """Wires together storage, policy seam, incident simulator, and worker.

    902-mitigation subclasses this and swaps in a LaunchDarkly policy.
    """

    APP_NAME = "901-base[python]"
    PAGE_NOTE = "901-base (No LaunchDarkly)"
    FLAG_SOURCE = "simulated (no SDK)"
    CHANGE_SOURCE = "simulated flag"
    REACTION_NOTE = "simulated locally — 902 does this with LaunchDarkly flags"

    def __init__(
        self,
        db_path: str = DEFAULT_DB,
        seed: int | None = None,
        time_scale: float = 1.0,
        policy: PolicyEngine | None = None,
        customers: list[dict[str, Any]] | None = None,
    ) -> None:
        self.store = ResilienceStore(db_path)
        self.policy = policy or PolicyEngine()
        self.incident = IncidentSimulator()
        self.changes = ChangeLog()
        self._last_served: dict[str, str] | None = None
        self._last_stop = False
        self.logger_adapter = LoggingAdapter(self.store)
        self.ai = StubAIAnalyzer()
        self.engine = SimulationEngine(
            store=self.store,
            policy=self.policy,
            incident=self.incident,
            logger_adapter=self.logger_adapter,
            ai_analyzer=self.ai,
            seed=seed,
            customers=customers,
        )
        # One lock covers button clicks, timed steps, and state reads, so a late
        # timer can never undo a Clear or a Reset.
        self.lock = threading.RLock()
        self._time_scale = time_scale
        self._sequence_gen = 0
        self._timer: threading.Timer | None = None
        self._reaction_step = 0
        self._ramp = self._idle_ramp()
        self._rate_before_recovery: int | None = None

    # --- Timed sequences (cancellable) --------------------------------------

    def _schedule(self, seconds: float, fn: Callable[..., None], *args: Any) -> None:
        """Run fn later, unless the sequence is cancelled first."""
        gen = self._sequence_gen

        def fire() -> None:
            with self.lock:
                if gen == self._sequence_gen:
                    fn(*args)

        self._timer = threading.Timer(seconds * self._time_scale, fire)
        self._timer.daemon = True
        self._timer.start()

    def cancel_sequences(self) -> None:
        with self.lock:
            self._sequence_gen += 1
            if self._timer:
                self._timer.cancel()
                self._timer = None
            self._reaction_step = 0
            self._ramp = self._idle_ramp()

    # --- Automated reaction --------------------------------------------------

    def reaction_state(self) -> dict[str, Any]:
        with self.lock:
            step = self._reaction_step
        return {"step": step, "total": REACTION_TOTAL, "active": 0 < step < REACTION_TOTAL}

    def start_automated_reaction(self) -> None:
        """Step 1 lands now. Steps 2 and 3 follow on a timer."""
        self.cancel_sequences()
        self.engine.record_security_signal(
            event_type="automated_reaction",
            summary=f"Automated reaction started: {REACTION_TOTAL} steps",
            bold="AUTOMATED REACTION",
            italic=self.REACTION_NOTE,
            severity="audit",
        )
        self._apply_reaction_step(1)

    def _apply_reaction_step(self, n: int) -> None:
        step = REACTION_STEPS[n - 1]
        self._reaction_step = n
        self.policy.tighten_all(step["services"], "degraded")
        self.engine.record_security_signal(
            event_type="reaction_step",
            summary=step["summary"],
            bold=step["bold"],
            italic=step["italic"],
            severity="warn",
        )
        if n < REACTION_TOTAL:
            self._schedule(REACTION_STEP_SECONDS, self._apply_reaction_step, n + 1)

    # --- Recovery ramp -------------------------------------------------------

    @staticmethod
    def _idle_ramp() -> dict[str, Any]:
        return {"status": "idle", "percent": 0, "services": [], "note": ""}

    def ramp_state(self) -> dict[str, Any]:
        with self.lock:
            return {
                **self._ramp,
                "active": self._ramp["status"] == "running",
                "steps": self._ramp.get("steps", list(RAMP_PERCENTS)),
                "guardrail": self.guardrail_state(),
            }

    def start_ramp(self, stage_index: int) -> None:
        """Ramp this stage's services back to normal, 5% to 100%."""
        self.cancel_sequences()
        flags = self.policy.flag_values()
        services = [
            svc for svc in RECOVERY_FOCUS_SERVICES[stage_index] if flags.get(svc, "normal") != "normal"
        ]
        if stage_index not in RAMP_SECONDS:
            return  # Stage 1 only confirms that ACCT and AUDIT held.
        if not services:
            self._finish_ramp([])
            return
        self._ramp = {"status": "running", "percent": 0, "services": services, "note": ""}
        self._apply_ramp_step(stage_index, 0)

    def _apply_ramp_step(self, stage_index: int, n: int) -> None:
        services = self._ramp["services"]
        if n > 0:
            # A one-off flag change during the ramp wins. That service drops out.
            live = self.policy.rollouts()
            services = [svc for svc in services if svc in live]
            if not services:
                self._finish_ramp([])
                return
        problem = self._guardrail_problem()
        if problem:
            self._roll_back(services, problem)
            return

        percent = RAMP_PERCENTS[n]
        problem = self.policy.set_rollouts(services, percent)
        if problem:
            self._roll_back(services, problem)
            return
        self._ramp = {"status": "running", "percent": percent, "services": services, "note": ""}
        names = ", ".join(services)
        self.engine.record_security_signal(
            event_type="rollout_step",
            summary=f"{names}: normal for {percent}% of customers",
            bold=f"ROLLOUT {percent}%",
            italic=self.guardrail_note(),
            severity="audit",
        )
        if percent >= 100:
            self._finish_ramp(services)
        else:
            interval = RAMP_SECONDS[stage_index] / (len(RAMP_PERCENTS) - 1)
            self._schedule(interval, self._apply_ramp_step, stage_index, n + 1)

    def _guardrail_problem(self) -> str | None:
        """Guardrail checked before every step, including the first."""
        if self.policy.emergency_stop():
            return "the emergency stop is engaged"
        check = self.guardrail_state()
        if check["ready"] and check["errorRate"] > GUARDRAIL_MAX_ERROR_RATE:
            return f"transfer error rate {check['errorRate']}% is above {GUARDRAIL_MAX_ERROR_RATE:.0f}%"
        return None

    def guardrail_state(self) -> dict[str, Any]:
        """Failed transfers in the last 60 seconds, and whether that is enough to judge."""
        metrics = self.store.compute_metrics(window_seconds=60.0)
        return {
            "transfers": metrics["transferCount"],
            "needed": GUARDRAIL_MIN_SAMPLE,
            "ready": metrics["transferCount"] >= GUARDRAIL_MIN_SAMPLE,
            "errorRate": metrics["transferErrorRate"],
        }

    def guardrail_note(self) -> str:
        check = self.guardrail_state()
        if not check["ready"]:
            return f"collecting data: {check['transfers']} of {check['needed']} transfers"
        return f"error check passed: {check['errorRate']}% of {check['transfers']} transfers failed"

    # --- Recovery traffic ----------------------------------------------------

    def speed_up_traffic(self) -> None:
        traffic = self.engine.traffic_config()
        if traffic["ratePerMin"] < RECOVERY_RATE_PER_MIN:
            self._rate_before_recovery = traffic["ratePerMin"]
            self.engine.set_rate(RECOVERY_RATE_PER_MIN, paused=traffic["paused"])

    def restore_traffic(self) -> None:
        """Put the rate back, unless the presenter changed it during recovery."""
        before, self._rate_before_recovery = self._rate_before_recovery, None
        traffic = self.engine.traffic_config()
        if before is not None and traffic["ratePerMin"] == RECOVERY_RATE_PER_MIN:
            self.engine.set_rate(before, paused=traffic["paused"])

    def pods(self, service: str) -> dict[str, int]:
        """Simulated pods ready. LOG loses one while the patched image rolls out."""
        total = PODS[service]
        age = self.incident.seconds_since_patch() if service == "LOG" else None
        rolling = age is not None and age < POD_ROLL_SECONDS
        return {"ready": total - 1 if rolling else total, "total": total}

    def _roll_back(self, services: list[str], problem: str) -> None:
        self.policy.cancel_rollouts()
        self._ramp = {"status": "rolled_back", "percent": 0, "services": services, "note": problem}
        self.engine.record_security_signal(
            event_type="rollout_rolled_back",
            summary=f"{', '.join(services)} rolled back for every customer",
            bold="ROLLED BACK",
            italic=problem,
            severity="error",
        )

    def _finish_ramp(self, services: list[str]) -> None:
        self._ramp = {"status": "complete", "percent": 100, "services": services, "note": ""}
        if self.incident.on_last_recovery_stage():
            self.incident.complete_recovery()
            self.restore_traffic()
            self._ramp = self._idle_ramp()
            self.engine.record_security_signal(
                event_type="recovery_completed",
                summary="Recovery complete. SCAN resumed.",
                bold="RETURNED TO SCAN",
                italic="event history kept — Reset is the wipe",
                severity="audit",
            )

    def clear_containment(self) -> None:
        """Return to baseline: stop pending steps and serve normal everywhere."""
        self.cancel_sequences()
        self.restore_traffic()
        self.policy.reset()

    def build_state(self) -> dict[str, Any]:
        """Return flags, incident state, per-service status, and context."""
        with self.lock:
            return self._build_state_locked()

    def _build_state_locked(self) -> dict[str, Any]:
        customer = self.engine.last_customer()
        # No customer here: the dashboard shows the flag, not one person's answer.
        policy = self.policy.evaluate(None)
        self.track_flag_changes(policy)
        flag_values = self.policy.flag_values()
        brand = load_brand()
        inc = self.incident.snapshot()
        metrics = self.store.compute_metrics(window_seconds=60.0)
        notes = self.engine.last_service_notes()
        counts = metrics["perServiceWindowCounts"]

        service_cards = []
        focus = set(inc.get("recoveryFocusServices") or [])
        for svc in SERVICES:
            state_text = policy.capabilities[svc]
            if svc == "LOG" and inc["loggerVulnActive"] and policy.logging_implementation == "existing":
                state_text = "demo_logger@1.4.2 [VULN]"
            elif svc == "LOG" and inc["loggerPatched"] and policy.logging_implementation == "existing":
                state_text = f"{inc['patchedPackage']} [PATCHED]"
            status, edge_label = self._service_topology_state(svc, policy, inc)
            service_cards.append(
                {
                    "service": svc,
                    "mode": policy.service_modes.get(svc, "normal"),
                    "rolloutPercent": policy.rollouts.get(svc),
                    "state": state_text,
                    "status": status,
                    "edgeLabel": edge_label,
                    "recoveryFocus": svc in focus,
                    "windowCount": counts.get(svc, 0),
                    "pods": self.pods(svc),
                    "lastNote": notes.get(svc, "Ready"),
                }
            )

        return {
            "app": self.APP_NAME,
            "pageNote": self.PAGE_NOTE,
            "flagSource": self.FLAG_SOURCE,
            "operationsKey": OPERATIONS_KEY,
            "scanner": {"name": SCANNER_NAME, "methods": list(SCANNER_METHODS)},
            "bankName": brand["bankName"],
            "accountCount": brand["accountCount"],
            "sampleSize": self.engine.sample_size(),
            "hasIcon": icon_file() is not None,
            "launchDarklyWired": False,
            "policy": policy.to_dict(),
            "flags": [
                {
                    "service": svc,
                    "key": FLAG_KEYS[svc],
                    "value": flag_values[svc],
                    "serving": policy.service_modes[svc],
                    "reason": policy.reasons[svc],
                    "rolloutPercent": policy.rollouts.get(svc),
                }
                for svc in FLAG_SERVICES
            ],
            "incident": inc,
            "aiConfig": self.ai.config_for_mode(policy.service_modes["AI"]),
            "traffic": self.engine.traffic_config(),
            "services": service_cards,
            "lastScanNotice": self.engine.last_scan_notice(),
            "sampleCustomerContext": customer,
            "auditTotal": metrics["auditTotal"],
            "reaction": self.reaction_state(),
            "ramp": self.ramp_state(),
            "changes": {
                **self.changes.snapshot(),
                "redeploys": int(inc["loggerPatched"]),
                "duringIncident": self.incident.summary_inputs()["incident_started_at"] is not None,
            },
            **self.extra_state(),
        }

    def track_flag_changes(self, policy: Any) -> None:
        """Log what changed since the last look.

        LaunchDarkly: 902 replaces this with the SDK's flag change listener.
        https://launchdarkly.com/docs/sdk/features/flag-changes
        """
        before, stopped = self._last_served, self._last_stop
        now = {
            svc: served(policy.service_modes[svc], policy.rollouts.get(svc)) for svc in FLAG_SERVICES
        }
        self._last_served, self._last_stop = now, policy.emergency_stop
        if before is None:
            return
        if stopped != policy.emergency_stop:
            # One flag moved every service, so it counts once.
            state = "engaged" if policy.emergency_stop else "released"
            self.changes.note(f"Emergency stop {state}", self.CHANGE_SOURCE)
            return
        moved = [(svc, before[svc], now[svc]) for svc in FLAG_SERVICES if before[svc] != now[svc]]
        if moved:
            self.changes.note(describe(moved), self.CHANGE_SOURCE, len(moved))

    def extra_state(self) -> dict[str, Any]:
        """Fields that only a later example adds."""
        return {}

    def render_index(self) -> str:
        """The dashboard page. 902 replaces the marked drawer sections."""
        return (STATIC_DIR / "index.html").read_text(encoding="utf-8")

    def _service_topology_state(
        self, svc: str, policy: Any, inc: dict[str, Any]
    ) -> tuple[str, str]:
        """Return (visual_status, short_edge_label) for the architecture diagram.

        Statuses: ``ok`` (green), ``warn`` (amber gate), ``diode`` (read-only
        one-way diode), ``cut`` (disabled/dashed), ``vuln`` (active CVE).
        """
        if svc == "AUDIT":
            return ("ok", "independent")
        mode = policy.service_modes[svc]
        if svc == "LOG" and mode == "normal" and inc["loggerVulnActive"]:
            return ("vuln", "CVE-2026-0042")
        if svc == "LOG" and mode == "normal" and inc["loggerPatched"]:
            return ("ok", "PATCHED · 1.4.3")
        status, label = TOPOLOGY[svc][mode]
        percent = policy.rollouts.get(svc)
        if percent is not None and mode != "normal":
            label = f"{percent}% restored"
        return (status, label)

    def close(self) -> None:
        self.cancel_sequences()
        self.engine.stop()
        self.store.close()


def make_handler(ctx: AppContext) -> type[BaseHTTPRequestHandler]:
    """Build an HTTP request handler class bound to one AppContext."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:  # pragma: no cover
            if os.environ.get("RESILIENCE_QUIET_HTTP") != "1":
                super().log_message(fmt, *args)

        def _send_json(self, payload: dict[str, Any], status: int = 200) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            try:
                parsed = json.loads(raw.decode("utf-8"))
                return parsed if isinstance(parsed, dict) else {}
            except (UnicodeDecodeError, json.JSONDecodeError):
                return {}

        def _serve_static(self, rel_path: str) -> None:
            if rel_path in ("", "/", "/index.html"):
                self._send_bytes(ctx.render_index().encode("utf-8"), "text/html; charset=utf-8")
                return
            candidate = (STATIC_DIR / rel_path.lstrip("/")).resolve()
            if not str(candidate).startswith(str(STATIC_DIR.resolve())) or not candidate.is_file():
                self._send_json({"error": "Not found"}, status=404)
                return
            self._send_file(candidate)

        def _send_file(self, candidate: Path) -> None:
            mime, _ = mimetypes.guess_type(str(candidate))
            self._send_bytes(candidate.read_bytes(), mime or "application/octet-stream")

        def _send_bytes(self, data: bytes, mime: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)

            if path == "/api/state":
                self._send_json(ctx.build_state())
                return

            if path == "/api/metrics":
                service = (qs.get("service") or ["ALL"])[0]
                cohort = (qs.get("cohort") or ["all"])[0]
                limit = int((qs.get("limit") or ["70"])[0])
                self._send_json(
                    {
                        "metrics": ctx.store.compute_metrics(window_seconds=60.0),
                        "events": ctx.store.recent_events(
                            limit=limit, service=service, cohort=cohort
                        ),
                        "transactions": ctx.store.recent_transactions(limit=25),
                    }
                )
                return

            if path == "/api/recovery/summary":
                summary = ctx.store.recovery_summary(**ctx.incident.summary_inputs())
                self._send_json(summary)
                return

            if path == "/brand/icon":
                icon = icon_file()
                if icon is None:
                    self._send_json({"error": "Not found"}, status=404)
                else:
                    self._send_file(icon)
                return

            self._serve_static(path)

        def do_POST(self) -> None:
            body = self._read_json()
            with ctx.lock:
                self._handle_post(urlparse(self.path).path, body)

        def _handle_post(self, path: str, body: dict[str, Any]) -> None:
            if path == "/api/pipeline/detect":
                try:
                    baseline = ctx.store.compute_metrics(window_seconds=60.0)["errorRate"]
                    inc = ctx.incident.detect_vulnerability(baseline_error_rate=baseline)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=400)
                    return
                ctx.changes.restart()
                ctx.engine.record_logger_advisory_signal()
                self._send_json({"incident": inc, "state": ctx.build_state()})
                return

            if path == "/api/pipeline/triage":
                try:
                    inc = ctx.incident.start_triage()
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=400)
                    return
                ctx.engine.record_security_signal(
                    event_type="triage_started",
                    summary="Vulnerability applies to our software. Choose how to respond.",
                    bold="TRIAGE STARTED",
                    italic="not under active exploitation",
                    severity="warn",
                )
                self._send_json({"incident": inc, "state": ctx.build_state()})
                return

            if path == "/api/pipeline/authorize":
                try:
                    inc = ctx.incident.authorize()
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=400)
                    return
                ctx.policy.tighten_all(("AUTH", "XFER", "ACCT", "RPT", "AI"), "degraded")
                ctx.engine.record_security_signal(
                    event_type="operating_mode_changed",
                    summary="Operations manager authorized degraded mode",
                    bold="DEGRADED MODE",
                    italic="human authorization — LOG stays on demo_logger until someone changes its flag",
                    severity="warn",
                )
                self._send_json({"incident": inc, "state": ctx.build_state()})
                return

            if path == "/api/pipeline/automate":
                try:
                    inc = ctx.incident.automate()
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=400)
                    return
                ctx.start_automated_reaction()
                self._send_json({"incident": inc, "state": ctx.build_state()})
                return

            if path == "/api/pipeline/recover":
                if ctx.reaction_state()["active"] or ctx.ramp_state()["active"]:
                    self._send_json(
                        {"error": "A timed sequence is still running. Wait for it to finish."},
                        status=400,
                    )
                    return
                retry = ctx.ramp_state()["status"] == "rolled_back"
                try:
                    if retry:
                        inc = ctx.incident.snapshot()
                    else:
                        inc, stage = ctx.incident.recover()
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=400)
                    return
                if inc["recoveryStageIndex"] == 0:
                    ctx.speed_up_traffic()
                if not retry:
                    ctx.engine.record_security_signal(
                        event_type="recovery_stage_started",
                        summary=stage,
                        bold="RECOVERY",
                        italic="advanced by the operator",
                        severity="audit",
                    )
                    if ctx.incident.on_last_recovery_stage():
                        # LOG must not return on the vulnerable build.
                        ctx.incident.patch_logger()
                        ctx.engine.record_security_signal(
                            event_type="dependency_patched",
                            summary=f"demo_logger@1.4.2 replaced by {PATCHED_LOGGER} and redeployed",
                            bold="PATCHED",
                            italic="simulated manual fix · DEMO-CVE-2026-0042 no longer applies",
                            severity="ok",
                        )
                ctx.start_ramp(inc["recoveryStageIndex"])
                self._send_json(
                    {
                        "incident": ctx.incident.snapshot(),
                        "summary": ctx.store.recovery_summary(**ctx.incident.summary_inputs()),
                        "state": ctx.build_state(),
                    }
                )
                return

            if path == "/api/incident/clear":
                try:
                    inc = ctx.incident.clear_threat()
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=400)
                    return
                ctx.clear_containment()
                ctx.engine.record_security_signal(
                    event_type="security_incident_cleared",
                    summary="Threat signal cleared. Event history kept. SCAN resumed.",
                    bold="SIGNAL CLEARED",
                    italic="this is not Reset — the log is still here",
                    severity="audit",
                )
                self._send_json({"incident": inc, "state": ctx.build_state()})
                return

            if path == "/api/flags":
                service = str(body.get("service", "")).upper()
                variation = str(body.get("variation", "")).lower()
                try:
                    ctx.policy.set_flag(service, variation)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=400)
                    return
                ctx.engine.record_security_signal(
                    event_type="flag_changed",
                    summary=f"{FLAG_KEYS[service]} set to {variation}",
                    bold=f"FLAG · {service} {variation.upper()}",
                    italic="one-off change from the Controls tab",
                    severity="audit" if variation == "normal" else "warn",
                )
                self._send_json({"state": ctx.build_state()})
                return

            if path == "/api/flags/emergency-stop":
                engaged = body.get("engaged")
                if not isinstance(engaged, bool):
                    self._send_json({"error": "engaged must be true or false"}, status=400)
                    return
                ctx.policy.set_emergency_stop(engaged)
                ctx.engine.record_security_signal(
                    event_type="emergency_stop_changed",
                    summary=(
                        "Every service flag now serves its off variation: emergency"
                        if engaged
                        else "Service flags serve their own values again"
                    ),
                    bold=f"EMERGENCY STOP {'ENGAGED' if engaged else 'RELEASED'}",
                    italic=f"{OPERATIONS_KEY} {'off' if engaged else 'on'} · AUDIT has no flag",
                    severity="error" if engaged else "audit",
                )
                self._send_json({"state": ctx.build_state()})
                return

            if path == "/api/rate":
                rate = int(body.get("ratePerMin", 60))
                paused = bool(body.get("paused", False))
                cfg = ctx.engine.set_rate(rate, paused=paused)
                self._send_json({"traffic": cfg})
                return

            if path == "/api/reset":
                ctx.clear_containment()
                ctx.incident.reset()
                ctx.build_state()  # Notice the flags returning to normal, then forget it.
                ctx.changes.restart()
                ctx.store.reset()
                ctx.engine.seed_initial_events(count=6)
                self._send_json({"reset": True, "state": ctx.build_state()})
                return

            self._send_json({"error": "Not found"}, status=404)

    return Handler


def create_server(
    host: str = "127.0.0.1",
    port: int = DEFAULT_PORT,
    *,
    db_path: str = DEFAULT_DB,
    seed_events: int = 8,
    start_worker: bool = True,
    time_scale: float = 1.0,
    ctx: AppContext | None = None,
) -> tuple[ThreadingHTTPServer, AppContext]:
    """Create the HTTP server and wired AppContext. 902 passes its own ctx."""
    ctx = ctx or AppContext(db_path=db_path, time_scale=time_scale)
    if seed_events > 0:
        ctx.engine.seed_initial_events(count=seed_events)
    if start_worker:
        ctx.engine.start()
    httpd = ThreadingHTTPServer((host, port), make_handler(ctx))
    return httpd, ctx


def main() -> None:  # pragma: no cover
    port = int(os.environ.get("PORT", str(DEFAULT_PORT)))
    host = os.environ.get("HOST", "127.0.0.1")
    httpd, ctx = create_server(host=host, port=port)
    print(f"ResilienceBank 901-base listening on http://{host}:{port}/")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping ResilienceBank 901-base…")
    finally:
        httpd.server_close()
        ctx.close()


if __name__ == "__main__":  # pragma: no cover
    main()
