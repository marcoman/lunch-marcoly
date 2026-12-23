"""ResilienceBank 902-mitigation: the 901 bank, operated with LaunchDarkly.

Run it with the repository virtual environment:

    python app.py            # http://127.0.0.1:8920

The bank, dashboard, and database code are imported from ``901-base``. Only the
LaunchDarkly parts live in this folder:
  - ``ld_policy.py``  asks the SDK for each service's mode (start here)
  - ``ld_api.py``     changes flags through the REST API
  - ``ld_events.py``  reports flag changes in the feed, and fills the flag tree
  - ``app.py``        connects them, and watches the progressive rollout

Environment variables: LD_SDK_KEY to read flags. LD_API_ACCESS_TOKEN,
LD_PROJECT_KEY, and LD_ENVIRONMENT_KEY to change them from the Controls tab.
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import sys
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(1, str(HERE.parents[1] / "901-base" / "python"))

import ldclient  # noqa: E402
from ldclient.config import Config  # noqa: E402

from engine import build_customer_pool  # noqa: E402
from ld_api import RELEASE_PERCENTS, LaunchDarklyAPI, LDApiError  # noqa: E402
from ld_events import FlagWatcher  # noqa: E402
from ld_policy import PROGRESSIVE_SERVICE, LaunchDarklyPolicy  # noqa: E402
from server import AppContext, create_server  # noqa: E402

DEFAULT_PORT = 8920
DEFAULT_DB = str(HERE / "data" / "resiliencebank.db")
PARTS_DIR = HERE / "parts"
POOL_SIZE = 200
PROGRESSIVE_STAGE = 2
RELEASE_POLL_SECONDS = 3.0
RELEASE_POLL_FAILURES = 5


def build_large_pool(size: int = POOL_SIZE) -> list[dict[str, Any]]:
    """Extend 901's 20 customers, so a small percentage still finds somebody.

    LaunchDarkly hashes each customer key into a bucket. With only 20 customers,
    5% could easily be nobody.
    """
    pool = build_customer_pool()
    given = ("Ada", "Ben", "Cleo", "Dara", "Emil", "Fay", "Gus", "Ines", "Joel", "Kira")
    family = ("Adeyemi", "Berg", "Costa", "Duarte", "Eriksen", "Fofana", "Gupta", "Haas", "Ito")
    for n in range(len(pool) + 1, size + 1):
        tier = "vip" if n % 40 == 0 else "large" if n % 10 == 0 else "standard"
        balance = {"vip": 90000, "large": 9000, "standard": 300}[tier] + (n * 137) % 2900
        pool.append(
            {
                "kind": "customer",
                "key": f"cust-{n:03d}",
                "name": f"{given[n % 10]} {family[n % 9]}",
                "tier": tier,
                "accountBalance": balance,
                "balanceBucket": "over-1000" if balance >= 1000 else "under-1000",
            }
        )
    return pool


class MitigationContext(AppContext):
    """901's application with LaunchDarkly behind the policy seam."""

    APP_NAME = "902-mitigation[python]"
    PAGE_NOTE = "902-mitigation (LaunchDarkly)"
    FLAG_SOURCE = "LaunchDarkly"
    REACTION_NOTE = "each step changes LaunchDarkly flags"

    policy: LaunchDarklyPolicy

    def __init__(
        self,
        client: Any | None,
        api: LaunchDarklyAPI,
        db_path: str = DEFAULT_DB,
        seed: int | None = None,
        time_scale: float = 1.0,
    ) -> None:
        customers = build_large_pool()
        self._client = client
        self._release_failures = 0
        super().__init__(
            db_path=db_path,
            seed=seed,
            time_scale=time_scale,
            policy=LaunchDarklyPolicy(client, api, customers),
            customers=customers,
        )
        self.policy.on_problem = self._record_problem
        self.watcher = FlagWatcher(client, self.policy, self._record_flag_event, self.changes.note)

    def track_flag_changes(self, policy: Any) -> None:
        """Nothing to do: ``FlagWatcher`` hears about each change from the SDK."""

    def _record_flag_event(self, bold: str, summary: str, italic: str, severity: str) -> None:
        """One LD row in the feed. Includes changes made in the LaunchDarkly UI."""
        self.store.record_event(
            service="LD",
            event_type="launchdarkly_change",
            severity=severity,
            customer_key="system",
            tier="system",
            mode=self.policy.evaluate(None).effective_mode,
            summary=summary,
            detail={"bold": bold, "italic": italic},
        )

    def _record_problem(self, problem: str) -> None:
        self.engine.record_security_signal(
            event_type="flag_change_failed",
            summary="A flag change did not reach LaunchDarkly",
            bold="FLAG CHANGE FAILED",
            italic=problem,
            severity="error",
        )

    # --- XFER recovers on a LaunchDarkly progressive rollout ------------------

    def start_ramp(self, stage_index: int) -> None:
        """XFER is handed to LaunchDarkly. Every other stage uses 901's ramp.

        Progressive rollouts:
        https://launchdarkly.com/docs/home/releases/progressive-rollouts
        """
        if stage_index != PROGRESSIVE_STAGE:
            super().start_ramp(stage_index)
            return
        self.cancel_sequences()
        if self.policy.flag_values()[PROGRESSIVE_SERVICE] == "normal":
            self._finish_ramp([])
            return
        problem = self._guardrail_problem()
        if problem is None:
            try:
                release = self.policy.start_progressive(PROGRESSIVE_SERVICE)
            except LDApiError as exc:
                problem = f"could not start the rollout. {exc}"
        if problem:
            self._roll_back([PROGRESSIVE_SERVICE], problem)
            return
        self._release_failures = 0
        self._show_release(release["percent"])
        self._schedule(RELEASE_POLL_SECONDS, self._watch_release)

    def _show_release(self, percent: int) -> None:
        if self._ramp["status"] == "running" and self._ramp["percent"] == percent:
            return
        self._ramp = {
            "status": "running",
            "percent": percent,
            "services": [PROGRESSIVE_SERVICE],
            "note": "",
            "steps": list(RELEASE_PERCENTS),
            "native": True,
        }
        self.engine.record_security_signal(
            event_type="rollout_step",
            summary=f"{PROGRESSIVE_SERVICE}: LaunchDarkly serves normal to {percent}% of customers",
            bold=f"PROGRESSIVE ROLLOUT {percent}%",
            italic=f"LaunchDarkly controls the schedule · {self.guardrail_note()}",
            severity="audit",
        )

    def _watch_release(self) -> None:
        """Follow the release. The app only steps in when something is wrong."""
        services = [PROGRESSIVE_SERVICE]
        if PROGRESSIVE_SERVICE not in self.policy.rollouts():
            self._finish_ramp([])  # A one-off flag change replaced the rollout.
            return
        problem = self._guardrail_problem()
        if problem:
            self._roll_back(services, problem)
            return
        try:
            release = self.policy.progressive_release(PROGRESSIVE_SERVICE)
            self._release_failures = 0
        except LDApiError as exc:
            self._release_failures += 1
            if self._release_failures >= RELEASE_POLL_FAILURES:
                self._roll_back(services, f"lost track of the rollout. {exc}")
                return
            self._schedule(RELEASE_POLL_SECONDS, self._watch_release)
            return
        if release and release["status"] == "completed":
            self.policy.finish_progressive(PROGRESSIVE_SERVICE)
            self._finish_ramp(services)
        elif release and release["active"]:
            self._show_release(release["percent"])
            self._schedule(RELEASE_POLL_SECONDS, self._watch_release)
        else:
            self._roll_back(services, "the rollout was stopped in LaunchDarkly")

    # --- Dashboard ------------------------------------------------------------

    def extra_state(self) -> dict[str, Any]:
        connection = self.policy.connection()
        source = "LaunchDarkly" if connection["stream"] == "VALID" else f"LaunchDarkly · {connection['stream']}"
        return {
            "launchDarklyWired": True,
            "flagSource": source,
            "launchDarkly": connection,
            "flagTree": self.watcher.tree(),
            "transferLimitLarge": self.policy.large_transfer_limit(),
        }

    def render_index(self) -> str:
        """901's page with this example's drawer text swapped in."""
        html = super().render_index()
        for path in sorted(PARTS_DIR.glob("*.html")):
            name = path.stem
            pattern = re.compile(rf"<!-- part:{name} -->.*?<!-- /part:{name} -->", re.DOTALL)
            html, count = pattern.subn(lambda _m: path.read_text(encoding="utf-8"), html)
            if count != 1:
                raise RuntimeError(f"901-base index.html has {count} sections named {name!r}")
        return html.replace(AppContext.PAGE_NOTE, self.PAGE_NOTE).replace(
            AppContext.APP_NAME, self.APP_NAME
        )

    def close(self) -> None:
        self.watcher.close()
        super().close()
        if self._client is not None:
            self._client.close()


def connect() -> Any | None:
    """Start the LaunchDarkly SDK. Without a key the bank runs on cautious fallbacks."""
    sdk_key = os.environ.get("LD_SDK_KEY", "").strip()
    if not sdk_key:
        print("LD_SDK_KEY is not set. Every service uses its fallback mode, degraded.")
        return None
    ldclient.set_config(Config(sdk_key))
    client = ldclient.get()
    if not client.is_initialized():
        print("LaunchDarkly has not connected yet. Using fallback modes until it does.")
    return client


def main() -> None:  # pragma: no cover
    port = int(os.environ.get("PORT", str(DEFAULT_PORT)))
    host = os.environ.get("HOST", "127.0.0.1")
    httpd, ctx = create_server(
        host=host, port=port, ctx=MitigationContext(connect(), LaunchDarklyAPI.from_env())
    )
    print(f"ResilienceBank 902-mitigation listening on http://{host}:{port}/")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping ResilienceBank 902-mitigation…")
    finally:
        httpd.server_close()
        ctx.close()


if __name__ == "__main__":  # pragma: no cover
    main()
