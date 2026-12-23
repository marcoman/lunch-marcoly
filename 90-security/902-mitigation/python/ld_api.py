"""LaunchDarkly REST calls behind the Controls tab.

The SDK reads flags. This file changes them, so the pipeline and the buttons
move the same flags a teammate would move in the LaunchDarkly UI.

Semantic patch — flag targeting, percentage rollouts:
https://launchdarkly.com/docs/api/feature-flags/patch-feature-flag
Environment releases (beta) — progressive rollouts:
https://launchdarkly.com/docs/api/environment-releases-beta/start-an-environment-release
"""

from __future__ import annotations

import json
import os
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request

CONTEXT_KIND = "customer"
FLAG_API_VERSION = "20240415"
SEMANTIC_PATCH = "application/json; domain-model=launchdarkly.semanticpatch"
COMMENT = "902-mitigation"

# LaunchDarkly copies this onto the rule a release creates. Stopping a release
# leaves that rule behind, so the text is how we find it and remove it.
RELEASE_RULE = "902-mitigation progressive recovery"
RELEASE_PERCENTS = (25, 50, 100)
RELEASE_STAGE_SECONDS = 60

# (method, path, body, headers) -> (status, payload). Tests replace this.
Transport = Callable[[str, str, Any, dict[str, str]], tuple[int, Any]]


class LDApiError(Exception):
    """A LaunchDarkly REST call failed, or the app has no API token."""


