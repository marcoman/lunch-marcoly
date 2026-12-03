"""Tests for the monitor. Standard library only, and no network.

Run from this folder:

    python3 -m unittest test_monitor

GitHub and LaunchDarkly are replaced by fakes that return the same shapes the real ones
do, so the tests check the timeline logic, the readers, and the server without a token,
a repo, or `gh`.
"""

import base64
import http.client
import io
import json
import threading
import unittest
import urllib.error
from http.server import ThreadingHTTPServer
from pathlib import Path

import server
import sources
import timeline

SECRET = "api-secret-token-value"


def pr(**changes):
    base = {
        "number": 4,
        "title": "Add a settings page",
        "html_url": "https://github.com/me/repo/pull/4",
        "state": "open",
        "draft": False,
        "created_at": "2026-12-03T16:01:02Z",
        "merged_at": None,
        "closed_at": None,
        "head": {"sha": "cfbb8c02a451c287cc4df74f361659d546ca7330"},
    }
    return {**base, **changes}


def commit(sha, author, subject, date, bot=False):
    return {
        "sha": sha,
        "html_url": f"https://github.com/me/repo/commit/{sha}",
        "author": {"type": "Bot" if bot else "User"},
        "commit": {"message": subject + "\n\nbody", "author": {"name": author, "date": date}},
    }


def run(name, status, conclusion=None, started="2026-12-03T16:06:27Z", completed=None, title=""):
    return {
        "name": name,
        "status": status,
        "conclusion": conclusion,
        "started_at": started,
        "completed_at": completed,
        "output": {"title": title},
    }


def comment(login, body, when, bot=False):
    return {"user": {"login": login, "type": "Bot" if bot else "User"}, "body": body, "created_at": when, "html_url": ""}


PLAN = comment("launchdarkly[bot]", "**Feature flag recommended:** `settings-page`  [Review](https://x.test)", "2026-12-03T16:02:37Z", True)
APPROVE = comment("me", "@launchdarkly approve flag\r\n", "2026-12-03T16:05:39Z")
CREATED = comment("launchdarkly[bot]", "**Flag created.** LaunchDarkly created `settings-page` and wrapped it.", "2026-12-03T16:06:36Z", True)
NO_FLAG = comment("launchdarkly[bot]", "Release Autopilot suggests no changes for this pull request.", "2026-12-03T16:02:37Z", True)


