"""Stubbed AI transaction analysis service for ResilienceBank.

LaunchDarkly insertion point (Phase 2b — Agent Management):
In v1 (901-base and initial 902-mitigation), this service uses a deterministic
local stub so the demo runs offline with zero LLM credentials. In Phase 2b,
``analyze_transaction`` evaluates the ``transaction-analysis-agent`` Agent
Management configuration so model, instructions, and permitted tools switch
automatically between Normal and Degraded variations.

Agent Management:
https://launchdarkly.com/docs/home/ai-configs
"""

from __future__ import annotations

import random
from typing import Any


class StubAIAnalyzer:
    """Simulates transaction risk scoring and mode-aware tool permissions."""

    def config_for_mode(self, effective_mode: str) -> dict[str, Any]:
        """Describe the active stubbed AI posture for the dashboard."""
        if effective_mode == "normal":
            return {
                "configKey": "transaction-analysis-agent (stub)",
                "variation": "normal-standard",
                "model": "stub-analyst-primary",
                "tools": ["read_balance", "score_risk", "auto_clear_transfer"],
                "autonomousActions": True,
            }
        return {
            "configKey": "transaction-analysis-agent (stub)",
            "variation": "degraded-readonly",
            "model": "stub-analyst-conservative",
            "tools": ["read_balance", "score_risk"],
            "autonomousActions": False,
        }

    def analyze_transaction(
        self,
        *,
        customer: dict[str, Any],
        amount: float,
        effective_mode: str,
        cyber_incident_active: bool,
        rng: random.Random,
    ) -> dict[str, Any]:
        """Run one synthetic AI risk analysis pass."""
        cfg = self.config_for_mode(effective_mode)

        # Under an unmitigated cyber incident in Normal mode, stubbed AI suffers
        # timeouts/failures; Degraded mode stabilizes it with read-only scope.
        fail_prob = 0.24 if (cyber_incident_active and effective_mode == "normal") else 0.02
        if rng.random() < fail_prob:
            return {
                "ok": False,
                "config": cfg,
                "riskScore": None,
                "recommendation": "analysis_timeout",
                "reason": "upstream congestion during active incident",
            }

        elevated = customer["tier"] in ("large", "vip")
        base_risk = 0.18 + (0.25 if amount >= 1000 else 0.0) + (0.15 if elevated else 0.0)
        if cyber_incident_active:
            base_risk += 0.28
        risk_score = round(min(0.99, base_risk + rng.uniform(-0.08, 0.12)), 2)

        if effective_mode == "normal":
            rec = "auto-cleared" if risk_score < 0.65 else "flagged for review"
            reason = "standard model; automated actions enabled"
        else:
            rec = "read-only advisory (human approval required)"
            reason = "degraded variation; autonomous actions disabled"

        return {
            "ok": True,
            "config": cfg,
            "riskScore": risk_score,
            "recommendation": rec,
            "reason": reason,
        }
