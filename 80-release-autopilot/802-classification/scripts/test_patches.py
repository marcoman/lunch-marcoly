"""Checks for 802-classification that need no network and no GitHub.

Run from this folder:

    python3 -m unittest test_patches

Each patch is applied to a scratch copy of the 801 baseline app, in a throwaway git repo,
and the app's own tests are run on the result. A patch that does not apply, or that breaks
the app, would waste a ten-minute Release Autopilot run, so it fails here first. The guidance
checks make sure the two postures differ in the posture section and nothing else, so a changed
verdict can only come from the posture.
"""

import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # 802-classification/
SERIES = HERE.parent
BASELINE_APP = SERIES / "801-hello-app" / "app"
BASELINE_GUIDANCE = SERIES / "801-hello-app" / "guidance" / "801-hello-app.md"
LOW_OVERHEAD = HERE / "guidance" / "801-hello-app-low-overhead.md"
CLASSIFY = HERE / "scripts" / "classify.sh"

PATCHES = ["refactor", "greeting", "greeting-flagged"]


def git(*args, cwd):
    return subprocess.run(
        ["git", "-c", "commit.gpgsign=false", "-c", "user.name=Test", "-c", "user.email=t@example.com", *args],
        cwd=cwd, check=True, capture_output=True, text=True,
    )


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class PatchesTest(unittest.TestCase):
    def baseline(self):
        """A scratch repo shaped like your private repo after `baseline`: the app is in 801-hello-app/."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        shutil.copytree(BASELINE_APP, root / "801-hello-app", ignore=shutil.ignore_patterns("__pycache__"))
        git("init", "-q", "-b", "main", cwd=root)
        git("add", "-A", cwd=root)
        git("commit", "-q", "-m", "baseline", cwd=root)
        return root

    def test_every_patch_applies_to_the_baseline_and_the_app_still_passes_its_tests(self):
        for name in PATCHES:
            with self.subTest(name):
                root = self.baseline()
                git("apply", str(HERE / "patches" / f"{name}.patch"), cwd=root)
                done = subprocess.run(
                    [sys.executable, "-m", "unittest", "test_server"],
                    cwd=root / "801-hello-app", capture_output=True, text=True,
                    env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
                )
                self.assertEqual(done.returncode, 0, done.stderr[-1500:])

    def test_the_refactor_changes_no_behavior(self):
        """Rendering a page gives the same bytes before and after the refactor."""
        script = (
            "import server\n"
            "print(server.page('T', '<p>b</p>', None).decode().split('<footer')[0])\n"
            "print(server.page('T', '<p>b</p>', 'demo').decode().split('<footer')[0])\n"
        )

        def render(root):
            return subprocess.run(
                [sys.executable, "-c", script], cwd=root / "801-hello-app", capture_output=True, text=True,
                check=True, env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
            ).stdout

        before = render(self.baseline())
        after_root = self.baseline()
        git("apply", str(HERE / "patches" / "refactor.patch"), cwd=after_root)
        self.assertEqual(render(after_root), before)

    def test_the_refactor_touches_only_server_py(self):
        text = (HERE / "patches" / "refactor.patch").read_text()
        self.assertEqual(re.findall(r"^diff --git a/(\S+)", text, re.M), ["801-hello-app/server.py"])

    def test_the_flagged_patch_adds_the_gate_and_the_sdk_requirement(self):
        text = (HERE / "patches" / "greeting-flagged.patch").read_text()
        self.assertIn("client.variation(flag_key", text)
        self.assertIn("LD_SDK_KEY", text)
        self.assertIn("801-hello-app/requirements.txt", text)

    def test_the_two_greeting_patches_share_one_feature(self):
        """B and C must differ by the gate only, or the already-flagged lesson compares different changes."""
        plain = (HERE / "patches" / "greeting.patch").read_text()
        flagged = (HERE / "patches" / "greeting-flagged.patch").read_text()
        for line in ("def greeting(hour", 'return "Good morning" if hour < 12'):
            self.assertIn(line, plain)
            self.assertIn(line, flagged)
        self.assertNotIn("flag_on", plain)


class GuidanceTest(unittest.TestCase):
    def test_low_overhead_adds_a_posture_section_and_changes_nothing_else(self):
        baseline = BASELINE_GUIDANCE.read_text().rstrip("\n").splitlines()
        variant = LOW_OVERHEAD.read_text().splitlines()
        self.assertEqual(variant[: len(baseline)], baseline)
        added = "\n".join(variant[len(baseline):])
        self.assertIn("## Release posture", added)
        self.assertIn("low-overhead", added)

    def test_the_baseline_guidance_sets_no_posture(self):
        """No posture means the default, conservative one. B1 depends on that."""
        self.assertNotIn("posture", BASELINE_GUIDANCE.read_text().lower())


@unittest.skipUnless(shutil.which("bash"), "bash is not installed")
class ScriptTest(unittest.TestCase):
    def test_classify_has_valid_syntax(self):
        subprocess.run(["bash", "-n", str(CLASSIFY)], check=True)

    def test_every_variant_names_a_patch_that_exists(self):
        text = CLASSIFY.read_text()
        for name in PATCHES:
            self.assertIn(f"{name})", text, name)
            self.assertTrue((HERE / "patches" / f"{name}.patch").exists(), name)


if __name__ == "__main__":
    unittest.main()