class TimelineTest(unittest.TestCase):
    def test_latest_checks_keeps_the_newest_run_of_each_launchdarkly_check(self):
        runs = {
            "aaa1111": [run("LaunchDarkly / Analysis", "in_progress", started="2026-12-03T16:01:00Z"), run("GitGuardian", "completed", "success")],
            "bbb2222": [run("LaunchDarkly / Analysis", "completed", "success", started="2026-12-03T16:06:00Z", title="LaunchDarkly finished")],
        }
        checks = timeline.latest_checks(runs)
        self.assertEqual([c["name"] for c in checks], ["LaunchDarkly / Analysis"])
        self.assertEqual((checks[0]["status"], checks[0]["sha"]), ("completed", "bbb2222"))

    def test_proposal_states(self):
        self.assertEqual(timeline.proposal([])["state"], "none")
        self.assertEqual(timeline.proposal([PLAN]), {"state": "recommended", "flagKey": "settings-page", "summary": "Feature flag recommended: settings-page Review"})
        self.assertEqual(timeline.proposal([PLAN, CREATED])["state"], "created")
        self.assertEqual(timeline.proposal([NO_FLAG])["state"], "no-flag")

    def test_a_person_quoting_the_plan_is_not_the_plan(self):
        quote = comment("me", "**Feature flag recommended:** `fake`", "2026-12-03T16:03:00Z")
        self.assertEqual(timeline.proposal([quote])["state"], "none")

    def test_approved_needs_a_person(self):
        self.assertTrue(timeline.approved([PLAN, APPROVE]))
        self.assertFalse(timeline.approved([PLAN]))

    def test_events_are_newest_first_with_a_source_each(self):
        commits = [commit("93fc337aaa", "Marco", "Add a settings page", "2026-12-03T16:01:00Z"), commit("cfbb8c0bbb", "launchdarkly[bot]", "Gate it", "2026-12-03T16:06:20Z", True)]
        done = pr(state="closed", merged_at="2026-12-03T16:08:43Z")
        found = timeline.events(done, commits, {"cfbb8c0bbb": [run("LaunchDarkly / Analysis", "completed", "success", completed="2026-12-03T16:06:37Z")]}, [PLAN, APPROVE, CREATED], None, None)
        self.assertEqual(found[0]["title"], "Pull request #4 merged")
        self.assertEqual([e["at"] for e in found], sorted((e["at"] for e in found), reverse=True))
        by_title = {e["title"]: e["source"] for e in found}
        self.assertEqual(by_title["Commit 93fc337"], "you")
        self.assertEqual(by_title["Commit cfbb8c0"], "launchdarkly")
        self.assertEqual(by_title["You commented"], "you")
        self.assertEqual(by_title["LaunchDarkly created the flag settings-page"], "launchdarkly")

    def test_non_launchdarkly_checks_and_comments_stay_off_the_rail(self):
        found = timeline.events(pr(), [], {"x": [run("GitGuardian Security Checks", "completed", "success", completed="2026-12-03T16:06:30Z")]}, [comment("me", "nice work", "2026-12-03T16:03:00Z")], None, None)
        self.assertEqual([e["title"] for e in found], ["Pull request #4 opened"])

    def test_audit_entries_show_who_and_never_the_email_or_links(self):
        audit = [
            {"date": 1796316586150, "titleVerb": "turned on the flag", "member": {"firstName": "Marco", "lastName": "Morales"}, "title": "[Marco](mailto:m@x.test) turned on"},
            {"date": 1796314000000, "titleVerb": "created the flag", "token": {"name": "Release Autopilot"}},
        ]
        found = timeline.events(pr(), [], {}, [], None, audit)
        titles = {e["title"]: e["source"] for e in found}
        self.assertEqual(titles["Marco Morales turned on the flag"], "you")
        self.assertEqual(titles["Release Autopilot created the flag"], "launchdarkly")
        self.assertNotIn("mailto", json.dumps(found))

    def test_without_the_audit_log_the_flag_itself_gives_the_creation_event(self):
        found = timeline.events(pr(), [], {}, [], {"key": "settings-page", "creationDate": 1796314000000}, None)
        self.assertIn("Flag settings-page created", [e["title"] for e in found])

    def test_next_step_follows_the_run(self):
        merged = pr(state="closed", merged_at="2026-12-03T16:08:43Z")
        analysis = lambda status, conclusion="": [{"name": "LaunchDarkly / Analysis", "status": status, "conclusion": conclusion, "title": "boom"}]
        none = {"state": "none", "flagKey": "", "summary": ""}
        cases = [
            (dict(pr=None, checks=[], prop=none), "Open the pull request"),
            (dict(pr=pr(draft=True), checks=[], prop=none), "draft"),
            (dict(pr=pr(), checks=[], prop=none), "Waiting for the LaunchDarkly check"),
            (dict(pr=pr(), checks=analysis("in_progress"), prop=none), "analyzing"),
            (dict(pr=pr(), checks=analysis("completed", "failure"), prop=none), "did not succeed: boom"),
            (dict(pr=pr(), checks=analysis("completed", "success"), prop=none), "Waiting for LaunchDarkly's comment"),
            (dict(pr=pr(), checks=[], prop=timeline.proposal([PLAN])), "approve flag"),
            (dict(pr=pr(), checks=[], prop=timeline.proposal([NO_FLAG])), "suggests no flag"),
            (dict(pr=pr(), checks=[], prop=timeline.proposal([PLAN]), was_approved=True), "Waiting for LaunchDarkly to create"),
            (dict(pr=pr(), checks=[], prop=timeline.proposal([PLAN, CREATED]), was_approved=True), "Merge pull request"),
            (dict(pr=pr(state="closed"), checks=[], prop=none), "closed without merging"),
            (dict(pr=merged, checks=[], prop=none, flag_known=False), "cannot read the flag"),
            (dict(pr=merged, checks=[], prop=none, flag=None, flag_known=True), "no flag for the key"),
            (dict(pr=merged, checks=[], prop=none, flag={"on": False}, flag_known=True), "Turn the flag on in test"),
            (dict(pr=merged, checks=[], prop=none, flag={"on": True}, flag_known=True), "Done. The flag is on in test"),
        ]
        for args, expected in cases:
            args = {"was_approved": False, "flag": None, "flag_known": False, "environment": "test", **args}
            with self.subTest(expected):
                self.assertIn(expected, timeline.next_step(**args))


