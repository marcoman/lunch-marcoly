"""Tests for 902-mitigation. The SDK is real; LaunchDarkly is faked in process.

Run from this directory: ../../../.venv/bin/python -m unittest test_app
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

os.environ["RESILIENCE_QUIET_HTTP"] = "1"

from app import PROGRESSIVE_STAGE, MitigationContext, build_large_pool
from fake_launchdarkly import ENVIRONMENT, PROJECT, FakeLaunchDarkly
from ld_api import RELEASE_RULE, LaunchDarklyAPI
from policy_engine import FLAG_SERVICES, OPERATIONS_KEY

XFER = "xfer-service-mode"
REST_DIR = Path(__file__).resolve().parents[1] / "rest"


class MitigationTests(unittest.TestCase):
    def start(self, *, provisioned: bool = True, sdk: bool = True, token: str = "token") -> None:
        self.fake = FakeLaunchDarkly(provisioned)
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        api = LaunchDarklyAPI(token, PROJECT, ENVIRONMENT, transport=self.fake.transport)
        self.ctx = MitigationContext(
            self.fake.client() if sdk else None, api, db_path=f"{self._dir.name}/t.db", seed=1)
        self.addCleanup(self.ctx.close)
        self.policy = self.ctx.policy
        # Timed steps run by hand, so no test waits.
        self.scheduled: list = []
        self.ctx._schedule = lambda _s, fn, *args: self.scheduled.append((fn, args))

    def step(self) -> None:
        fn, args = self.scheduled.pop(0)
        fn(*args)

    def modes(self, customer: dict | None = None) -> dict[str, str]:
        return self.policy.evaluate(customer).service_modes

    def normal_share(self, service: str) -> float:
        pool = build_large_pool()
        return sum(self.modes(c)[service] == "normal" for c in pool) / len(pool)

    def test_flags_set_each_service_and_the_large_customer_limit(self) -> None:
        self.start()
        pool = build_large_pool()
        self.assertEqual(len({c["key"] for c in pool}), 200)
        large = next(c for c in pool if c["tier"] == "large")
        standard = next(c for c in pool if c["tier"] == "standard")
        self.assertEqual(self.policy.evaluate(standard).transfer_limit, 1000)
        self.assertEqual(self.policy.evaluate(large).transfer_limit, 500)
        self.policy.set_flag("XFER", "degraded")
        self.assertEqual(self.modes(large)["XFER"], "degraded")
        self.assertEqual(self.modes(large)["AUTH"], "normal")
        for service, variation in (("AUDIT", "degraded"), ("AUTH", "invalid")):
            with self.assertRaises(ValueError):
                self.policy.set_flag(service, variation)

    def test_emergency_stop_is_the_prerequisite_turned_off(self) -> None:
        self.start()
        self.policy.set_emergency_stop(True)
        self.assertFalse(self.fake.flags[OPERATIONS_KEY]["on"])
        snapshot = self.policy.evaluate(build_large_pool()[0])
        self.assertEqual(set(snapshot.service_modes.values()), {"emergency"})
        self.assertEqual(set(snapshot.reasons.values()), {"PREREQUISITE_FAILED"})
        self.assertTrue(self.policy.emergency_stop())
        self.policy.reset()
        self.assertEqual(set(self.modes().values()), {"normal"})

    def test_containment_never_loosens(self) -> None:
        self.start()
        self.policy.set_flag("XFER", "emergency")
        self.policy.tighten_all(FLAG_SERVICES, "degraded")
        self.assertEqual(self.modes()["XFER"], "emergency")
        self.assertEqual(self.modes()["RPT"], "degraded")

    def test_app_ramp_raises_real_percentages(self) -> None:
        self.start()
        self.policy.set_flag("AUTH", "degraded")
        self.ctx.start_ramp(1)
        shares = [self.normal_share("AUTH")]
        while self.scheduled:
            self.step()
            shares.append(self.normal_share("AUTH"))
        self.assertEqual(shares, sorted(shares))
        self.assertGreater(shares[0], 0)
        self.assertLess(shares[0], 0.15)
        self.assertEqual(shares[-1], 1)
        self.assertEqual(self.ctx.ramp_state()["status"], "complete")

    def test_app_ramp_rolls_back_when_the_stop_is_engaged_or_a_write_fails(self) -> None:
        self.start()
        self.policy.set_flag("AUTH", "degraded")
        self.ctx.start_ramp(1)
        self.policy.set_emergency_stop(True)
        self.step()
        self.assertEqual(self.ctx.ramp_state()["status"], "rolled_back")
        self.policy.set_emergency_stop(False)
        self.assertEqual(self.normal_share("AUTH"), 0)

        self.ctx.start_ramp(1)
        self.fake.offline = True
        self.step()
        self.assertEqual(self.ctx.ramp_state()["status"], "rolled_back")
        self.assertEqual(self.normal_share("AUTH"), 0)

    def test_xfer_recovers_on_a_launchdarkly_progressive_rollout(self) -> None:
        self.start()
        self.policy.set_flag("XFER", "degraded")
        self.ctx.start_ramp(PROGRESSIVE_STAGE)
        seen = []
        for _ in range(3):
            self.step()
            seen.append(self.ctx.ramp_state()["percent"])
            self.fake.advance_release(XFER)
        self.assertEqual(seen, [25, 50, 100])
        self.step()
        self.assertEqual(self.ctx.ramp_state()["status"], "complete")
        self.assertEqual(self.modes()["XFER"], "normal")
        self.assertEqual(self.fake.flags[XFER]["rules"], [])

    def test_a_release_stopped_in_launchdarkly_rolls_back_and_can_retry(self) -> None:
        self.start()
        self.policy.set_flag("XFER", "degraded")
        self.ctx.start_ramp(PROGRESSIVE_STAGE)
        self.assertGreater(self.normal_share("XFER"), 0)
        self.fake.stop_release(XFER)
        self.step()
        self.assertEqual(self.ctx.ramp_state()["status"], "rolled_back")
        self.assertEqual(self.normal_share("XFER"), 0)
        self.ctx.start_ramp(PROGRESSIVE_STAGE)
        self.assertEqual(self.ctx.ramp_state()["percent"], 25)

    def test_clear_stops_a_running_release_but_keeps_other_rules(self) -> None:
        self.start()
        self.policy.set_flag("XFER", "degraded")
        mine = {"id": "mine", "description": "presenter", "variation": 1,
                "clauses": [{"contextKind": "customer", "attribute": "key", "op": "in", "values": ["x"]}]}
        self.fake.flags[XFER]["rules"].append(mine)
        self.ctx.start_ramp(PROGRESSIVE_STAGE)
        self.ctx.clear_containment()
        self.assertEqual(self.fake.releases[XFER][0]["status"], "reverted")
        rules = [rule.get("description") for rule in self.fake.flags[XFER]["rules"]]
        self.assertEqual(rules, ["presenter"])
        self.assertNotIn(RELEASE_RULE, rules)
        self.assertEqual(set(self.modes().values()), {"normal"})

    def test_a_failed_restriction_is_held_locally(self) -> None:
        self.start()
        self.fake.offline = True
        self.policy.tighten_all(("LOG", "AUTH"), "degraded")
        snapshot = self.policy.evaluate(build_large_pool()[0])
        self.assertEqual(snapshot.service_modes["LOG"], "degraded")
        self.assertEqual(snapshot.reasons["LOG"], "LOCAL_SAFETY_FLOOR")
        self.policy.set_emergency_stop(True)
        self.assertEqual(set(self.modes().values()), {"emergency"})
        self.fake.offline = False
        self.policy.reset()
        self.assertEqual(set(self.modes().values()), {"normal"})

    def ld_rows(self) -> list[tuple[str, str, str]]:
        self.ctx.watcher.flush()
        rows = self.ctx.store.recent_events(limit=50, service="LD")
        self.ctx.store.reset()
        return [(r["detail"]["bold"], r["summary"], r["detail"]["italic"]) for r in rows]

    def test_feed_reports_changes_from_the_app_and_from_launchdarkly(self) -> None:
        self.start()
        self.assertEqual(self.ld_rows(), [])  # Starting up is not a change.
        self.policy.set_flag("AI", "degraded")
        self.assertEqual(
            self.ld_rows(), [("ai-service-mode", "now serves degraded", "changed by this app")])

        # Somebody else edits the flag, with their own API client.
        other = LaunchDarklyAPI("other", PROJECT, ENVIRONMENT, transport=self.fake.transport)
        other.set_variation("rpt-service-mode", "emergency")
        self.assertEqual(
            self.ld_rows(), [("rpt-service-mode", "now serves emergency", "changed in LaunchDarkly")])
        changes = self.ctx.build_state()["changes"]
        self.assertEqual((changes["flagChanges"], changes["redeploys"]), (2, 0))
        self.assertEqual(changes["last"]["text"], "RPT normal → emergency")
        self.assertEqual(changes["last"]["source"], "changed in LaunchDarkly")

        self.policy.set_emergency_stop(True)
        rows = self.ld_rows()
        self.assertEqual([row[0] for row in rows], [OPERATIONS_KEY])
        self.assertIn("OFF", rows[0][1])

    def test_flag_tree_separates_the_setting_from_what_is_served(self) -> None:
        self.start()
        self.policy.set_flag("AI", "degraded")
        self.policy.set_emergency_stop(True)
        self.ctx.watcher.flush()
        tree = self.ctx.build_state()["flagTree"]
        self.assertFalse(tree["on"])
        nodes = {node["service"]: node for node in tree["children"]}
        self.assertEqual((nodes["AUTH"]["setTo"], nodes["AUTH"]["serving"]), ("normal", "emergency"))
        self.assertEqual((nodes["AI"]["setTo"], nodes["AI"]["serving"]), ("degraded", "emergency"))
        self.assertTrue(all(node["linked"] for node in tree["children"]))

    def test_guardrail_counts_transfers_only_and_recovery_speeds_up_traffic(self) -> None:
        self.start()
        self.ctx.store.reset()

        def add(kind: str, outcome: str, count: int) -> None:
            for _ in range(count):
                self.ctx.store.record_transaction(
                    customer_key="cust-001", tier="vip", balance_bucket="over-1000", kind=kind,
                    amount=1.0, mode="normal", duration_ms=10, outcome=outcome, reason="test")

        add("balance_query", "completed", 100)
        self.assertFalse(self.ctx.guardrail_state()["ready"])
        self.assertIn("collecting data", self.ctx.guardrail_note())
        add("transfer", "completed", 17)
        add("transfer", "error", 3)
        # 3 of 120 transactions looks healthy. 3 of 20 transfers does not.
        self.assertIn("15.0%", self.ctx._guardrail_problem())

        self.ctx.speed_up_traffic()
        self.assertEqual(self.ctx.engine.traffic_config()["ratePerMin"], 120)
        self.ctx.clear_containment()
        self.assertEqual(self.ctx.engine.traffic_config()["ratePerMin"], 60)

    def test_no_connection_falls_back_to_degraded(self) -> None:
        self.start(sdk=False, token="")
        snapshot = self.policy.evaluate(build_large_pool()[0])
        self.assertEqual(set(snapshot.service_modes.values()), {"degraded"})
        self.assertEqual(snapshot.transfer_limit, 500)
        state = self.ctx.build_state()["launchDarkly"]
        self.assertEqual((state["stream"], state["canWrite"]), ("NO_SDK_KEY", False))

    def test_dashboard_state_and_page(self) -> None:
        self.start()
        self.policy.set_flag("AI", "degraded")
        state = self.ctx.build_state()
        self.assertEqual(state["flagSource"], "LaunchDarkly")
        self.assertEqual(state["transferLimitLarge"], 500)
        self.assertEqual(state["launchDarkly"]["missingFlags"], [])
        page = self.ctx.render_index()
        self.assertNotIn("No LaunchDarkly", page)
        self.assertIn('id="ld-connection"', page)
        for element in ("intro", "btn-start", "seam-flags", "seam-limit", "flag-tree", "tab-tree"):
            self.assertEqual(page.count(f'id="{element}"'), 1)

    @unittest.skipUnless(shutil.which("jq") and shutil.which("curl"), "needs curl and jq")
    def test_rest_scripts_provision_and_delete(self) -> None:
        self.start(provisioned=False)
        self.assertEqual(len(self.ctx.build_state()["launchDarkly"]["missingFlags"]), 8)
        httpd = self.fake.serve_http()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        env = {**os.environ, "LD_API_ACCESS_TOKEN": "token", "LD_PROJECT_KEY": PROJECT,
               "LD_ENVIRONMENT_KEY": ENVIRONMENT,
               "LD_API_HOST": f"http://127.0.0.1:{httpd.server_address[1]}"}

        def run(script: str, *args: str) -> subprocess.CompletedProcess:
            return subprocess.run(["bash", str(REST_DIR / script), *args],
                                  env=env, capture_output=True, text=True, timeout=60)

        for _ in range(2):  # The second run must change nothing and still pass.
            result = run("create-all.sh")
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.fake.flags["transfer-approval-limit"]["rules"]), 1)
        self.assertEqual(self.ctx.build_state()["launchDarkly"]["missingFlags"], [])
        self.assertEqual(set(self.modes().values()), {"normal"})
        large = next(c for c in build_large_pool() if c["tier"] == "large")
        self.assertEqual(self.policy.evaluate(large).transfer_limit, 500)
        self.policy.set_emergency_stop(True)
        self.assertEqual(set(self.modes(large).values()), {"emergency"})

        self.assertEqual(run("get-status.sh").returncode, 0)
        self.assertNotEqual(run("delete-all.sh").returncode, 0)
        self.assertEqual(len(self.fake.flags), 8)
        result = run("delete-all.sh", "--yes")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.fake.flags, self.fake.segments), ({}, {}))


if __name__ == "__main__":
    unittest.main()
