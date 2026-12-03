"""Which version of the app is running: the branch, the commit, and whether it is still current.

Every step of the lab changes the code, and the code only runs after a restart. The footer
built here answers "what am I looking at?" from git:

  running   the branch and commit the server started from
  checkout  what the folder is at now, read again on each page view

When they differ (you ran `git pull` or switched branches), the footer says to restart.
The commit hash is the same short hash the monitor shows in its timeline and the Code tab
lists, so you can match the three.

Standard library only. Read-only: this only runs `git rev-parse`, `git log`, and `git status`.
"""

from __future__ import annotations

import subprocess
import time
from html import escape
from pathlib import Path

SUBJECT_LIMIT = 60  # long merge subjects are cut so the footer stays one line


def _git(args: list, folder: Path) -> str | None:
    """Run one read-only git command in folder. None when git or the repo is missing."""
    try:
        done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, timeout=3)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def read(folder: Path) -> dict | None:
    """The checkout's branch, short hash, subject, and whether tracked files have local edits.

    Returns None when folder is not inside a git checkout.
    """
    head = _git(["log", "-1", "--format=%h%x1f%s"], folder)
    if head is None:
        return None
    short_hash, _, subject = head.partition("\x1f")
    branch = _git(["rev-parse", "--abbrev-ref", "HEAD"], folder) or "?"
    changes = _git(["status", "--porcelain", "--untracked-files=no", "--", "."], folder)
    return {
        "branch": "detached" if branch == "HEAD" else branch,
        "hash": short_hash,
        "subject": subject,
        "dirty": bool(changes),
    }


def _label(info: dict) -> str:
    subject = info["subject"]
    if len(subject) > SUBJECT_LIMIT:
        subject = subject[: SUBJECT_LIMIT - 1] + "…"
    edits = " <em>(local edits)</em>" if info["dirty"] else ""
    return (
        f'<code>{escape(info["branch"])}</code> @ <code>{escape(info["hash"])}</code>'
        f' <span class="subject">{escape(subject)}</span>{edits}'
    )


def footer(running: dict | None, checkout: dict | None, started: float) -> str:
    """The footer HTML. Every value from git is escaped: a commit subject is untrusted text."""
    if running is None:
        return '<footer class="version">Version: not running from a git checkout.</footer>'
    when = time.strftime("%H:%M", time.localtime(started))
    html = f"Running {_label(running)}, started {when}."
    moved = checkout is not None and (checkout["branch"], checkout["hash"]) != (running["branch"], running["hash"])
    if moved:
        html += (
            f' <span class="stale">The checkout is now at {_label(checkout)}.'
            " Restart the app to run it.</span>"
        )
    return f'<footer class="version">{html}</footer>'
