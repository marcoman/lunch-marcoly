"""Synthetic multi-service transaction and event generator for ResilienceBank.

Generates continuous activity across AUTH, XFER, ACCT, RPT, AI, LOG, and
independent AUDIT services. All customers, balances, transfers, and security
alerts are synthetic.
"""

from __future__ import annotations

import random
import threading
import time
from typing import Any

from ai_stub import StubAIAnalyzer
from incident import FICTIONAL_LOGGER_ADVISORY, SCANNER_NAME, IncidentSimulator
from logging_adapter import LoggingAdapter
from policy_engine import PolicyEngine, PolicySnapshot
from store import ResilienceStore

SERVICES = ("AUTH", "XFER", "ACCT", "RPT", "AI", "LOG", "AUDIT")

# Findings the scanner sees that are not in this company's SBOM. They keep SCAN
# visibly busy without declaring a vulnerability in our software.
SCAN_NOISE = (
    ("DEMO-CVE-2024-1001", "libwebp-demo", "package not in our SBOM"),
    ("DEMO-CVE-2025-2208", "curl-demo", "package not in our SBOM"),
    ("DEMO-CVE-2023-8810", "openssl-demo", "our version is safe"),
)


def build_customer_pool() -> list[dict[str, Any]]:
    """Build a deterministic synthetic customer pool across tiers and balance buckets."""
    specs = [
        ("cust-001", "Ava Patel", "vip", 185000),
        ("cust-002", "Marcus Chen", "vip", 240000),
        ("cust-003", "Elena Rostova", "vip", 95000),
        ("cust-004", "Devon Brooks", "large", 42000),
        ("cust-005", "Nadia Okafor", "large", 28500),
        ("cust-006", "Liam Gallagher", "large", 15400),
        ("cust-007", "Sofia Alvarez", "large", 11200),
        ("cust-008", "Noah Kim", "large", 6800),
        ("cust-009", "Priya Nair", "standard", 3400),
        ("cust-010", "Jordan Reyes", "standard", 2150),
        ("cust-011", "Hannah Park", "standard", 1450),
        ("cust-012", "Owen Wright", "standard", 920),
        ("cust-013", "Chloe Bennett", "standard", 780),
        ("cust-014", "Lucas Silva", "standard", 640),
        ("cust-015", "Maya Lin", "standard", 490),
        ("cust-016", "Ethan Morales", "standard", 310),
        ("cust-017", "Zoe Carter", "standard", 180),
        ("cust-018", "Samir Haddad", "standard", 1250),
        ("cust-019", "Grace Mbeki", "standard", 2780),
        ("cust-020", "Theo Lindqvist", "standard", 560),
    ]
    pool: list[dict[str, Any]] = []
    for key, name, tier, balance in specs:
        pool.append(
            {
                "kind": "customer",
                "key": key,
                "name": name,
                "tier": tier,
                "accountBalance": balance,
                "balanceBucket": "over-1000" if balance >= 1000 else "under-1000",
            }
        )
    return pool


