"""Diagnostic logging adapter and independent essential audit logger.

LaunchDarkly insertion point (902-mitigation & 903-zero-day):
``demo_logger`` represents a fictional optional dependency gated by the
``log-service-mode`` flag: ``normal`` keeps it, ``degraded`` and ``emergency``
route to a no-op. ``audit_logger`` is completely independent and must never be
disabled by diagnostic-logging changes.

Feature flags — kill switch pattern:
https://launchdarkly.com/docs/home/flags
"""

from __future__ import annotations

from typing import Any

from incident import FICTIONAL_LOGGER_ADVISORY, PATCHED_LOGGER
from store import ResilienceStore


class LoggingAdapter:
    """Separates optional diagnostic logging from essential compliance auditing."""

    def __init__(self, store: ResilienceStore) -> None:
        self._store = store

    def write_diagnostic(
        self,
        *,
        implementation: str,
        mode: str,
        customer_key: str,
        tier: str,
        message: str,
        vuln_active: bool = False,
        patched: bool = False,
    ) -> dict[str, Any]:
        """Emit an optional diagnostic log through the selected implementation."""
        if implementation == "safe-fallback":
            return {
                "logger": "safe-fallback (noop)",
                "emitted": False,
                "status": "contained",
                "summary": f"Diagnostic log suppressed via safe-fallback ({message})",
            }

        if implementation == "replacement":
            logger_name = "safe_logger@2.0.0"
            severity = "info"
            summary = f"{logger_name}: {message}"
        else:
            logger_name = PATCHED_LOGGER if patched else FICTIONAL_LOGGER_ADVISORY["package"]
            severity = "warn" if vuln_active else "info"
            summary = (
                f"{logger_name} [VULNERABLE DEMO-CVE-2026-0042]: {message}"
                if vuln_active
                else f"{logger_name}: {message}"
            )

        self._store.record_event(
            service="LOG",
            event_type="diagnostic_log",
            severity=severity,
            customer_key=customer_key,
            tier=tier,
            mode=mode,
            summary=summary,
            detail={
                "logger": logger_name,
                "implementation": implementation,
                "vulnerable": vuln_active and implementation == "existing",
            },
        )
        return {
            "logger": logger_name,
            "emitted": True,
            "status": "vulnerable" if (vuln_active and implementation == "existing") else "ok",
            "summary": summary,
        }

    def write_audit(
        self,
        *,
        service: str,
        customer_key: str,
        tier: str,
        mode: str,
        action: str,
        details: str,
        emit_feed_event: bool = True,
    ) -> int:
        """Write an essential compliance audit record (always enabled)."""
        audit_id = self._store.record_audit(
            service=service,
            customer_key=customer_key,
            tier=tier,
            action=action,
            details=details,
        )
        if emit_feed_event:
            self._store.record_event(
                service="AUDIT",
                event_type="audit_recorded",
                severity="audit",
                customer_key=customer_key,
                tier=tier,
                mode=mode,
                summary=f"{action} — {details}",
                detail={"auditId": audit_id, "originService": service},
            )
        return audit_id
