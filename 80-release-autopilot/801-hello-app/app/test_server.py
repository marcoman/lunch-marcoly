"""Smoke test for the 801 baseline app. Standard library only.

Run from this folder:

    python3 -m unittest test_server

It starts the app on a free port, checks the pages, the static files, and the Code tab's
data, then stops. The code-delta tests build throwaway git repos in a temp folder, so they
need git and skip without it. Nothing here touches LaunchDarkly or GitHub.
"""

import http.client
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import HTTPServer
from pathlib import Path

import deltas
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
        for name in ("drawer.js", "theme.js"):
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


if __name__ == "__main__":
    unittest.main()
