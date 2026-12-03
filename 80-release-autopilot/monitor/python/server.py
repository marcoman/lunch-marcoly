"""The monitor: a read-only companion for the 80 series. Standard library only.

Run it from your private repo clone, so `gh` finds the repo, then open http://127.0.0.1:18000

    python3 server.py

It watches the pull request for one branch and the flag in one LaunchDarkly environment,
and draws what Release Autopilot is doing: a timeline of events, the current state of the
PR, checks, plan, and flag, the PR's own commits as short diffs, and the 801 app beside
them. It never approves, merges, or toggles. The scripts act. The monitor only reads.

Settings, all from the environment (none are required except for the flag card):
    MONITOR_REPO          OWNER/REPO. Default: the repo of the folder you ran it in
    MONITOR_BRANCH        the PR's branch. Default: 801-settings-page
    MONITOR_APP_URL       the app to frame. Default: http://127.0.0.1:18010
    MONITOR_POLL_SECONDS  how often to ask GitHub and LaunchDarkly. Default: 10
    LD_ACCESS_TOKEN       a LaunchDarkly API access token (LD_API_ACCESS_TOKEN also works)
    LD_PROJECT_KEY        the LaunchDarkly project
    LD_ENVIRONMENT_KEY    the environment to read the flag in. Default: test

LaunchDarkly: the flag card and the flag events come from the REST API (a flag read and
the audit log), on this machine only. See sources.py. The token never goes to the browser.
Docs: https://launchdarkly.com/docs/home/release-autopilot
"""

from __future__ import annotations

import ast
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
SERIES = HERE.parents[1]  # 80-release-autopilot

# Reuse the app's flag key reader, so the monitor and prove-setup.sh agree on the key.
sys.path.insert(0, str(SERIES / "801-hello-app" / "scripts"))
import flag_key  # noqa: E402

import sources  # noqa: E402
import timeline  # noqa: E402

PORT = 18000
STATIC_DIR = HERE / "static"
SHARED_DIR = SERIES / "801-hello-app" / "app" / "static"  # the lab's stylesheet, theme toggle, and sound cues

