"""Where the monitor reads from: GitHub through `gh`, LaunchDarkly through its REST API.

Everything here is read-only. Nothing posts a comment, approves a flag, merges, or toggles.
Each reader raises SourceError with a plain-language reason, so the page can say why a
source is silent instead of showing an empty box.

LaunchDarkly: this file calls two REST endpoints, both reads.
  Get feature flag:        https://launchdarkly.com/docs/api/feature-flags/get-feature-flag
  Audit log entries:       https://launchdarkly.com/docs/api/audit-log/get-audit-log-entries
The access token goes in the Authorization header, on this machine only. It is never
logged and never sent to the browser.
"""

from __future__ import annotations

import base64
import json
import subprocess
import urllib.error
import urllib.parse
import urllib.request

APP_DIR = "801-hello-app"  # the folder the baseline step creates in your repo
# The subject of the commit `prove-setup.sh baseline` makes. The script and the app's deltas.py
# use the same text, and a test here checks the script. Change all of them together.
BASELINE_SUBJECT = "801-hello-app: login, hello, and logout baseline"


class SourceError(Exception):
    """A plain-language reason that a source could not be read."""


def run_gh(args: list) -> str:
    """Run `gh` and return its output. Hints that gh prints go to stderr, which we ignore."""
    try:
        done = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=30)
    except FileNotFoundError:
        raise SourceError("gh is not installed. Install the GitHub CLI, then run: gh auth login")
    except subprocess.TimeoutExpired:
        raise SourceError("gh took more than 30 seconds")
    if done.returncode != 0:
        lines = done.stderr.strip().splitlines()
        raise SourceError("gh: " + (lines[0] if lines else "failed"))
    return done.stdout


def detect_repo(runner=run_gh) -> str:
    """The OWNER/REPO of the repo clone the monitor was started in."""
    name = runner(["repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"]).strip()
    if not name:
        raise SourceError("gh could not tell which repo this is")
    return name


class GitHub:
    """The pull request for one branch: its commits, checks, and comments."""

    def __init__(self, repo: str, branch: str, runner=run_gh):
        self.repo, self.branch, self._runner = repo, branch, runner
        self._patches: dict = {}  # commit sha -> its server.py change. A commit never changes.
        self._sources: dict = {}  # commit sha -> server.py text at that commit

    def api(self, path: str):
        return json.loads(self._runner(["api", path]) or "null")

    def baseline_time(self):
        """When the newest baseline commit landed on the default branch, or None if there is none.

        `prove-setup.sh reset` and `baseline` start a run over, but the branch name is reused, so
        pull requests from earlier runs are still on GitHub. This time marks where this run begins.
        """
        recent = self.api(f"repos/{self.repo}/commits?per_page=100") or []
        for item in recent:  # newest first
            if item["commit"]["message"].split("\n")[0] == BASELINE_SUBJECT:
                return item["commit"]["committer"]["date"]
        return None

    def snapshot(self) -> dict:
        """Everything about the pull request for this run, or pr=None if none exists yet.

        Only pull requests opened after the newest baseline commit count, so a reset hides the
        merged and closed ones from earlier runs. Of those, the highest number wins. A pull
        request you closed during this run still shows, as closed.
        """
        owner = self.repo.split("/")[0]
        found = self.api(f"repos/{self.repo}/pulls?head={owner}:{self.branch}&state=all&per_page=5") or []
        if found:
            began = self.baseline_time()
            if began:  # ISO 8601 times in UTC compare correctly as text
                found = [item for item in found if item["created_at"] >= began]
        if not found:
            return {"pr": None, "commits": [], "check_runs": {}, "comments": []}
        pr = max(found, key=lambda item: item["number"])
        number = pr["number"]
        commits = self.api(f"repos/{self.repo}/pulls/{number}/commits?per_page=100")
        # The first analysis runs on your commit. The checks after approval run on LaunchDarkly's.
        runs = {}
        for commit in commits:
            data = self.api(f"repos/{self.repo}/commits/{commit['sha']}/check-runs?per_page=100")
            runs[commit["sha"]] = data["check_runs"]
        comments = self.api(f"repos/{self.repo}/issues/{number}/comments?per_page=100")
        return {"pr": pr, "commits": commits, "check_runs": runs, "comments": comments}

    def server_source(self, sha: str) -> str:
        """The text of server.py at a commit. Works after the branch is deleted."""
        if sha not in self._sources:
            data = self.api(f"repos/{self.repo}/contents/{APP_DIR}/server.py?ref={sha}")
            self._sources[sha] = base64.b64decode(data["content"]).decode("utf-8", "replace")
        return self._sources[sha]

    def server_patch(self, commit: dict) -> dict:
        """One commit's change to server.py, the same file the app's Code tab shows."""
        sha = commit["sha"]
        if sha not in self._patches:
            detail = self.api(f"repos/{self.repo}/commits/{sha}")
            patch = ""
            for changed in detail.get("files", []):
                if changed["filename"].endswith("server.py"):
                    patch = changed.get("patch", "")
            info = commit["commit"]
            self._patches[sha] = {
                "sha": sha,
                "subject": info["message"].split("\n")[0],
                "author": info["author"]["name"],
                "date": info["author"]["date"],
                "diff": "\n".join(patch.split("\n")[:120]),
            }
        return self._patches[sha]


class LaunchDarkly:
    """Read-only calls to the LaunchDarkly REST API for one flag in one environment."""

    def __init__(self, token: str, project: str, environment: str, host: str, opener=urllib.request.urlopen):
        self.token, self.project, self.environment = token, project, environment
        self.host = host.rstrip("/")
        self._opener = opener

    def missing(self) -> list:
        """The environment variables that are not set, by name."""
        return [name for name, value in (("LD_ACCESS_TOKEN", self.token), ("LD_PROJECT_KEY", self.project)) if not value]

    def get(self, path: str):
        """GET a REST path. Returns None on 404, raises SourceError on other failures."""
        request = urllib.request.Request(
            f"{self.host}/api/v2{path}",
            headers={"Authorization": self.token, "User-Agent": "lunch-marcoly-monitor"},
        )
        try:
            with self._opener(request, timeout=15) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            if error.code in (401, 403):
                raise SourceError(f"LaunchDarkly rejected the token ({error.code}). Check LD_ACCESS_TOKEN")
            raise SourceError(f"LaunchDarkly answered HTTP {error.code}")
        except urllib.error.URLError as error:
            raise SourceError(f"could not reach LaunchDarkly: {error.reason}")

    def flag(self, key: str):
        """The flag with this environment's targeting, or None if it does not exist."""
        return self.get(f"/flags/{self.project}/{urllib.parse.quote(key)}?env={urllib.parse.quote(self.environment)}")

    def audit(self, key: str, after_ms: int) -> list:
        """Audit log entries for the flag since `after_ms`, newest first."""
        spec = f"proj/{self.project}:env/{self.environment}:flag/{key}"
        data = self.get(f"/auditlog?spec={urllib.parse.quote(spec, safe='')}&after={int(after_ms)}&limit=20")
        return (data or {}).get("items", [])


def app_is_up(url: str, opener=urllib.request.urlopen) -> bool:
    """True when the app answers at all. Any HTTP reply counts, including a redirect or an error page."""
    try:
        with opener(url, timeout=1):
            return True
    except urllib.error.HTTPError:
        return True
    except (urllib.error.URLError, OSError):
        return False