class FakeGh:
    """Stands in for `gh`: answers each API path from a table and remembers what was asked."""

    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def __call__(self, args):
        path = args[1]
        self.asked.append(path)
        for prefix, answer in self.answers.items():
            if path.startswith(prefix):
                return json.dumps(answer)
        raise sources.SourceError(f"gh: Not Found ({path})")


def baseline_commit(date):
    return {"commit": {"message": sources.BASELINE_SUBJECT + "\n", "committer": {"date": date}}}


def main_commit(subject, date):
    return {"commit": {"message": subject, "committer": {"date": date}}}


class SourcesTest(unittest.TestCase):
    def test_the_baseline_subject_matches_the_script_that_makes_it(self):
        script = Path(__file__).resolve().parents[2] / "801-hello-app" / "scripts" / "prove-setup.sh"
        self.assertIn(f'git commit -m "{sources.BASELINE_SUBJECT}"', script.read_text())

    def test_pull_requests_from_before_the_latest_baseline_are_ignored(self):
        """After a reset, the old merged PRs share the branch name. They are not this run."""
        old = pr(number=4, created_at="2026-12-03T16:01:02Z", merged_at="2026-12-03T16:08:43Z", state="closed")
        gh = FakeGh(
            {
                "repos/me/repo/pulls?head=": [old, pr(number=3, created_at="2026-12-03T14:40:28Z")],
                "repos/me/repo/commits?per_page": [
                    main_commit("801-hello-app: login", "2026-12-03T18:10:00Z"),  # not the baseline
                    baseline_commit("2026-12-03T18:05:00Z"),
                    main_commit("Merge pull request #4", "2026-12-03T16:08:43Z"),
                ],
            }
        )
        data = sources.GitHub("me/repo", "801-settings-page", gh).snapshot()
        self.assertIsNone(data["pr"])
        self.assertEqual(data["commits"], [])

    def test_a_pull_request_opened_after_the_baseline_wins_even_if_you_closed_it(self):
        old = pr(number=4, created_at="2026-12-03T16:01:02Z", merged_at="2026-12-03T16:08:43Z", state="closed")
        new = pr(number=5, created_at="2026-12-03T18:20:00Z", state="closed", closed_at="2026-12-03T18:22:00Z")
        gh = FakeGh(
            {
                "repos/me/repo/pulls?head=": [old, new],
                "repos/me/repo/commits?per_page": [baseline_commit("2026-12-03T18:05:00Z")],
                "repos/me/repo/pulls/5/commits": [],
                "repos/me/repo/issues/5/comments": [],
            }
        )
        data = sources.GitHub("me/repo", "801-settings-page", gh).snapshot()
        self.assertEqual(data["pr"]["number"], 5)
        self.assertEqual(data["pr"]["state"], "closed")

    def test_with_no_baseline_commit_nothing_is_hidden(self):
        """A repo that was not set up with the baseline step still gets its newest PR."""
        gh = FakeGh(
            {
                "repos/me/repo/pulls?head=": [pr(number=2)],
                "repos/me/repo/commits?per_page": [main_commit("Initial commit", "2026-12-01T00:00:00Z")],
                "repos/me/repo/pulls/2/commits": [],
                "repos/me/repo/issues/2/comments": [],
            }
        )
        self.assertEqual(sources.GitHub("me/repo", "b", gh).snapshot()["pr"]["number"], 2)

    def test_snapshot_uses_the_newest_pull_request_from_the_branch(self):
        gh = FakeGh(
            {
                "repos/me/repo/pulls?head=me:801-settings-page": [pr(number=2), pr(number=4), pr(number=3)],
                "repos/me/repo/commits?per_page": [baseline_commit("2026-12-01T00:00:00Z")],
                "repos/me/repo/pulls/4/commits": [commit("aaa", "Marco", "x", "2026-12-03T16:01:00Z")],
                "repos/me/repo/commits/aaa/check-runs": {"check_runs": [run("LaunchDarkly / Analysis", "completed", "success")]},
                "repos/me/repo/issues/4/comments": [PLAN],
            }
        )
        data = sources.GitHub("me/repo", "801-settings-page", gh).snapshot()
        self.assertEqual(data["pr"]["number"], 4)
        self.assertEqual(list(data["check_runs"]), ["aaa"])
        self.assertEqual(len(data["comments"]), 1)

    def test_no_pull_request_yet(self):
        gh = FakeGh({"repos/me/repo/pulls?head=": []})
        self.assertIsNone(sources.GitHub("me/repo", "b", gh).snapshot()["pr"])

    def test_a_commit_diff_is_read_once_and_trimmed_to_server_py(self):
        patch = "\n".join(f"+line {n}" for n in range(300))
        gh = FakeGh({"repos/me/repo/commits/aaa": {"files": [{"filename": "801-hello-app/requirements.txt", "patch": "+sdk"}, {"filename": "801-hello-app/server.py", "patch": patch}]}})
        github = sources.GitHub("me/repo", "b", gh)
        first = github.server_patch(commit("aaa", "Marco", "Add it", "2026-12-03T16:01:00Z"))
        github.server_patch(commit("aaa", "Marco", "Add it", "2026-12-03T16:01:00Z"))
        self.assertEqual(len(first["diff"].splitlines()), 120)
        self.assertEqual(first["subject"], "Add it")
        self.assertEqual(len(gh.asked), 1)

    def test_server_source_is_decoded(self):
        text = "FLAG = 'k'\n"
        gh = FakeGh({"repos/me/repo/contents/801-hello-app/server.py?ref=abc": {"content": base64.b64encode(text.encode()).decode()}})
        self.assertEqual(sources.GitHub("me/repo", "b", gh).server_source("abc"), text)

    def test_gh_failures_become_plain_messages(self):
        def broken(args):
            raise sources.SourceError("gh: not logged in")

        with self.assertRaises(sources.SourceError):
            sources.GitHub("me/repo", "b", broken).snapshot()


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class LaunchDarklyTest(unittest.TestCase):
    def client(self, opener, token=SECRET, project="proj"):
        return sources.LaunchDarkly(token, project, "production", "https://ld.test/", opener)

    def test_missing_variables_are_named(self):
        self.assertEqual(self.client(None, token="", project="").missing(), ["LD_ACCESS_TOKEN", "LD_PROJECT_KEY"])
        self.assertEqual(self.client(None).missing(), [])

    def test_the_token_goes_in_the_authorization_header_as_is(self):
        seen = {}

        def opener(request, timeout):
            seen["auth"], seen["url"] = request.get_header("Authorization"), request.full_url
            return FakeResponse(b'{"key": "settings-page"}')

        self.client(opener).flag("settings-page")
        self.assertEqual(seen["auth"], SECRET)
        self.assertEqual(seen["url"], "https://ld.test/api/v2/flags/proj/settings-page?env=production")

    def test_a_missing_flag_is_none_not_an_error(self):
        def opener(request, timeout):
            raise urllib.error.HTTPError(request.full_url, 404, "nf", {}, None)

        self.assertIsNone(self.client(opener).flag("gone"))

    def test_a_rejected_token_is_reported_without_the_token(self):
        def opener(request, timeout):
            raise urllib.error.HTTPError(request.full_url, 401, "no", {}, None)

        with self.assertRaises(sources.SourceError) as caught:
            self.client(opener).flag("k")
        self.assertIn("401", str(caught.exception))
        self.assertNotIn(SECRET, str(caught.exception))

    def test_the_audit_log_is_asked_for_this_flag_and_environment_since_the_pr(self):
        seen = {}

        def opener(request, timeout):
            seen["url"] = request.full_url
            return FakeResponse(b'{"items": [{"date": 1}]}')

        items = self.client(opener).audit("settings-page", 1796313962000)
        self.assertEqual(items, [{"date": 1}])
        self.assertIn("spec=proj%2Fproj%3Aenv%2Fproduction%3Aflag%2Fsettings-page", seen["url"])
        self.assertIn("after=1796313962000", seen["url"])

    def test_the_app_check_counts_any_reply(self):
        self.assertTrue(sources.app_is_up("http://x", lambda url, timeout: FakeResponse(b"")))

        def refused(url, timeout):
            raise urllib.error.URLError("refused")

        self.assertFalse(sources.app_is_up("http://x", refused))