# Only these files are served, at /static/<name>. The three shared files come from the 801 app,
# so the look, the theme choice, and the status sounds have one source.
STATIC_FILES = {
    "app.css": SHARED_DIR / "app.css",
    "theme.js": SHARED_DIR / "theme.js",
    "cue.js": SHARED_DIR / "cue.js",
    "monitor.css": STATIC_DIR / "monitor.css",
    "monitor.js": STATIC_DIR / "monitor.js",
    "drawer.html": STATIC_DIR / "drawer.html",
}
CONTENT_TYPES = {".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".html": "text/html; charset=utf-8"}
MAX_CHANGES = 6


class Monitor:
    """Reads the sources, at most once per `ttl` seconds however many pages are open."""

    def __init__(self, github, github_error: str, ld, branch: str, app_url: str, ttl: float, app_check=sources.app_is_up):
        self.github, self.github_error = github, github_error
        self.ld, self.branch, self.app_url, self.ttl = ld, branch, app_url, ttl
        self._app_check = app_check
        self._lock = threading.Lock()
        self._cache: dict = {}
        self._stamp = 0.0
        self._keys: dict = {}  # head commit sha -> the flag key found in server.py there

    def state(self) -> dict:
        with self._lock:
            if not self._cache or time.time() - self._stamp >= self.ttl:
                self._cache = self._read()
                self._stamp = time.time()
            return self._cache

    def _code_flag_key(self, sha: str) -> str:
        """The flag key that server.py passes to variation(), at this commit. Empty if none."""
        if sha not in self._keys:
            try:
                keys = flag_key.keys_in(ast.parse(self.github.server_source(sha)))
            except (sources.SourceError, SyntaxError):
                keys = set()
            self._keys[sha] = sorted(keys)[0] if len(keys) == 1 else ""
        return self._keys[sha]

    def _read(self) -> dict:
        status = {
            "github": {"ok": True, "message": ""},
            "launchdarkly": {"ok": True, "message": ""},
            "app": {"ok": self._app_check(self.app_url), "message": ""},
        }
        if not status["app"]["ok"]:
            status["app"]["message"] = f"Nothing answers at {self.app_url}. Start the app there"

        data = {"pr": None, "commits": [], "check_runs": {}, "comments": []}
        if self.github is None:
            status["github"] = {"ok": False, "message": self.github_error}
        else:
            try:
                data = self.github.snapshot()
            except sources.SourceError as error:
                status["github"] = {"ok": False, "message": str(error)}
        pr = data["pr"]

        checks = timeline.latest_checks(data["check_runs"])
        prop = timeline.proposal(data["comments"])
        key = ""
        if pr:
            key = self._code_flag_key(pr["head"]["sha"]) or prop["flagKey"]

        flag, audit, flag_known = None, None, False
        if self.ld.missing():
            status["launchdarkly"] = {"ok": False, "message": "Not set up. Set " + " and ".join(self.ld.missing())}
        elif key:
            try:
                flag = self.ld.flag(key)
                flag_known = True
                after_ms = int(timeline.epoch(pr["created_at"]) * 1000)
                audit = self.ld.audit(key, after_ms)
            except sources.SourceError as error:
                status["launchdarkly"] = {"ok": False, "message": str(error)}
        else:
            flag_known = pr is not None and bool(pr.get("merged_at"))

        changes = []
        if pr and self.github:
            try:
                changes = [self.github.server_patch(c) for c in data["commits"][:MAX_CHANGES]]
                for change in changes:
                    change["launchdarkly"] = "launchdarkly" in change["author"].lower()
            except sources.SourceError as error:
                status["github"] = {"ok": False, "message": f"could not read the commit diffs: {error}"}

        environment = self.ld.environment
        card = self._flag_card(key, flag, flag_known)
        return {
            "updated": time.time(),
            "config": {"branch": self.branch, "environment": environment, "appUrl": self.app_url, "pollSeconds": self.ttl},
            "sources": status,
            "pr": None
            if pr is None
            else {
                "number": pr["number"],
                "title": pr["title"],
                "url": pr["html_url"],
                "state": "merged" if pr.get("merged_at") else pr["state"],
                "draft": pr.get("draft", False),
                "head": pr["head"]["sha"][:7],
            },
            "checks": checks,
            "proposal": prop,
            "flag": card,
            "events": timeline.events(pr, data["commits"], data["check_runs"], data["comments"], flag, audit) if pr else [],
            "changes": changes,
            # next_step wants only whether the flag exists and is on, not LaunchDarkly's whole payload.
            "next": timeline.next_step(pr, checks, prop, timeline.approved(data["comments"]), {"on": card["on"]} if card["exists"] else None, flag_known, environment),
        }

    def _flag_card(self, key: str, flag, known: bool):
        if not key:
            return {"key": "", "known": known, "exists": False, "on": None, "environment": self.ld.environment}
        on = None
        if flag:
            on = bool(flag.get("environments", {}).get(self.ld.environment, {}).get("on"))
        return {"key": key, "known": known, "exists": flag is not None, "on": on, "environment": self.ld.environment}


def make_handler(monitor: Monitor):
    """Build the request handler around one Monitor. Read-only: GET and HEAD, nothing else."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            if "/api/state" not in (args[0] if args else ""):  # the page polls. Keep the log readable
                super().log_message(fmt, *args)

        def send_bytes(self, status: int, content_type: str, body: bytes, head_only: bool = False) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if not head_only:
                self.wfile.write(body)

        def route(self, head_only: bool) -> None:
            path = self.path.partition("?")[0]
            if path == "/api/state":
                try:
                    body = json.dumps(monitor.state()).encode()
                except Exception as error:  # a bug in the monitor should show on the page, not hang it
                    print(f"monitor error: {error!r}", file=sys.stderr)
                    body = json.dumps({"error": f"the monitor hit a bug: {error!r}"}).encode()
                    return self.send_bytes(500, "application/json", body, head_only)
                return self.send_bytes(200, "application/json", body, head_only)
            name = "index.html" if path == "/" else path[len("/static/"):] if path.startswith("/static/") else None
            file = STATIC_DIR / "index.html" if name == "index.html" else STATIC_FILES.get(name or "")
            if file is None or not file.is_file():
                return self.send_bytes(404, "text/plain; charset=utf-8", b"Not found", head_only)
            self.send_bytes(200, CONTENT_TYPES[file.suffix], file.read_bytes(), head_only)

        def do_GET(self) -> None:
            self.route(head_only=False)

        def do_HEAD(self) -> None:
            self.route(head_only=True)

        def refuse(self) -> None:
            self.send_response(405)
            self.send_header("Allow", "GET, HEAD")
            self.send_header("Content-Length", "0")
            self.end_headers()

        do_POST = do_PUT = do_PATCH = do_DELETE = refuse

    return Handler


def main() -> None:
    branch = os.environ.get("MONITOR_BRANCH", "801-settings-page")
    repo, github, github_error = os.environ.get("MONITOR_REPO", ""), None, ""
    try:
        repo = repo or sources.detect_repo()
        github = sources.GitHub(repo, branch)
    except sources.SourceError as error:
        github_error = f"{error}. Run the monitor from your repo clone, or set MONITOR_REPO=OWNER/REPO"

    ld = sources.LaunchDarkly(
        token=os.environ.get("LD_ACCESS_TOKEN") or os.environ.get("LD_API_ACCESS_TOKEN", ""),
        project=os.environ.get("LD_PROJECT_KEY", ""),
        environment=os.environ.get("LD_ENVIRONMENT_KEY", "test"),
        host=os.environ.get("LD_API_HOST", "https://app.launchdarkly.com"),
    )
    ttl = max(3.0, float(os.environ.get("MONITOR_POLL_SECONDS", "10")))
    monitor = Monitor(github, github_error, ld, branch, os.environ.get("MONITOR_APP_URL", "http://127.0.0.1:18010"), ttl)

    print(f"monitor on http://127.0.0.1:{PORT}  (read-only)")
    print(f"  GitHub:        {repo + '  branch ' + branch if github else 'not ready: ' + github_error}")
    print(f"  LaunchDarkly:  {'environment ' + ld.environment if not ld.missing() else 'flag card off. Set ' + ' and '.join(ld.missing())}")
    print(f"  app frame:     {monitor.app_url}")
    ThreadingHTTPServer(("127.0.0.1", PORT), make_handler(monitor)).serve_forever()


if __name__ == "__main__":
    main()