def _http(host: str) -> Transport:
    def send(method: str, path: str, body: Any, headers: dict[str, str]) -> tuple[int, Any]:
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(host + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                raw = response.read().decode()
                return response.status, json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                return exc.code, json.loads(raw)
            except json.JSONDecodeError:
                return exc.code, {"message": raw[:200]}
        except (OSError, ValueError) as exc:
            return 0, {"message": f"could not reach LaunchDarkly ({getattr(exc, 'reason', exc)})"}

    return send


class LaunchDarklyAPI:
    """The few flag changes this example needs, in one environment."""

    def __init__(
        self,
        token: str = "",
        project: str = "",
        environment: str = "",
        host: str = "https://app.launchdarkly.com",
        transport: Transport | None = None,
    ) -> None:
        self._token = token
        self._project = project
        self._environment = environment
        self._send = transport or _http(host.rstrip("/"))

    @classmethod
    def from_env(cls) -> LaunchDarklyAPI:
        return cls(
            token=os.environ.get("LD_API_ACCESS_TOKEN", "").strip(),
            project=os.environ.get("LD_PROJECT_KEY", "").strip(),
            environment=os.environ.get("LD_ENVIRONMENT_KEY", "").strip(),
            host=os.environ.get("LD_API_HOST") or "https://app.launchdarkly.com",
        )

    @property
    def configured(self) -> bool:
        return bool(self._token and self._project and self._environment)

    def set_on(self, flag_key: str, on: bool) -> None:
        self._patch(flag_key, [{"kind": "turnFlagOn" if on else "turnFlagOff"}])

    def set_variation(self, flag_key: str, value: str) -> None:
        """Serve one variation to everybody, and drop any leftover release rule."""
        flag = self._flag(flag_key)
        self._patch(
            flag_key,
            [
                *self._remove_release_rules(flag),
                {"kind": "turnFlagOn"},
                {
                    "kind": "updateFallthroughVariationOrRollout",
                    "variationId": self._variation_id(flag, value),
                },
            ],
        )

    def set_percent(self, flag_key: str, target: str, percent: int, otherwise: str) -> None:
        """Percentage rollout on the customer context: target to some, otherwise to the rest."""
        flag = self._flag(flag_key)
        self._patch(
            flag_key,
            [
                {"kind": "turnFlagOn"},
                {
                    "kind": "updateFallthroughVariationOrRollout",
                    "rolloutContextKind": CONTEXT_KIND,
                    # Weights are thousandths of a percent and must total 100000.
                    "rolloutWeights": {
                        self._variation_id(flag, target): percent * 1000,
                        self._variation_id(flag, otherwise): (100 - percent) * 1000,
                    },
                },
            ],
        )

    def read_setting(self, flag_key: str) -> dict[str, Any]:
        """What a flag is set to by default, before prerequisites and rules."""
        flag = self._flag(flag_key)
        environment = (flag.get("environments") or {}).get(self._environment) or {}
        values = [variation.get("value") for variation in flag.get("variations") or []]
        default = environment.get("fallthrough") or {}
        if not environment.get("on"):
            index = environment.get("offVariation")
            value = "off" if index is None else f"off ({values[index]})"
        elif default.get("rollout"):
            shares = default["rollout"].get("variations") or []
            value = " / ".join(
                f"{values[share['variation']]} {share['weight'] / 1000:g}%"
                for share in shares
                if share["weight"]
            )
        else:
            value = str(values[default.get("variation", 0)])
        return {
            "value": value,
            "prerequisites": [p.get("key") for p in environment.get("prerequisites") or []],
        }

    # --- Progressive release -------------------------------------------------

    def start_progressive(self, flag_key: str, original: str, target: str) -> dict[str, Any]:
        """Hand the rollout to LaunchDarkly: 25, 50, then 100%, one minute each.

        No metrics are attached, so LaunchDarkly treats it as progressive, not
        guarded. When it completes, the default rule serves the target.
        """
        self.set_variation(flag_key, original)
        flag = self._flag(flag_key)
        release = self._call(
            "POST",
            self._releases_path(flag_key),
            {
                "originalVariationId": self._variation_id(flag, original),
                "targetVariationId": self._variation_id(flag, target),
                "randomizationUnit": CONTEXT_KIND,
                "cleanupBehavior": "remove_rules_and_update_default_rule",
                "comment": f"{COMMENT}: progressive recovery",
                "phases": [
                    {
                        "description": RELEASE_RULE,
                        "clauses": [
                            {
                                "contextKind": CONTEXT_KIND,
                                "attribute": "kind",
                                "op": "in",
                                "values": [CONTEXT_KIND],
                            }
                        ],
                        "steps": [
                            {
                                "allocation": percent * 1000,
                                "durationMillis": RELEASE_STAGE_SECONDS * 1000,
                            }
                            for percent in RELEASE_PERCENTS
                        ],
                    }
                ],
            },
            version="beta",
        )
        return self._release_view(release)

    def latest_progressive(self, flag_key: str) -> dict[str, Any] | None:
        query = urllib.parse.urlencode({"queryfilter": "kind:equals:progressive", "limit": "1"})
        payload = self._call("GET", f"{self._releases_path(flag_key)}?{query}", version="beta")
        items = payload.get("items") or []
        return self._release_view(items[0]) if items else None

    def stop_progressive(self, flag_key: str) -> None:
        """Roll back a running release. Does nothing when none is running."""
        release = self.latest_progressive(flag_key)
        if release is None or not release["active"]:
            return
        self._call(
            "PUT",
            f"{self._releases_path(flag_key)}/{release['id']}/stop",
            {
                "resolution": "roll_back_all_phases_and_remove_pending_phases",
                "comment": f"{COMMENT}: stop progressive recovery",
            },
            version="beta",
        )

    @staticmethod
    def _release_view(release: dict[str, Any]) -> dict[str, Any]:
        phase = (release.get("phases") or [{}])[0]
        steps = phase.get("steps") or []
        index = phase.get("currentStepIndex") or 0
        percent = 0
        if 0 <= index < len(steps):
            percent = int((steps[index].get("allocation") or 0) / 1000)
        status = release.get("status")
        return {
            "id": release.get("id"),
            "status": status,
            "percent": percent,
            "active": release.get("endedAt") is None and status not in ("completed", "reverted"),
        }

    # --- Plumbing ------------------------------------------------------------

    def _flag_path(self, flag_key: str) -> str:
        return f"/api/v2/flags/{self._project}/{flag_key}"

    def _releases_path(self, flag_key: str) -> str:
        return (
            f"/api/v2/projects/{self._project}/flags/{flag_key}"
            f"/environments/{self._environment}/releases"
        )

    def _flag(self, flag_key: str) -> dict[str, Any]:
        query = urllib.parse.urlencode({"env": self._environment})
        return self._call("GET", f"{self._flag_path(flag_key)}?{query}")

    def _patch(self, flag_key: str, instructions: list[dict[str, Any]]) -> None:
        self._call(
            "PATCH",
            self._flag_path(flag_key),
            {
                "environmentKey": self._environment,
                "comment": COMMENT,
                "instructions": instructions,
            },
            content_type=SEMANTIC_PATCH,
        )

    def _remove_release_rules(self, flag: dict[str, Any]) -> list[dict[str, Any]]:
        environment = (flag.get("environments") or {}).get(self._environment) or {}
        return [
            {"kind": "removeRule", "ruleId": rule["_id"]}
            for rule in environment.get("rules") or []
            if rule.get("description") == RELEASE_RULE and rule.get("_id")
        ]

    @staticmethod
    def _variation_id(flag: dict[str, Any], value: str) -> str:
        for variation in flag.get("variations") or []:
            if variation.get("value") == value and variation.get("_id"):
                return variation["_id"]
        raise LDApiError(f"{flag.get('key')} has no {value!r} variation")

    def _call(
        self,
        method: str,
        path: str,
        body: Any = None,
        *,
        version: str = FLAG_API_VERSION,
        content_type: str = "application/json",
    ) -> dict[str, Any]:
        if not self.configured:
            raise LDApiError(
                "set LD_API_ACCESS_TOKEN, LD_PROJECT_KEY, and LD_ENVIRONMENT_KEY to change flags here"
            )
        headers = {"Authorization": self._token, "LD-API-Version": version}
        if body is not None:
            headers["Content-Type"] = content_type
        status, payload = self._send(method, path, body, headers)
        if not 200 <= status < 300:
            message = payload.get("message") if isinstance(payload, dict) else None
            raise LDApiError(f"LaunchDarkly API {status or 'unreachable'}: {message or 'request failed'}")
        return payload if isinstance(payload, dict) else {}