GATE = 'SETTINGS_PAGE_FLAG = "settings-page"\ndef flag_on(flag_key, user):\n    return client.variation(flag_key, ctx, False)\nflag_on(SETTINGS_PAGE_FLAG, u)\n'


class FakeGitHub:
    def __init__(self, data=None, source=GATE, fail=None):
        self.data, self.source, self.fail, self.snapshots = data, source, fail, 0

    def snapshot(self):
        self.snapshots += 1
        if self.fail:
            raise sources.SourceError(self.fail)
        return self.data

    def server_source(self, sha):
        return self.source

    def server_patch(self, commit):
        return {"sha": commit["sha"], "subject": "s", "author": commit["commit"]["author"]["name"], "date": "d", "diff": "+x"}


class FakeLd:
    environment = "production"

    def __init__(self, missing=(), flag=None):
        self._missing, self._flag = list(missing), flag

    def missing(self):
        return self._missing

    def flag(self, key):
        return self._flag

    def audit(self, key, after_ms):
        return []


def merged_data():
    return {
        "pr": pr(state="closed", merged_at="2026-12-03T16:08:43Z"),
        "commits": [commit("aaa", "Marco", "Add", "2026-12-03T16:01:00Z"), commit("bbb", "launchdarkly[bot]", "Gate", "2026-12-03T16:06:20Z", True)],
        "check_runs": {"bbb": [run("LaunchDarkly / Analysis", "completed", "success", completed="2026-12-03T16:06:37Z")]},
        "comments": [PLAN, APPROVE, CREATED],
    }


