"""An in-process stand-in for LaunchDarkly, used only by the tests.

It answers the REST calls this example makes, and feeds the resulting flags to
the real SDK. So the tests exercise the SDK's own evaluator (prerequisites,
segments, rollouts) with no account and no network.

It accepts what we believe the API accepts. It cannot prove that LaunchDarkly
agrees, so a live run is still needed.
"""

from __future__ import annotations

import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
from typing import Any
from urllib.parse import urlparse

from ldclient import LDClient
from ldclient.config import Config
from ldclient.interfaces import DataSourceState, UpdateProcessor
from ldclient.versioned_data_kind import FEATURES, SEGMENTS

from ld_policy import TRANSFER_LIMIT_KEY
from policy_engine import FLAG_KEYS, OPERATIONS_KEY

PROJECT = "demo"
ENVIRONMENT = "test"
MODES = ("normal", "degraded", "emergency")


class FakeLaunchDarkly:
    """Flags, segments, and progressive releases for one environment."""

    def __init__(self, provisioned: bool = True) -> None:
        self._lock = threading.RLock()
        self.flags: dict[str, dict[str, Any]] = {}
        self.segments: dict[str, dict[str, Any]] = {}
        self.releases: dict[str, list[dict[str, Any]]] = {}
        self.calls: list[tuple[str, str]] = []
        self.offline = False
        self._sinks: list[Any] = []
        self._next_id = 0
        if provisioned:
            self._provision()

    def _provision(self) -> None:
        self._add_flag(OPERATIONS_KEY, [True, False], on=True, fallthrough=0, off=1)
        for key in FLAG_KEYS.values():
            flag = self._add_flag(key, list(MODES), on=True, fallthrough=0, off=2)
            flag["prerequisites"] = [{"key": OPERATIONS_KEY, "variation": 0}]
        clause = {"contextKind": "customer", "attribute": "tier", "op": "in",
                  "values": ["large", "vip"], "negate": False}
        self.segments["large-customers"] = self._new_segment("large-customers", [clause])
        limit = self._add_flag(TRANSFER_LIMIT_KEY, [1000, 500], on=True, fallthrough=0, off=1)
        limit["rules"] = [{
            "id": self._id(), "variation": 1,
            "clauses": [{"attribute": "", "op": "segmentMatch",
                         "values": ["large-customers"], "negate": False}],
        }]

    def _id(self) -> str:
        self._next_id += 1
        return f"id-{self._next_id}"

    def _add_flag(self, key: str, values: list[Any], on: bool, fallthrough: int, off: int) -> dict[str, Any]:
        self.flags[key] = {
            "key": key, "version": 1, "on": on, "variations": values,
            "variationIds": [self._id() for _ in values], "salt": key,
            "fallthrough": {"variation": fallthrough}, "offVariation": off,
            "prerequisites": [], "rules": [], "targets": [], "contextTargets": [],
        }
        return self.flags[key]

    @staticmethod
    def _new_segment(key: str, clauses: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        rules = [{"id": "rule", "clauses": clauses}] if clauses else []
        return {"key": key, "version": 1, "included": [], "excluded": [], "rules": rules, "salt": key}

    # --- SDK side -------------------------------------------------------------

    def client(self) -> LDClient:
        """A real SDK client that receives this object's flags."""
        fake = self

        class Source(UpdateProcessor):
            def __init__(self, config: Config, _store: Any, ready: threading.Event) -> None:
                self._sink, self._ready = config.data_source_update_sink, ready

            def start(self) -> None:
                with fake._lock:
                    self._sink.init({FEATURES: copy.deepcopy(fake.flags),
                                     SEGMENTS: copy.deepcopy(fake.segments)})
                    fake._sinks.append(self._sink)
                self._sink.update_status(DataSourceState.VALID, None)
                self._ready.set()

            def stop(self) -> None:
                pass

            def initialized(self) -> bool:
                return True

        return LDClient(Config("fake-sdk-key", update_processor_class=Source, send_events=False))

    def _publish(self, kind: Any, item: dict[str, Any]) -> None:
        item["version"] += 1
        for sink in self._sinks:
            sink.upsert(kind, copy.deepcopy(item))

    # --- Progressive releases -------------------------------------------------

    def advance_release(self, flag_key: str) -> None:
        """Move the running release one stage, as LaunchDarkly does each minute."""
        with self._lock:
            release = self.releases[flag_key][0]
            phase = release["phases"][0]
            flag = self.flags[flag_key]
            phase["currentStepIndex"] += 1
            if phase["currentStepIndex"] < len(phase["steps"]):
                self._apply_release(flag, release)
            else:
                release["status"], release["endedAt"] = "completed", 1
                flag["rules"] = [r for r in flag["rules"] if r["id"] != phase["ruleId"]]
                flag["fallthrough"] = {"variation": self._index(flag, release["targetVariationId"])}
            self._publish(FEATURES, flag)

    def stop_release(self, flag_key: str) -> None:
        """Roll back, and leave the phase rule behind as LaunchDarkly does."""
        with self._lock:
            release = self.releases[flag_key][0]
            flag = self.flags[flag_key]
            release["status"], release["endedAt"] = "reverted", 1
            for rule in flag["rules"]:
                if rule["id"] == release["phases"][0]["ruleId"]:
                    rule.pop("rollout", None)
                    rule["variation"] = self._index(flag, release["originalVariationId"])
            self._publish(FEATURES, flag)

    def _apply_release(self, flag: dict[str, Any], release: dict[str, Any]) -> None:
        phase = release["phases"][0]
        weight = phase["steps"][phase["currentStepIndex"]]["allocation"]
        rule = next(r for r in flag["rules"] if r["id"] == phase["ruleId"])
        rule["rollout"] = {"contextKind": release["randomizationUnit"], "variations": [
            {"variation": self._index(flag, release["targetVariationId"]), "weight": weight},
            {"variation": self._index(flag, release["originalVariationId"]), "weight": 100000 - weight},
        ]}

    @staticmethod
    def _index(flag: dict[str, Any], variation_id: str) -> int:
        return flag["variationIds"].index(variation_id)

    # --- REST side ------------------------------------------------------------

    def transport(self, method: str, path: str, body: Any, headers: dict[str, str]) -> tuple[int, Any]:
        with self._lock:
            route = urlparse(path).path
            self.calls.append((method, route))
            if self.offline:
                return 0, {"message": "could not reach LaunchDarkly"}
            parts = route.removeprefix("/api/v2/").split("/")
            try:
                return self._route(method, parts, body, headers)
            except (KeyError, ValueError, StopIteration) as exc:
                return 400, {"message": f"invalid request: {exc!r}"}

    def _route(self, method: str, parts: list[str], body: Any, headers: dict[str, str]) -> tuple[int, Any]:
        if parts[0] == "projects" and "releases" in parts:
            if headers.get("LD-API-Version") != "beta":
                return 400, {"message": "releases need LD-API-Version: beta"}
            return self._release_route(method, parts[3], parts[parts.index("releases") + 1:], body)
        if parts[0] == "projects":
            return (200, {"key": parts[-1]}) if parts[-1] == ENVIRONMENT else (404, {"message": "not found"})
        store = self.flags if parts[0] == "flags" else self.segments
        prefix = 2 if parts[0] == "flags" else 3
        if method == "POST":
            if body["key"] in store:
                return 409, {"message": "already exists"}
            if parts[0] == "flags":
                defaults = body["defaults"]
                self._add_flag(body["key"], [v["value"] for v in body["variations"]],
                               False, defaults["onVariation"], defaults["offVariation"])
            else:
                self.segments[body["key"]] = self._new_segment(body["key"])
            return 201, self._view(parts[0], store[body["key"]])
        key = parts[prefix]
        if key not in store:
            return 404, {"message": f"{key} not found"}
        if method == "DELETE":
            if any(p["key"] == key for f in self.flags.values() for p in f["prerequisites"]):
                return 409, {"message": f"{key} is a prerequisite of another flag"}
            del store[key]
            return 204, {}
        if method == "PATCH":
            if "semanticpatch" not in headers.get("Content-Type", ""):
                return 400, {"message": "expected a semantic patch"}
            if body["environmentKey"] != ENVIRONMENT:
                return 400, {"message": "unknown environment"}
            changed = copy.deepcopy(store[key])
            for instruction in body["instructions"]:
                self._instruct(changed, instruction)
            store[key] = changed
            self._publish(FEATURES if parts[0] == "flags" else SEGMENTS, changed)
        return 200, self._view(parts[0], store[key])

    def _instruct(self, item: dict[str, Any], step: dict[str, Any]) -> None:
        kind = step["kind"]
        if kind in ("turnFlagOn", "turnFlagOff"):
            item["on"] = kind == "turnFlagOn"
        elif kind == "updateOffVariation":
            item["offVariation"] = self._index(item, step["variationId"])
        elif kind == "updateFallthroughVariationOrRollout":
            if "variationId" in step:
                item["fallthrough"] = {"variation": self._index(item, step["variationId"])}
            else:
                weights = step["rolloutWeights"]
                if sum(weights.values()) != 100000:
                    raise ValueError("weights must total 100000")
                item["fallthrough"] = {"rollout": {"contextKind": step["rolloutContextKind"], "variations": [
                    {"variation": self._index(item, vid), "weight": w} for vid, w in weights.items()]}}
        elif kind in ("addPrerequisite", "updatePrerequisite"):
            others = [p for p in item["prerequisites"] if p["key"] != step["key"]]
            if (len(others) == len(item["prerequisites"])) != (kind == "addPrerequisite"):
                raise ValueError(kind)
            parent = self.flags[step["key"]]
            item["prerequisites"] = [
                *others, {"key": step["key"], "variation": self._index(parent, step["variationId"])}]
        elif kind == "removeRule":
            if step["ruleId"] not in [r["id"] for r in item["rules"]]:
                raise ValueError("unknown rule")
            item["rules"] = [r for r in item["rules"] if r["id"] != step["ruleId"]]
        elif kind == "addRule":
            rule = {"id": self._id(), "clauses": step["clauses"], "description": step.get("description")}
            if "variationId" in step:
                rule["variation"] = self._index(item, step["variationId"])
            item["rules"].append(rule)
        else:
            raise ValueError(f"unsupported instruction {kind}")

    def _release_route(self, method: str, flag_key: str, rest: list[str], body: Any) -> tuple[int, Any]:
        history = self.releases.setdefault(flag_key, [])
        flag = self.flags[flag_key]
        if method == "GET":
            return 200, {"items": copy.deepcopy(history[:1]), "totalCount": len(history)}
        if method == "PUT" and rest[1:] == ["stop"]:
            self.stop_release(flag_key)
            return 200, copy.deepcopy(history[0])
        if history and history[0]["endedAt"] is None:
            return 409, {"message": "a release is already running"}
        phase = copy.deepcopy(body["phases"][0])
        if any(rule.get("description") == phase["description"] for rule in flag["rules"]):
            return 400, {"message": "duplicate rule description"}
        phase.update(ruleId=self._id(), currentStepIndex=0)
        release = {**body, "id": self._id(), "kind": "progressive", "status": "in_progress",
                   "endedAt": None, "phases": [phase]}
        flag["rules"].append(
            {"id": phase["ruleId"], "description": phase["description"], "clauses": phase["clauses"]})
        self._apply_release(flag, release)
        history.insert(0, release)
        self._publish(FEATURES, flag)
        return 201, copy.deepcopy(release)

    def _view(self, kind: str, item: dict[str, Any]) -> dict[str, Any]:
        """The REST shape: ids on variations and rules, targeting per environment."""
        rules = [{**rule, "_id": rule["id"]} for rule in item["rules"]]
        if kind == "segments":
            return {"key": item["key"], "rules": rules}
        ids = item["variationIds"]
        return {
            "key": item["key"],
            "variations": [{"_id": i, "value": v} for i, v in zip(ids, item["variations"])],
            "environments": {ENVIRONMENT: {
                "on": item["on"], "rules": rules, "fallthrough": item["fallthrough"],
                "offVariation": item["offVariation"], "prerequisites": item["prerequisites"],
            }},
        }

    def serve_http(self) -> ThreadingHTTPServer:
        """Expose the REST side on a local port, so the rest/ scripts can be tested."""
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args: Any) -> None:
                pass

            def _any(self) -> None:
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                status, payload = fake.transport(
                    self.command, self.path, json.loads(raw) if raw else None, dict(self.headers))
                data = b"" if status == 204 else json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PATCH = do_PUT = do_DELETE = _any

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        return httpd
