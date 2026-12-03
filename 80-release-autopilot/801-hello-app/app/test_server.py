"""Smoke test for the 801 baseline app. Standard library only.

Run from this folder:

    python3 -m unittest test_server

It starts the app on a free port, checks the pages, the static files, and the Code tab's
data, then stops. The code-delta tests build throwaway git repos in a temp folder, so they
need git and skip without it. The ld_debug tests that need the LaunchDarkly SDK talk to a
fake LaunchDarkly stream on localhost and skip when the SDK is not installed. Nothing here
touches the real LaunchDarkly or GitHub.
"""

import http.client
import importlib.util
import io
import json
import logging
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import deltas
import gitinfo
import ld_debug
import server


class SmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Port 0 asks the OS for a free port, so the test never clashes with a running app.
        cls.httpd = HTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def request(self, method, path, body=None, headers=None):
        # http.client does not follow redirects, so tests can check the 303s.
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        conn.request(method, path, body=body, headers=headers or {})
        response = conn.getresponse()
        data = response.read()
        conn.close()
        return response, data

    def login_cookie(self):
        response, _ = self.request(
            "POST",
            "/login",
            body="user=demo&password=demo",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(response.status, 303)
        return response.getheader("Set-Cookie").split(";")[0]

    def test_port_is_the_series_port(self):
        self.assertEqual(server.PORT, 18010)

    def test_login_page_has_layout_theme_and_drawer(self):
        response, data = self.request("GET", "/login")
        self.assertEqual(response.status, 200)
        self.assertIn("LaunchDarkly · lab".encode(), data)
        self.assertIn(b'href="/static/app.css"', data)
        self.assertIn(b'src="/static/theme.js"', data)
        self.assertIn(b'id="drawer"', data)

    def test_header_names_the_app_like_the_10_and_20_series(self):
        _, data = self.request("GET", "/login")
        self.assertIn(b'<span class="app-banner">801-hello-app[python]</span>', data)

    def test_every_page_has_a_version_footer(self):
        for path in ("/login", "/nope"):
            _, data = self.request("GET", path)
            self.assertIn(b'<footer class="version">', data, path)

    def test_pages_load_the_sound_and_live_scripts(self):
        _, data = self.request("GET", "/login")
        self.assertIn(b'src="/static/cue.js"', data)
        self.assertIn(b'src="/static/live.js"', data)

    def test_background_polls_are_not_logged_but_page_views_are(self):
        """live.js asks for the page every few seconds. Those requests would bury the ld_debug lines."""
        for headers, expect_line in (({"X-Lab-Poll": "1"}, False), ({}, True)):
            with mock.patch("sys.stderr", new_callable=io.StringIO) as err:
                self.request("GET", "/login", headers=headers)
                time.sleep(0.05)  # the server thread logs after it replies
            self.assertEqual("GET /login" in err.getvalue(), expect_line, headers)

    def test_wrong_password_is_rejected(self):
        response, _ = self.request(
            "POST",
            "/login",
            body="user=demo&password=wrong",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(response.status, 401)

    def test_login_then_hello(self):
        cookie = self.login_cookie()
        response, data = self.request("GET", "/hello", headers={"Cookie": cookie})
        self.assertEqual(response.status, 200)
        self.assertIn(b"Hello, demo!", data)

    def test_hello_requires_login(self):
        response, _ = self.request("GET", "/hello")
        self.assertEqual(response.status, 303)
        self.assertEqual(response.getheader("Location"), "/login")

    def test_logout_ends_the_session(self):
        cookie = self.login_cookie()
        response, _ = self.request("GET", "/logout", headers={"Cookie": cookie})
        self.assertEqual(response.status, 303)
        response, _ = self.request("GET", "/hello", headers={"Cookie": cookie})
        self.assertEqual(response.status, 303)
        self.assertEqual(response.getheader("Location"), "/login")

    def test_static_files_are_served(self):
        response, _ = self.request("GET", "/static/app.css")
        self.assertEqual(response.status, 200)
        self.assertIn("text/css", response.getheader("Content-Type"))
        response, data = self.request("GET", "/static/drawer.html")
        self.assertEqual(response.status, 200)
        self.assertIn(b'data-tab="code"', data)
        for name in ("drawer.js", "theme.js", "cue.js", "live.js"):
            response, _ = self.request("GET", "/static/" + name)
            self.assertEqual(response.status, 200, name)

    def test_static_only_serves_the_allowlist(self):
        for path in ("/static/server.py", "/static/../server.py", "/static/%2e%2e/server.py"):
            response, _ = self.request("GET", path)
            self.assertEqual(response.status, 404, path)

    def test_source_is_no_longer_served(self):
        response, _ = self.request("GET", "/source/server.py")
        self.assertEqual(response.status, 404)

    def test_code_deltas_endpoint_returns_json(self):
        response, data = self.request("GET", "/code/deltas")
        self.assertEqual(response.status, 200)
        self.assertIn("application/json", response.getheader("Content-Type"))
        body = json.loads(data)
        # Which status you get depends on where the test runs: the lab folder has no
        # baseline commit, and a clone of your private repo does.
        self.assertIn(body["status"], {"ok", "no-baseline", "no-git"})
        self.assertIsInstance(body["deltas"], list)


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class CodeDeltasTest(unittest.TestCase):
    """deltas.code_deltas against throwaway repos: nothing, then Settings, then the flag gate."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.app = self.root / "801-hello-app"
        self.app.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args, author="Test User"):
        # Signing and identity are set per call, so the test ignores your git config.
        subprocess.run(
            ["git", "-c", "commit.gpgsign=false", "-c", f"user.name={author}",
             "-c", "user.email=test@example.com", *args],
            cwd=self.root, check=True, capture_output=True,
        )

    def commit(self, text, subject, author="Test User"):
        (self.app / "server.py").write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", subject, author=author)

    def test_not_a_repo(self):
        self.assertEqual(deltas.code_deltas(self.app)["status"], "no-git")

    def test_repo_without_the_baseline_commit(self):
        self.git("init", "-q")
        self.commit("print('hi')\n", "something else")
        self.assertEqual(deltas.code_deltas(self.app)["status"], "no-baseline")

    def test_baseline_alone_shows_nothing(self):
        self.git("init", "-q")
        self.commit("print('hi')\n", deltas.BASELINE_SUBJECT)
        result = deltas.code_deltas(self.app)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["deltas"], [])

    def test_settings_then_flag_gate_are_separate_deltas(self):
        self.git("init", "-q")
        self.commit("print('hi')\n", "before the baseline")
        self.commit("print('hi')\nprint('baseline')\n", deltas.BASELINE_SUBJECT)
        self.commit("print('hi')\nprint('baseline')\nprint('settings')\n", "Add a settings page")
        self.commit(
            "print('hi')\nprint('baseline')\nprint('settings')\nprint('flag gate')\n",
            "Gate the settings page behind a flag",
            author="launchdarkly[bot]",
        )
        result = deltas.code_deltas(self.app)
        self.assertEqual(result["status"], "ok")
        self.assertEqual([d["subject"] for d in result["deltas"]],
                         ["Add a settings page", "Gate the settings page behind a flag"])
        self.assertIn("+print('settings')", result["deltas"][0]["diff"])
        self.assertNotIn("flag gate", result["deltas"][0]["diff"])
        self.assertEqual(result["deltas"][1]["author"], "launchdarkly[bot]")
        self.assertTrue(result["deltas"][1]["diff"].startswith("@@"))

    def test_second_baseline_after_a_reset_starts_over(self):
        self.git("init", "-q")
        self.commit("a\n", deltas.BASELINE_SUBJECT)
        self.commit("a\nb\n", "Add a settings page")
        self.commit("a\n", deltas.BASELINE_SUBJECT)
        self.assertEqual(deltas.code_deltas(self.app)["deltas"], [])


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class LiveLinksTest(unittest.TestCase):
    """live.js decides what changed in the header by comparing links. That part runs without a browser."""

    def diff(self, before, after):
        script = (
            "const {diffLinks} = require('./static/live.js');"
            f"console.log(JSON.stringify(diffLinks({json.dumps(before)}, {json.dumps(after)})));"
        )
        done = subprocess.run(["node", "-e", script], cwd=Path(__file__).parent, capture_output=True, text=True, check=True)
        return json.loads(done.stdout)

    def link(self, href, text=None):
        return {"href": href, "text": text or href.strip("/").title()}

    def test_a_new_link_is_added(self):
        before = [self.link("/hello"), self.link("/logout")]
        after = [self.link("/hello"), self.link("/settings"), self.link("/logout")]
        result = self.diff(before, after)
        self.assertEqual([item["href"] for item in result["added"]], ["/settings"])
        self.assertEqual(result["removed"], [])

    def test_a_missing_link_is_removed(self):
        before = [self.link("/hello"), self.link("/settings"), self.link("/logout")]
        after = [self.link("/hello"), self.link("/logout")]
        result = self.diff(before, after)
        self.assertEqual([item["href"] for item in result["removed"]], ["/settings"])
        self.assertEqual(result["added"], [])

    def test_the_same_links_are_no_change(self):
        links = [self.link("/hello"), self.link("/logout")]
        self.assertEqual(self.diff(links, links), {"added": [], "removed": []})


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class GitInfoTest(unittest.TestCase):
    """The footer: which commit is running, and when the checkout has moved on."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.app = self.root / "801-hello-app"
        self.app.mkdir()
        self.git("init", "-q", "-b", "main")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(
            ["git", "-c", "commit.gpgsign=false", "-c", "user.name=Test", "-c", "user.email=t@example.com", *args],
            cwd=self.root, check=True, capture_output=True,
        )

    def commit(self, text, subject):
        (self.app / "server.py").write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", subject)

    def test_not_a_git_checkout(self):
        with tempfile.TemporaryDirectory() as plain:
            self.assertIsNone(gitinfo.read(Path(plain)))
            self.assertIn("not running from a git checkout", gitinfo.footer(None, None, 0))

    def test_reads_branch_hash_subject_and_cleanliness(self):
        self.commit("a\n", "Add a settings page")
        info = gitinfo.read(self.app)
        self.assertEqual((info["branch"], info["subject"], info["dirty"]), ("main", "Add a settings page", False))
        self.assertRegex(info["hash"], r"^[0-9a-f]{7,}$")
        (self.app / "server.py").write_text("a\nb\n")
        self.assertTrue(gitinfo.read(self.app)["dirty"])

    def test_untracked_files_are_not_local_edits(self):
        """The Settings page writes data/settings.json. That is not a change to the code."""
        self.commit("a\n", "base")
        (self.app / "settings.json").write_text("{}")
        self.assertFalse(gitinfo.read(self.app)["dirty"])

    def test_footer_matches_while_nothing_moves(self):
        self.commit("a\n", "base")
        info = gitinfo.read(self.app)
        html = gitinfo.footer(info, gitinfo.read(self.app), 0)
        self.assertIn(info["hash"], html)
        self.assertNotIn("Restart", html)

    def test_footer_says_restart_after_a_new_commit_or_a_branch_switch(self):
        self.commit("a\n", "base")
        running = gitinfo.read(self.app)
        self.git("switch", "-q", "-c", "801-settings-page")
        self.commit("a\nb\n", "Add a settings page")
        html = gitinfo.footer(running, gitinfo.read(self.app), 0)
        self.assertIn("Restart the app to run it", html)
        self.assertIn("801-settings-page", html)
        self.assertIn(running["hash"], html)

    def test_a_hostile_commit_subject_is_escaped_and_long_ones_are_cut(self):
        self.commit("a\n", '<script>alert(1)</script> ' + "x" * 200)
        html = gitinfo.footer(gitinfo.read(self.app), None, 0)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("…", html)


HAVE_SDK = importlib.util.find_spec("ldclient") is not None


def flag_json(value: bool, version: int) -> dict:
    """A boolean flag as LaunchDarkly's stream sends it: on, serving `value` to everyone."""
    return {
        "key": "settings-page",
        "version": version,
        "on": True,
        "salt": "s",
        "fallthrough": {"variation": 0 if value else 1},
        "offVariation": 1,
        "variations": [True, False],
    }


class FakeStream(ThreadingHTTPServer):
    """Just enough of LaunchDarkly's streaming endpoint for the SDK: one flag, then patches.

    `status` other than 200 makes it answer every request with that error, such as 401
    for a rejected SDK key.
    """

    daemon_threads = True

    def __init__(self, status: int = 200):
        super().__init__(("127.0.0.1", 0), FakeStreamHandler)
        self.status = status
        self.events: queue.Queue = queue.Queue()
        self.url = f"http://127.0.0.1:{self.server_address[1]}"
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def push(self, event: str, data: dict) -> None:
        self.events.put((event, data))


class FakeStreamHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"  # the SDK reads the stream as chunked server-sent events

    def log_message(self, *args) -> None:
        pass

    def chunk(self, text: str) -> None:
        data = text.encode()
        self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
        self.wfile.flush()

    def do_GET(self) -> None:
        if self.server.status != 200:
            self.send_response(self.server.status)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        first = {"data": {"flags": {"settings-page": flag_json(False, 1)}, "segments": {}}}
        self.chunk("event: put\ndata: " + json.dumps(first) + "\n\n")
        while True:
            try:
                event, data = self.server.events.get(timeout=0.2)
            except queue.Empty:
                continue
            self.chunk(f"event: {event}\ndata: {json.dumps(data)}\n\n")


class LdDebugTest(unittest.TestCase):
    def setUp(self):
        # basicConfig would add a stderr handler to the whole test run. assertLogs does not need it.
        patcher = mock.patch("logging.basicConfig")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(ld_debug.uninstall)

    def test_without_the_sdk_it_says_so(self):
        env = {k: v for k, v in os.environ.items() if k != "LD_SDK_KEY"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch("importlib.util.find_spec", return_value=None):
            with self.assertLogs("lab", level="INFO") as logs:
                ld_debug.install()
        text = "\n".join(logs.output)
        self.assertIn("LD_SDK_KEY: not set", text)
        self.assertIn("SDK: not installed", text)

    def test_key_is_never_printed(self):
        with mock.patch.dict(os.environ, {"LD_SDK_KEY": "sdk-secret-value"}):
            with self.assertLogs("lab", level="INFO") as logs:
                ld_debug.install()
        text = "\n".join(logs.output)
        self.assertIn("LD_SDK_KEY: set", text)
        self.assertNotIn("sdk-secret-value", text)

    def test_install_twice_hooks_once(self):
        with self.assertLogs("lab", level="INFO") as logs:
            ld_debug.install()
            ld_debug.install()
        self.assertEqual(sum("python:" in line for line in logs.output), 1)


@unittest.skipUnless(HAVE_SDK, "launchdarkly-server-sdk is not installed")
class LdDebugSdkTest(unittest.TestCase):
    """Runs the real SDK against a fake stream on localhost."""

    def setUp(self):
        from ldclient import Context
        from ldclient.client import LDClient
        from ldclient.config import Config

        patcher = mock.patch("logging.basicConfig")
        patcher.start()
        self.addCleanup(patcher.stop)
        # Keep the SDK's own warnings, such as the rejected key, out of the test output.
        sdk_logger = logging.getLogger("ldclient")
        old_level = sdk_logger.level
        sdk_logger.setLevel(logging.CRITICAL)
        self.addCleanup(sdk_logger.setLevel, old_level)

        self.LDClient, self.Config = LDClient, Config
        self.context = Context.builder("demo").kind("user").build()
        self.addCleanup(ld_debug.uninstall)
        ld_debug.install()

    def client_for(self, stream: FakeStream, start_wait: float = 5):
        self.addCleanup(stream.server_close)  # cleanups run last-in first-out: shutdown, then close
        self.addCleanup(stream.shutdown)
        config = self.Config(
            "sdk-test-key", base_uri=stream.url, stream_uri=stream.url, events_uri=stream.url, send_events=False
        )
        client = self.LDClient(config, start_wait=start_wait)
        self.addCleanup(client.close)
        return client

    def wait_for(self, logs, text: str, seconds: float = 5) -> None:
        deadline = time.time() + seconds
        while time.time() < deadline:
            if any(text in line for line in logs.output):
                return
            time.sleep(0.05)
        self.fail(f"{text!r} not logged. Got:\n" + "\n".join(logs.output))

    def test_startup_first_evaluation_and_change_are_logged(self):
        stream = FakeStream()
        with self.assertLogs("lab", level="INFO") as logs:
            client = self.client_for(stream)
            self.assertFalse(client.variation("settings-page", self.context, False))
            stream.push("patch", {"path": "/flags/settings-page", "data": flag_json(True, 2)})
            # No page load needed: the flag change listener reports it by itself.
            self.wait_for(logs, "changed: off -> on")
        text = "\n".join(logs.output)
        self.assertIn("client: initialized", text)
        self.assertIn("data source: valid", text)
        self.assertIn("flag settings-page for demo: off (first evaluation, reason: FALLTHROUGH)", text)

    def test_repeat_evaluations_do_not_log_again(self):
        stream = FakeStream()
        with self.assertLogs("lab", level="INFO") as logs:
            client = self.client_for(stream)
            for _ in range(5):
                client.variation("settings-page", self.context, False)
        self.assertEqual(sum("first evaluation" in line for line in logs.output), 1)

    def test_a_flag_missing_from_the_environment_is_called_out(self):
        stream = FakeStream()
        with self.assertLogs("lab", level="INFO") as logs:
            client = self.client_for(stream)
            client.variation("no-such-flag", self.context, False)
        self.assertIn("FLAG_NOT_FOUND", "\n".join(logs.output))
        self.assertIn("not in the environment of your SDK key", "\n".join(logs.output))

    def test_a_rejected_sdk_key_is_called_out(self):
        stream = FakeStream(status=401)
        with self.assertLogs("lab", level="INFO") as logs:
            client = self.client_for(stream, start_wait=1)
            client.variation("settings-page", self.context, False)
        text = "\n".join(logs.output)
        self.assertIn("client: NOT initialized", text)
        self.assertIn("HTTP 401", text)
        self.assertIn("rejected the SDK key", text)
        self.assertIn("CLIENT_NOT_READY", text)


if __name__ == "__main__":
    unittest.main()