class SimulationEngine:
    """Runs background synthetic banking traffic and enforces PolicyEngine decisions."""

    def __init__(
        self,
        *,
        store: ResilienceStore,
        policy: PolicyEngine,
        incident: IncidentSimulator,
        logger_adapter: LoggingAdapter,
        ai_analyzer: StubAIAnalyzer,
        seed: int | None = None,
        customers: list[dict[str, Any]] | None = None,
    ) -> None:
        self.store = store
        self.policy = policy
        self.incident = incident
        self.logger_adapter = logger_adapter
        self.ai_analyzer = ai_analyzer
        self._rng = random.Random(seed)
        self._customers = customers or build_customer_pool()

        self._lock = threading.Lock()
        self._rate_per_min: int = 60
        self._paused: bool = False
        self._last_customer: dict[str, Any] = dict(self._customers[0])
        self._last_service_note: dict[str, str] = {s: "Ready" for s in SERVICES}
        cve, pkg, why = SCAN_NOISE[0]
        self._last_scan_notice: dict[str, str] = {
            "cve": cve,
            "package": pkg,
            "reason": why,
            "scanner": f"{SCANNER_NAME} (fictional)",
        }
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Start the background event generator thread."""
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop, name="resiliencebank-sim", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        """Stop the background event generator thread."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    def set_rate(self, rate_per_min: int, paused: bool = False) -> dict[str, Any]:
        """Update synthetic traffic rate (events/min) or pause generation."""
        clamped = max(10, min(240, int(rate_per_min)))
        with self._lock:
            self._rate_per_min = clamped
            self._paused = bool(paused)
            return {"ratePerMin": self._rate_per_min, "paused": self._paused}

    def traffic_config(self) -> dict[str, Any]:
        with self._lock:
            return {"ratePerMin": self._rate_per_min, "paused": self._paused}

    def sample_size(self) -> int:
        return len(self._customers)

    def last_customer(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._last_customer)

    def last_service_notes(self) -> dict[str, str]:
        with self._lock:
            return dict(self._last_service_note)

    def last_scan_notice(self) -> dict[str, str]:
        with self._lock:
            return dict(self._last_scan_notice)

    def _note_service(self, service: str, note: str) -> None:
        with self._lock:
            self._last_service_note[service] = note

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            with self._lock:
                paused = self._paused
                rate = self._rate_per_min
            if paused:
                self._stop_event.wait(0.25)
                continue
            self.step_once()
            interval = max(0.15, 60.0 / float(rate))
            self._stop_event.wait(interval)

    def seed_initial_events(self, count: int = 8) -> None:
        """Populate a few baseline events so the dashboard is live on first paint."""
        for _ in range(count):
            self.step_once()

    def step_once(self, forced_service: str | None = None) -> dict[str, Any]:
        """Generate and process one synthetic service event."""
        customer = self._rng.choice(self._customers)
        with self._lock:
            self._last_customer = dict(customer)

        if forced_service is None and self.incident.pipeline_stage() == "scan" and self._rng.random() < 0.22:
            self._emit_scan_noise()

        snap = self.policy.evaluate(customer)
        cyber = self.incident.is_cyber_active()
        vuln = self.incident.is_logger_vuln_active()

        service = forced_service or self._rng.choices(
            population=["XFER", "AUTH", "ACCT", "RPT"],
            weights=[0.42, 0.30, 0.18, 0.10],
            k=1,
        )[0]

        if service == "XFER":
            result = self._handle_transfer(customer, snap, cyber, vuln)
        elif service == "AUTH":
            result = self._handle_auth(customer, snap, cyber)
        elif service == "ACCT":
            result = self._handle_balance_query(customer, snap, cyber)
        else:
            result = self._handle_report(customer, snap, cyber)

        # Elevated vigilance: Large and VIP customers are automatically timed,
        # audited, and flagged in the independent audit trail.
        if customer["tier"] in ("large", "vip"):
            self.logger_adapter.write_audit(
                service=service,
                customer_key=customer["key"],
                tier=customer["tier"],
                mode=snap.service_modes[service],
                action=f"Elevated cohort vigilance ({customer['tier'].upper()})",
                details=f"{result['summary']} ({result['durationMs']} ms)",
                emit_feed_event=True,
            )
            self._note_service("AUDIT", f"Auto-audited {customer['tier'].upper()} {customer['key']}")

        return result

    def _handle_transfer(
        self,
        customer: dict[str, Any],
        snap: PolicySnapshot,
        cyber: bool,
        vuln: bool,
    ) -> dict[str, Any]:
        mode = snap.service_modes["XFER"]
        limit = snap.transfer_limit
        elevated = customer["tier"] in ("large", "vip")
        if elevated:
            amount = round(self._rng.uniform(400.0, 4500.0), 2)
        else:
            amount = round(self._rng.uniform(45.0, 1400.0), 2)
        high_value = amount >= limit

        # Simulated latency and error behavior:
        # In Normal mode during an unmitigated cyber incident, errors & latency spike.
        # In Degraded mode, throttling/controls stabilize operational health.
        if cyber and mode == "normal":
            duration_ms = self._rng.randint(280, 960)
            error_prob = 0.28
        elif cyber and mode == "degraded":
            duration_ms = self._rng.randint(90, 210)
            error_prob = 0.03
        else:
            duration_ms = self._rng.randint(35, 130)
            error_prob = 0.01

        if mode == "emergency":
            outcome = "disabled"
            severity = "error"
            reason = "transfers disabled in emergency containment"
            summary = f"Transfer ${amount:,.2f} blocked"
        elif self._rng.random() < error_prob:
            outcome = "error"
            severity = "error"
            reason = "transaction engine error under active incident load"
            summary = f"Transfer ${amount:,.2f} failed"
        elif mode == "degraded":
            if high_value:
                outcome = "pending_approval"
                severity = "warn"
                reason = f"manual approval required (>= ${limit:,.0f} company limit)"
                summary = f"Transfer ${amount:,.2f} queued for approval"
            else:
                outcome = "verified"
                severity = "warn"
                reason = f"step-up verification applied (< ${limit:,.0f} limit)"
                summary = f"Transfer ${amount:,.2f} completed with verification"
        else:
            outcome = "completed"
            severity = "ok"
            reason = "standard processing" + self._ramp_note(snap, "XFER")
            summary = f"Transfer ${amount:,.2f} completed"

        self.store.record_transaction(
            customer_key=customer["key"],
            tier=customer["tier"],
            balance_bucket=customer["balanceBucket"],
            kind="transfer",
            amount=amount,
            mode=mode,
            duration_ms=duration_ms,
            outcome=outcome,
            reason=reason,
        )
        self.store.record_event(
            service="XFER",
            event_type=f"transaction_{outcome}",
            severity=severity,
            customer_key=customer["key"],
            tier=customer["tier"],
            mode=mode,
            summary=summary,
            detail={
                "amount": amount,
                "limit": limit,
                "highValue": high_value,
                "durationMs": duration_ms,
                "outcome": outcome,
                "reason": reason,
                "bold": f"${amount:,.2f}",
                "italic": reason,
            },
        )
        self._note_service("XFER", f"{outcome} (${amount:,.0f}, {duration_ms} ms)")

        # Optional diagnostic logger (Demo B target)
        log_res = self.logger_adapter.write_diagnostic(
            implementation=snap.logging_implementation,
            mode=snap.service_modes["LOG"],
            customer_key=customer["key"],
            tier=customer["tier"],
            message=f"xfer={outcome} amount=${amount:,.2f} cust={customer['key']}",
            vuln_active=vuln,
            patched=self.incident.is_logger_patched(),
        )
        self._note_service("LOG", f"{log_res['logger']} ({log_res['status']})")

        # Stubbed AI analysis on high-value, elevated-tier, or sampled transfers
        if high_value or elevated or self._rng.random() < 0.35:
            ai_mode = snap.service_modes["AI"]
            ai_res = self.ai_analyzer.analyze_transaction(
                customer=customer,
                amount=amount,
                effective_mode=ai_mode,
                cyber_incident_active=cyber,
                rng=self._rng,
            )
            if ai_res["ok"]:
                ai_sev = "warn" if ai_mode != "normal" else "ok"
                ai_sum = (
                    f"AI score {ai_res['riskScore']:.2f} on ${amount:,.2f} -> "
                    f"{ai_res['recommendation']}"
                )
                ai_ev = "ai_analysis_completed"
            else:
                ai_sev = "error"
                ai_sum = f"AI analysis failed on ${amount:,.2f}"
                ai_ev = "ai_analysis_failed"

            self.store.record_event(
                service="AI",
                event_type=ai_ev,
                severity=ai_sev,
                customer_key=customer["key"],
                tier=customer["tier"],
                mode=ai_mode,
                summary=ai_sum,
                detail={
                    "amount": amount,
                    "riskScore": ai_res["riskScore"],
                    "variation": ai_res["config"]["variation"],
                    "autonomousActions": ai_res["config"]["autonomousActions"],
                    "bold": f"score {ai_res['riskScore']:.2f}" if ai_res["ok"] else "AI TIMEOUT",
                    "italic": ai_res["reason"],
                },
            )
            self._note_service("AI", ai_res["config"]["variation"])

        return {"service": "XFER", "summary": summary, "durationMs": duration_ms, "outcome": outcome}

    def _handle_auth(
        self,
        customer: dict[str, Any],
        snap: PolicySnapshot,
        cyber: bool,
    ) -> dict[str, Any]:
        mode = snap.service_modes["AUTH"]
        timeout_min = snap.session_timeout_min
        # Shorter timeouts (30m -> 5m -> 2m) mean more expiries, and people log back on.
        if mode == "emergency":
            weights = [0.42, 0.05, 0.10, 0.43]
        elif mode == "degraded":
            weights = [0.48, 0.07, 0.10, 0.35]
        else:
            weights = [0.48, 0.24, 0.18, 0.10]

        action = self._rng.choices(
            population=["logon", "logoff", "account_create", "session_timeout"],
            weights=weights,
            k=1,
        )[0]
        duration_ms = self._rng.randint(25, 190 if (cyber and mode == "normal") else 95)

        if action == "logon":
            if mode == "emergency":
                severity = "warn"
                reason = "forced re-authentication + hardware MFA in emergency mode"
                summary = f"Logon challenged for {customer['name']}"
            elif mode == "degraded":
                severity = "warn"
                reason = "step-up MFA enforced in degraded mode"
                summary = f"Logon verified (step-up MFA) for {customer['name']}"
            elif cyber:
                severity = "error" if self._rng.random() < 0.25 else "ok"
                reason = (
                    "anomalous credential burst detected"
                    if severity == "error"
                    else "standard logon (no step-up active)"
                )
                summary = (
                    f"Logon anomaly on {customer['name']}"
                    if severity == "error"
                    else f"Logon succeeded for {customer['name']}"
                )
            else:
                severity = "ok"
                reason = f"standard session ({timeout_min}m idle timeout)" + self._ramp_note(snap, "AUTH")
                summary = f"Logon succeeded for {customer['name']}"
        elif action == "logoff":
            severity = "ok"
            reason = "session closed cleanly"
            summary = f"Logoff recorded for {customer['name']}"
        elif action == "account_create":
            if mode == "emergency":
                severity = "error"
                reason = "new account creation disabled in emergency mode"
                summary = f"Account creation blocked ({customer['key']})"
            elif mode == "degraded":
                severity = "warn"
                reason = "account creation queued for manual identity review"
                summary = f"Account creation queued ({customer['key']})"
            else:
                severity = "ok"
                reason = "instant onboarding enabled"
                summary = f"Account created ({customer['key']})"
        else:  # session_timeout
            severity = "warn" if mode != "normal" else "info"
            reason = f"idle timeout tightened to {timeout_min}m" if mode != "normal" else "standard 30m idle timeout"
            summary = f"Session timed out for {customer['name']}"

        self.store.record_event(
            service="AUTH",
            event_type=f"auth_{action}",
            severity=severity,
            customer_key=customer["key"],
            tier=customer["tier"],
            mode=mode,
            summary=summary,
            detail={
                "action": action,
                "timeoutMin": timeout_min,
                "durationMs": duration_ms,
                "bold": action.upper(),
                "italic": reason,
            },
        )
        self._note_service("AUTH", f"{action} (timeout {timeout_min}m)")
        return {"service": "AUTH", "summary": summary, "durationMs": duration_ms, "outcome": action}

    def _handle_contact_update(
        self, customer: dict[str, Any], snap: PolicySnapshot
    ) -> dict[str, Any]:
        """Write to an account. This is what read-only mode refuses.

        It is not a money movement, so it stays out of the transaction metrics.
        """
        mode = snap.service_modes["ACCT"]
        duration_ms = self._rng.randint(20, 80)
        if mode == "normal":
            outcome, severity = "completed", "ok"
            summary = f"Contact details updated for {customer['name']}"
            reason = "account writes enabled" + self._ramp_note(snap, "ACCT")
        else:
            outcome, severity = "refused", "warn"
            summary = f"Contact update refused for {customer['name']}"
            reason = f"accounts are read-only in {mode} mode"
        self.store.record_event(
            service="ACCT",
            event_type="contact_update",
            severity=severity,
            customer_key=customer["key"],
            tier=customer["tier"],
            mode=mode,
            summary=summary,
            detail={
                "outcome": outcome,
                "durationMs": duration_ms,
                "bold": "UPDATED" if outcome == "completed" else "READ-ONLY",
                "italic": reason,
            },
        )
        self._note_service("ACCT", f"contact update {outcome}")
        return {"service": "ACCT", "summary": summary, "durationMs": duration_ms, "outcome": outcome}

    def _handle_balance_query(
        self,
        customer: dict[str, Any],
        snap: PolicySnapshot,
        cyber: bool,
    ) -> dict[str, Any]:
        if self._rng.random() < 0.4:
            return self._handle_contact_update(customer, snap)
        mode = snap.service_modes["ACCT"]
        duration_ms = self._rng.randint(15, 70 if mode != "normal" else (240 if cyber else 65))
        summary = f"Balance query (${customer['accountBalance']:,.0f}, {customer['balanceBucket']})"
        reason = "essential read-only operation, available in every mode"
        if mode != "normal":
            reason = f"balances stay available while ACCT is {mode}"

        self.store.record_transaction(
            customer_key=customer["key"],
            tier=customer["tier"],
            balance_bucket=customer["balanceBucket"],
            kind="balance_query",
            amount=0.0,
            mode=mode,
            duration_ms=duration_ms,
            outcome="completed",
            reason=reason,
        )
        self.store.record_event(
            service="ACCT",
            event_type="balance_viewed",
            severity="ok",
            customer_key=customer["key"],
            tier=customer["tier"],
            mode=mode,
            summary=summary,
            detail={
                "balanceBucket": customer["balanceBucket"],
                "durationMs": duration_ms,
                "bold": customer["balanceBucket"],
                "italic": reason,
            },
        )
        self._note_service("ACCT", f"read ok ({duration_ms} ms)")
        return {"service": "ACCT", "summary": summary, "durationMs": duration_ms, "outcome": "completed"}

    def _handle_report(
        self,
        customer: dict[str, Any],
        snap: PolicySnapshot,
        cyber: bool,
    ) -> dict[str, Any]:
        mode = snap.service_modes["RPT"]
        duration_ms = self._rng.randint(40, 160)
        if mode == "emergency":
            severity = "error"
            summary = "Analytical report blocked"
            reason = "reporting disabled in emergency mode"
        elif mode == "degraded":
            severity = "warn"
            summary = "Essential summary report served"
            reason = "full analytical exports restricted during incident"
        elif cyber:
            severity = "warn"
            summary = "Full report served (degraded latency)"
            duration_ms = self._rng.randint(350, 780)
            reason = "unthrottled export competing with incident traffic"
        else:
            severity = "ok"
            summary = "Full analytical report generated"
            reason = "standard reporting enabled" + self._ramp_note(snap, "RPT")

        self.store.record_event(
            service="RPT",
            event_type="report_requested",
            severity=severity,
            customer_key=customer["key"],
            tier=customer["tier"],
            mode=mode,
            summary=summary,
            detail={
                "durationMs": duration_ms,
                "bold": "ESSENTIAL ONLY" if mode == "degraded" else ("BLOCKED" if mode == "emergency" else "FULL"),
                "italic": reason,
            },
        )
        self._note_service("RPT", mode)
        return {"service": "RPT", "summary": summary, "durationMs": duration_ms, "outcome": mode}

    @staticmethod
    def _ramp_note(snap: PolicySnapshot, service: str) -> str:
        """Mark customers that a recovery ramp has already restored."""
        percent = snap.rollouts.get(service)
        restored = percent is not None and snap.service_modes[service] == "normal"
        return f" · restored early ({percent}% rollout)" if restored else ""

    def _emit_scan_noise(self) -> None:
        """Record one scanned finding that does not apply to this software."""
        cve, package, why = self._rng.choice(SCAN_NOISE)
        with self._lock:
            self._last_scan_notice = {
                "cve": cve,
                "package": package,
                "reason": why,
                "scanner": f"{SCANNER_NAME} (fictional)",
            }
        self.record_security_signal(
            event_type="scan_not_applicable",
            summary=f"{SCANNER_NAME} saw {cve} in {package}",
            bold=cve,
            italic=f"{why} — not a vulnerability in our software",
            severity="info",
        )
        self._note_service("SEC", f"SCAN {cve} not applicable")

    def record_security_signal(self, event_type: str, summary: str, bold: str, italic: str, severity: str = "error") -> None:
        """Record a synthetic SEC feed event and an independent audit entry."""
        snap = self.policy.evaluate(None)
        self.store.record_event(
            service="SEC",
            event_type=event_type,
            severity=severity,
            customer_key="system",
            tier="system",
            mode=snap.effective_mode,
            summary=summary,
            detail={"bold": bold, "italic": italic},
        )
        self.logger_adapter.write_audit(
            service="SEC",
            customer_key="system",
            tier="system",
            mode=snap.effective_mode,
            action=event_type,
            details=f"{summary} ({italic})",
            emit_feed_event=False,
        )

    def record_logger_advisory_signal(self) -> None:
        """Emit the fictional SBOM -> scanner -> DEMO-CVE lineage."""
        adv = FICTIONAL_LOGGER_ADVISORY
        summary = (
            f"{adv['sbomFormat']} -> {adv['scanner']} matched {adv['package']} "
            f"in {adv['image']} · {adv['region']}/{adv['cluster']} "
            f"({adv['cve']}, CVSS {adv['cvss']} {adv['severity']})"
        )
        self.record_security_signal(
            event_type="logger_vulnerability_detected",
            summary=summary,
            bold=f"{adv['cve']} · CVSS {adv['cvss']}",
            italic=adv["recommendedAction"],
            severity="error",
        )
