"""Unit and HTTP smoke tests for ResilienceBank 901-base (stdlib only)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

os.environ["RESILIENCE_QUIET_HTTP"] = "1"

from ai_stub import StubAIAnalyzer
from brand import DEFAULTS, icon_file, load_brand
from engine import SimulationEngine
from incident import FICTIONAL_LOGGER_ADVISORY, IncidentSimulator
from logging_adapter import LoggingAdapter
from policy_engine import PolicyEngine
from server import create_server
from store import ResilienceStore


CUSTOMERS = [{"key": f"cust-{n:03d}", "tier": "standard"} for n in range(1, 21)]


class PolicyEngineTests(unittest.TestCase):
    def test_service_flags_derive_the_operating_mode(self) -> None:
        pe = PolicyEngine()
        snap = pe.evaluate(CUSTOMERS[0])
        self.assertEqual(snap.effective_mode, "normal")
        self.assertEqual(snap.transfer_limit, 1000.0)
        self.assertEqual(snap.logging_implementation, "existing")
        self.assertEqual(snap.session_timeout_min, 30)

        pe.set_flag("AUTH", "degraded")
        snap = pe.evaluate()
        self.assertEqual(snap.effective_mode, "degraded")
        self.assertEqual(snap.session_timeout_min, 5)
        self.assertEqual(snap.service_modes["XFER"], "normal")

        # Containment never loosens a one-off emergency setting.
        pe.set_flag("XFER", "emergency")
        pe.tighten("XFER", "degraded")
        self.assertEqual(pe.evaluate().service_modes["XFER"], "emergency")

        for service, variation in (("AUDIT", "degraded"), ("AUTH", "invalid")):
            with self.assertRaises(ValueError):
                pe.set_flag(service, variation)

    def test_emergency_stop_is_a_prerequisite(self) -> None:
        pe = PolicyEngine()
        pe.set_emergency_stop(True)
        snap = pe.evaluate(CUSTOMERS[0])
        self.assertEqual(set(snap.service_modes.values()), {"emergency"})
        self.assertEqual(set(snap.reasons.values()), {"PREREQUISITE_FAILED"})
        self.assertIn("independent", snap.capabilities["AUDIT"])
        pe.set_emergency_stop(False)
        self.assertEqual(pe.evaluate().effective_mode, "normal")

    def test_local_floor_cannot_be_loosened_by_a_flag(self) -> None:
        pe = PolicyEngine()
        pe.set_local_floor("degraded")
        pe.set_flag("AUTH", "normal")
        self.assertEqual(pe.evaluate().service_modes["AUTH"], "degraded")
        pe.set_flag("AUTH", "emergency")
        self.assertEqual(pe.evaluate().service_modes["AUTH"], "emergency")

    def test_rollout_buckets_are_exact_and_sticky(self) -> None:
        pe = PolicyEngine()
        for service in ("AUTH", "XFER"):
            pe.set_flag(service, "degraded")
            restored: set[str] = set()
            for percent, expected in ((5, 1), (10, 2), (20, 4), (50, 10), (100, 20)):
                pe.set_rollout(service, percent)
                now = {
                    c["key"] for c in CUSTOMERS if pe.evaluate(c).service_modes[service] == "normal"
                }
                self.assertEqual(len(now), expected)
                self.assertTrue(restored <= now)
                restored = now


class BrandTests(unittest.TestCase):
    def test_defaults_and_icon_containment(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bank.json"
            self.assertEqual(load_brand(path), DEFAULTS)
            path.write_text("not json")
            self.assertEqual(load_brand(path), DEFAULTS)

            (Path(tmp) / "logo.svg").write_text("<svg/>")
            path.write_text(json.dumps({"bankName": "Acme", "icon": "logo.svg", "accountCount": "many"}))
            brand = load_brand(path)
            self.assertEqual(brand["bankName"], "Acme")
            self.assertEqual(brand["accountCount"], DEFAULTS["accountCount"])
            self.assertIsNotNone(icon_file(path))

            for bad in ("../outside.svg", "/etc/hosts", "bank.json"):
                path.write_text(json.dumps({"icon": bad}))
                self.assertIsNone(icon_file(path))


class LoggingAndAuditTests(unittest.TestCase):
    def test_audit_remains_active_under_safe_fallback(self) -> None:
        store = ResilienceStore(":memory:")
        try:
            adapter = LoggingAdapter(store)
            diag = adapter.write_diagnostic(
                implementation="safe-fallback",
                mode="degraded",
                customer_key="cust-001",
                tier="vip",
                message="test",
                vuln_active=True,
            )
            self.assertFalse(diag["emitted"])
            self.assertEqual(diag["status"], "contained")

            audit_id = adapter.write_audit(
                service="XFER",
                customer_key="cust-001",
                tier="vip",
                mode="degraded",
                action="high_value_approval",
                details="queued",
            )
            self.assertGreater(audit_id, 0)
            self.assertEqual(store.audit_count(), 1)
            events = store.recent_events(service="AUDIT")
            self.assertEqual(len(events), 1)
        finally:
            store.close()


class SimulationEngineTests(unittest.TestCase):
    def test_services_cohorts_and_reset(self) -> None:
        store = ResilienceStore(":memory:")
        policy = PolicyEngine()
        inc = IncidentSimulator()
        adapter = LoggingAdapter(store)
        ai = StubAIAnalyzer()
        eng = SimulationEngine(
            store=store,
            policy=policy,
            incident=inc,
            logger_adapter=adapter,
            ai_analyzer=ai,
            seed=42,
        )
        try:
            for svc in ("AUTH", "XFER", "ACCT", "RPT"):
                eng.step_once(forced_service=svc)

            # Degraded transfers generate verification and approval outcomes
            policy.set_flag("XFER", "degraded")
            for _ in range(40):
                eng.step_once()
            noise = [
                ev
                for ev in store.recent_events(limit=80, service="SEC")
                if ev["event_type"] == "scan_not_applicable"
            ]
            self.assertGreater(len(noise), 0)
            self.assertIn("not a vulnerability", noise[0]["detail"]["italic"])

            for _ in range(15):
                eng.step_once(forced_service="XFER")
            metrics = store.compute_metrics(window_seconds=60.0)
            self.assertGreater(metrics["txCount"], 10)
            self.assertGreater(metrics["restrictedPct"], 0.0)

            # Elevated cohort filter only returns large/vip
            elevated = store.recent_events(limit=50, cohort="elevated")
            for ev in elevated:
                self.assertIn(ev["tier"], ("large", "vip"))

            # Reset wipes SQLite cleanly
            store.reset()
            self.assertEqual(store.audit_count(), 0)
            self.assertEqual(len(store.recent_events()), 0)
        finally:
            store.close()

    def test_read_only_accounts_and_mfa_metric(self) -> None:
        store = ResilienceStore(":memory:")
        policy = PolicyEngine()
        eng = SimulationEngine(
            store=store,
            policy=policy,
            incident=IncidentSimulator(),
            logger_adapter=LoggingAdapter(store),
            ai_analyzer=StubAIAnalyzer(),
            seed=7,
        )
        try:
            for mode, outcome, challenged in (("normal", "completed", 0.0), ("degraded", "refused", 100.0)):
                store.reset()
                policy.set_flag("ACCT", mode)
                policy.set_flag("AUTH", mode)
                for _ in range(40):
                    eng.step_once(forced_service="ACCT")
                    eng.step_once(forced_service="AUTH")
                events = store.recent_events(limit=80, service="ACCT")
                updates = [ev for ev in events if ev["event_type"] == "contact_update"]
                self.assertGreater(len(updates), 0)
                self.assertEqual({ev["detail"]["outcome"] for ev in updates}, {outcome})
                self.assertTrue(any(ev["event_type"] == "balance_viewed" for ev in events))
                self.assertEqual(store.compute_metrics()["mfaChallengePct"], challenged)
        finally:
            store.close()


class ServerHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.httpd, self.ctx = create_server(
            host="127.0.0.1",
            port=0,
            db_path=":memory:",
            seed_events=6,
            start_worker=False,
            time_scale=0.02,
        )
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2.0)
        self.ctx.close()

    def _wait_for(self, done, timeout: float = 5.0) -> dict:
        """Poll /api/state until done(state) is true."""
        deadline = time.time() + timeout
        while True:
            _, st = self._req("/api/state")
            if done(st):
                return st
            if time.time() > deadline:
                self.fail("Timed out waiting for a state change")
            time.sleep(0.01)

    def _contain(self) -> dict:
        for step in ("detect", "triage", "automate"):
            _, res = self._req(f"/api/pipeline/{step}", "POST", {})
        return res

    def _req(self, path: str, method: str = "GET", body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=data,
            method=method,
            headers={"Content-Type": "application/json"} if data is not None else {},
        )
        with urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_end_to_end_api_flow(self) -> None:
        # HTML index loads cleanly
        with urlopen(f"http://127.0.0.1:{self.port}/", timeout=5) as resp:
            html = resp.read().decode("utf-8")
            self.assertEqual(resp.status, 200)
            self.assertIn("LaunchDarkly · lab", html)
            self.assertIn("901-base[python]", html)

        status, st = self._req("/api/state")
        self.assertEqual(status, 200)
        self.assertEqual(st["policy"]["effectiveMode"], "normal")
        self.assertFalse(st["launchDarklyWired"])

        self.assertEqual(st["incident"]["pipeline"]["current"], "scan")
        self.assertTrue(st["incident"]["pipeline"]["actions"]["detect"])

        with self.assertRaises(HTTPError) as illegal:
            self._req("/api/pipeline/authorize", "POST", {})
        self.assertEqual(illegal.exception.code, 400)
        illegal.exception.close()

        _, detected = self._req("/api/pipeline/detect", "POST", {})
        self.assertEqual(detected["incident"]["pipeline"]["current"], "detected")
        self.assertEqual(detected["incident"]["advisory"]["cve"], FICTIONAL_LOGGER_ADVISORY["cve"])
        self.assertFalse(detected["incident"]["advisory"]["underActiveExploitation"])
        self.assertEqual(detected["state"]["policy"]["effectiveMode"], "normal")

        self._req("/api/pipeline/triage", "POST", {})
        _, authorized = self._req("/api/pipeline/authorize", "POST", {})
        self.assertEqual(authorized["incident"]["pipeline"]["current"], "mitigating")
        self.assertEqual(authorized["incident"]["pipeline"]["decision"], "human")
        self.assertEqual(authorized["state"]["policy"]["effectiveMode"], "degraded")
        self.assertEqual(authorized["state"]["policy"]["loggingImplementation"], "existing")

        _, cleared = self._req("/api/incident/clear", "POST", {})
        self.assertEqual(cleared["incident"]["pipeline"]["current"], "scan")
        self.assertEqual(cleared["state"]["policy"]["effectiveMode"], "normal")
        _, kept = self._req("/api/metrics?limit=20")
        self.assertGreater(len(kept["events"]), 0)

        automated = self._contain()
        self.assertEqual(automated["incident"]["pipeline"]["decision"], "automated")
        # Step 1 lands immediately: logger contained, AUTH not yet tightened.
        self.assertEqual(automated["state"]["policy"]["loggingImplementation"], "safe-fallback")
        self.assertEqual(automated["state"]["policy"]["serviceModes"]["AUTH"], "normal")

        final_state = self._wait_for(lambda st: st["reaction"]["step"] >= 3)
        self.assertEqual(final_state["reaction"]["step"], 3)
        self.assertEqual(final_state["changes"]["flagChanges"], 6)
        self.assertEqual(final_state["changes"]["redeploys"], 0)
        self.assertIn("normal → degraded", final_state["changes"]["last"]["text"])
        self.assertFalse(final_state["reaction"]["active"])
        self.assertEqual(final_state["policy"]["effectiveMode"], "degraded")
        self.assertEqual(set(final_state["policy"]["serviceModes"].values()), {"degraded"})
        self.assertEqual(final_state["policy"]["loggingImplementation"], "safe-fallback")

        _, sec = self._req("/api/metrics?service=SEC&limit=40")
        # Feed is newest-first; put the reaction steps in the order they happened.
        steps = list(reversed([ev for ev in sec["events"] if ev["event_type"] == "reaction_step"]))
        self.assertEqual(len(steps), 3)
        self.assertIn("Step 1 of 3", steps[0]["summary"])
        self.assertIn("Step 3 of 3", steps[-1]["summary"])

        # Stage 1 confirms essentials. Stages 2 and 3 ramp one service each.
        _, rec = self._req("/api/pipeline/recover", "POST", {})
        self.assertEqual(rec["incident"]["recoveryFocusServices"], ["ACCT", "AUDIT"])
        self.assertEqual(rec["state"]["ramp"]["status"], "idle")
        for service in ("AUTH", "XFER"):
            _, rec = self._req("/api/pipeline/recover", "POST", {})
            self.assertEqual(rec["state"]["ramp"]["percent"], 5)
            with self.assertRaises(HTTPError) as busy:
                self._req("/api/pipeline/recover", "POST", {})
            self.assertEqual(busy.exception.code, 400)
            busy.exception.close()
            st = self._wait_for(lambda s: s["ramp"]["status"] == "complete")
            self.assertEqual(st["policy"]["serviceModes"][service], "normal")

        # Stage 4 ramps the rest together, then SCAN resumes.
        _, rec = self._req("/api/pipeline/recover", "POST", {})
        self.assertTrue(rec["incident"]["loggerPatched"])
        self.assertEqual(rec["state"]["changes"]["redeploys"], 1)
        self.assertIn("recovering3", rec["incident"]["pipeline"]["stepTimes"])
        self.assertFalse(rec["incident"]["loggerVulnActive"])
        st = self._wait_for(lambda s: s["incident"]["pipeline"]["current"] == "scan")
        log = next(s for s in st["services"] if s["service"] == "LOG")
        self.assertIn("PATCHED", log["state"])
        _, sec = self._req("/api/metrics?service=SEC&limit=40")
        patched = [ev for ev in sec["events"] if ev["event_type"] == "dependency_patched"]
        self.assertEqual(len(patched), 1)
        self.assertEqual(st["policy"]["effectiveMode"], "normal")
        self.assertEqual(st["policy"]["loggingImplementation"], "existing")
        _, summary = self._req("/api/recovery/summary")
        self.assertTrue(summary["available"])

        # Reset returns everything to baseline
        _, rst = self._req("/api/reset", "POST", {})
        self.assertTrue(rst["reset"])
        self.assertEqual(rst["state"]["changes"]["flagChanges"], 0)
        self.assertEqual(rst["state"]["policy"]["effectiveMode"], "normal")
        self.assertEqual(rst["state"]["incident"]["threatLevel"], "SCAN")
        self.assertEqual(rst["state"]["incident"]["pipeline"]["current"], "scan")

    def test_flag_endpoints_rollback_and_clear(self) -> None:
        _, res = self._req("/api/flags", "POST", {"service": "RPT", "variation": "emergency"})
        self.assertEqual(res["state"]["policy"]["effectiveMode"], "emergency")
        for path, body in (
            ("/api/flags", {"service": "AUDIT", "variation": "emergency"}),
            ("/api/flags/emergency-stop", {"engaged": "yes"}),
        ):
            with self.assertRaises(HTTPError) as bad:
                self._req(path, "POST", body)
            self.assertEqual(bad.exception.code, 400)
            bad.exception.close()

        self._contain()
        self._wait_for(lambda st: st["reaction"]["step"] >= 3)
        self._req("/api/pipeline/recover", "POST", {})
        self._req("/api/pipeline/recover", "POST", {})
        self._req("/api/flags/emergency-stop", "POST", {"engaged": True})
        st = self._wait_for(lambda s: s["ramp"]["status"] == "rolled_back")
        self.assertEqual(st["incident"]["recoveryStageIndex"], 1)

        # Release and retry: same stage, not the next one.
        self._req("/api/flags/emergency-stop", "POST", {"engaged": False})
        _, retry = self._req("/api/pipeline/recover", "POST", {})
        self.assertEqual(retry["incident"]["recoveryStageIndex"], 1)
        self.assertEqual(retry["state"]["ramp"]["services"], ["AUTH"])

        # Clear cancels the ramp for good and returns every flag to normal.
        _, cleared = self._req("/api/incident/clear", "POST", {})
        self.assertEqual(cleared["state"]["policy"]["effectiveMode"], "normal")
        time.sleep(0.25)
        _, st = self._req("/api/state")
        self.assertEqual(st["ramp"]["status"], "idle")

    def test_error_rate_guardrail_rolls_back(self) -> None:
        self._contain()
        self._wait_for(lambda st: st["reaction"]["step"] >= 3)
        self._req("/api/pipeline/recover", "POST", {})
        for _ in range(40):
            self.ctx.store.record_transaction(
                customer_key="cust-001",
                tier="standard",
                balance_bucket="under-10k",
                kind="transfer",
                amount=1.0,
                mode="degraded",
                duration_ms=10,
                outcome="error",
                reason="test",
            )
        _, res = self._req("/api/pipeline/recover", "POST", {})
        self.assertEqual(res["state"]["ramp"]["status"], "rolled_back")
        self.assertIn("error rate", res["state"]["ramp"]["note"])
        self.assertEqual(res["state"]["policy"]["serviceModes"]["AUTH"], "degraded")

    def test_brand_icon_is_served(self) -> None:
        with urlopen(f"http://127.0.0.1:{self.port}/brand/icon", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("image/", resp.headers["Content-Type"])


if __name__ == "__main__":
    unittest.main()