class MonitorTest(unittest.TestCase):
    def monitor(self, github, ld, ttl=60):
        return server.Monitor(github, "gh is not ready", ld, "801-settings-page", "http://127.0.0.1:18010", ttl, app_check=lambda url: True)

    def test_state_reads_the_flag_key_from_the_code_and_the_flag_from_launchdarkly(self):
        flag = {"key": "settings-page", "creationDate": 1796314000000, "environments": {"production": {"on": True}}}
        state = self.monitor(FakeGitHub(merged_data()), FakeLd(flag=flag)).state()
        self.assertEqual(state["flag"], {"key": "settings-page", "known": True, "exists": True, "on": True, "environment": "production"})
        self.assertIn("Done. The flag is on in production", state["next"])
        self.assertEqual([c["launchdarkly"] for c in state["changes"]], [False, True])
        self.assertEqual(state["pr"]["state"], "merged")

    def test_the_plan_names_the_key_when_the_code_has_no_gate_yet(self):
        data = merged_data()
        data["pr"] = pr()
        data["comments"] = [PLAN]
        state = self.monitor(FakeGitHub(data, source="print('baseline')\n"), FakeLd(flag=None)).state()
        self.assertEqual(state["flag"]["key"], "settings-page")
        self.assertFalse(state["flag"]["exists"])

    def test_launchdarkly_not_set_up_names_the_variables_and_github_still_works(self):
        state = self.monitor(FakeGitHub(merged_data()), FakeLd(missing=["LD_ACCESS_TOKEN"])).state()
        self.assertFalse(state["sources"]["launchdarkly"]["ok"])
        self.assertIn("LD_ACCESS_TOKEN", state["sources"]["launchdarkly"]["message"])
        self.assertTrue(state["sources"]["github"]["ok"])
        self.assertGreater(len(state["events"]), 3)

    def test_github_down_still_gives_a_state_with_the_reason(self):
        state = self.monitor(FakeGitHub(fail="gh: not logged in"), FakeLd()).state()
        self.assertEqual(state["sources"]["github"], {"ok": False, "message": "gh: not logged in"})
        self.assertIsNone(state["pr"])
        self.assertIn("Open the pull request", state["next"])

    def test_no_repo_gives_the_startup_reason(self):
        state = self.monitor(None, FakeLd()).state()
        self.assertEqual(state["sources"]["github"]["message"], "gh is not ready")

    def test_pages_share_one_read_within_the_poll_interval(self):
        github = FakeGitHub(merged_data())
        monitor = self.monitor(github, FakeLd())
        monitor.state()
        monitor.state()
        self.assertEqual(github.snapshots, 1)

    def test_the_state_never_carries_the_token(self):
        ld = sources.LaunchDarkly(SECRET, "proj", "production", "https://ld.test", lambda *a, **k: FakeResponse(b"null"))
        state = server.Monitor(FakeGitHub(merged_data()), "", ld, "b", "http://127.0.0.1:18010", 60, app_check=lambda url: True).state()
        self.assertNotIn(SECRET, json.dumps(state))


class HttpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        monitor = server.Monitor(FakeGitHub(merged_data()), "", FakeLd(), "801-settings-page", "http://127.0.0.1:18010", 60, app_check=lambda url: True)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(monitor))
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def request(self, method, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        conn.request(method, path)
        response = conn.getresponse()
        body = response.read()
        conn.close()
        return response, body

    def test_port_is_the_series_port(self):
        self.assertEqual(server.PORT, 18000)

    def test_the_page_uses_the_lab_header_tabs_and_the_shared_files(self):
        _, page = self.request("GET", "/")
        text = page.decode()
        self.assertIn("LaunchDarkly · lab", text)
        self.assertIn("/static/app.css", text)
        self.assertIn("/static/theme.js", text)
        self.assertIn("/static/cue.js", text)
        _, drawer = self.request("GET", "/static/drawer.html")
        for tab in ("Timeline", "Changes", "About", "Steps"):
            self.assertIn(f">{tab}<", drawer.decode())
        self.assertIn("launchdarkly.com/docs/home/release-autopilot", drawer.decode())

    def test_state_is_json(self):
        response, body = self.request("GET", "/api/state")
        self.assertEqual(response.status, 200)
        state = json.loads(body)
        self.assertEqual(set(state), {"updated", "config", "sources", "pr", "checks", "proposal", "flag", "events", "changes", "next"})

    def test_static_files_come_from_an_allowlist(self):
        for name in ("app.css", "theme.js", "cue.js", "monitor.css", "monitor.js", "drawer.html"):
            self.assertEqual(self.request("GET", f"/static/{name}")[0].status, 200, name)
        for path in ("/static/server.py", "/static/../server.py", "/static/%2e%2e/server.py", "/nope"):
            self.assertEqual(self.request("GET", path)[0].status, 404, path)

    def test_it_only_reads(self):
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            response, _ = self.request(method, "/api/state")
            self.assertEqual(response.status, 405, method)
            self.assertEqual(response.getheader("Allow"), "GET, HEAD")

    def test_head_has_no_body(self):
        response, body = self.request("HEAD", "/")
        self.assertEqual((response.status, body), (200, b""))


if __name__ == "__main__":
    unittest.main()
