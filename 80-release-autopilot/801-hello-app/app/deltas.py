"""Code deltas for the drawer's Code tab: what changed in server.py since the baseline.

The app runs inside a clone of your private repo. This module asks git for the commits
that touched server.py after the baseline commit, and returns each one as a short diff.
The tab shows nothing at first, then the Settings page once that change is merged and
pulled, then the flag gate that LaunchDarkly adds.

Read-only. It passes fixed arguments to git and never uses request data.

Squash merges fold the PR's commits into one, so the Settings page and the flag gate
would show as a single delta. Merge with a merge commit to keep them apart.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

# The subject of the commit that `prove-setup.sh baseline` makes. If you change it here,
# change it in the script too. Everything after that commit counts as a delta.
BASELINE_SUBJECT = "801-hello-app: login, hello, and logout baseline"
TARGET = "server.py"
CONTEXT_LINES = 2  # unchanged lines shown around each change
MAX_DELTAS = 6
MAX_LINES = 120  # per delta


def _git(args: list[str], folder: Path) -> str | None:
    """Run git in folder. Return stdout, or None if git is missing, slow, or fails."""
    try:
        result = subprocess.run(
            ["git", *args], cwd=folder, capture_output=True, text=True, timeout=5
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 else None


def _hunks(diff: str) -> str:
    """Drop git's file header lines, keep the hunks, and trim a very long diff."""
    lines = diff.splitlines()
    for index, line in enumerate(lines):
        if line.startswith("@@"):
            lines = lines[index:]
            break
    else:
        return ""
    if len(lines) > MAX_LINES:
        hidden = len(lines) - MAX_LINES
        lines = lines[:MAX_LINES] + [f"… {hidden} more lines not shown"]
    return "\n".join(lines)


def code_deltas(folder: Path) -> dict:
    """Return {"status": ..., "deltas": [...]} for the drawer.

    status is "no-git" (git missing, or not a repo), "no-baseline" (the baseline commit
    is not in this history, for example when you run the app from the lab folder), or
    "ok". Each delta has a subject, an author, a date, and a diff.
    """
    if _git(["rev-parse", "--is-inside-work-tree"], folder) is None:
        return {"status": "no-git", "deltas": []}

    # Oldest first. A path filter keeps only commits that touched server.py, and it
    # follows the PR branch through a merge commit, so both PR commits are listed.
    log = _git(
        ["log", "--reverse", "--no-color", "--date=short", "--format=%H%x1f%an%x1f%ad%x1f%s", "--", TARGET],
        folder,
    )
    commits = [line.split("\x1f", 3) for line in (log or "").splitlines() if line]
    subjects = [commit[3] for commit in commits]
    if BASELINE_SUBJECT not in subjects:
        return {"status": "no-baseline", "deltas": []}

    # After a reset and a second baseline, count from the latest baseline commit.
    start = len(subjects) - 1 - subjects[::-1].index(BASELINE_SUBJECT)
    deltas = []
    for sha, author, date, subject in commits[start + 1 : start + 1 + MAX_DELTAS]:
        shown = _git(["show", "--format=", "--no-color", f"-U{CONTEXT_LINES}", sha, "--", TARGET], folder)
        deltas.append({"subject": subject, "author": author, "date": date, "diff": _hunks(shown or "")})
    return {"status": "ok", "deltas": deltas}
