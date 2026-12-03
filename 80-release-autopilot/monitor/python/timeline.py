"""Turn what GitHub and LaunchDarkly said into the page's state. Pure functions, no network.

The rail is built from the same facts that `prove-setup.sh verify` reads: the check runs
whose name contains "LaunchDarkly", and the comments that mention it. Nothing is renamed
here, so when LaunchDarkly renames a check the page shows the new name.
"""

from __future__ import annotations

import re
from datetime import datetime

PLAN_RECOMMENDED = re.compile(r"Feature flag recommended:\*\*\s*`([^`]+)`")
FLAG_CREATED = re.compile(r"Flag created\.\*\*.*?`([^`]+)`", re.S)
APPROVE_FLAG = re.compile(r"@launchdarkly\s+approve\s+flag", re.I)
LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")


def epoch(iso: str) -> float:
    """Seconds since 1970 for a GitHub timestamp such as 2026-12-03T16:01:02Z."""
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def is_bot(user: dict) -> bool:
    return (user or {}).get("type") == "Bot"


def plain(text: str, limit: int = 160) -> str:
    """One short line of a comment: links reduced to their text, markdown marks removed."""
    line = " ".join(LINK.sub(r"\1", text or "").replace("**", "").replace("`", "").split())
    return line if len(line) <= limit else line[: limit - 1] + "…"


def latest_checks(check_runs: dict) -> list:
    """The newest run of each LaunchDarkly check, across every commit on the PR."""
    newest: dict = {}
    for sha, runs in check_runs.items():
        for run in runs:
            if "LaunchDarkly" not in run["name"]:
                continue
            stamp = run.get("started_at") or ""
            if run["name"] not in newest or stamp >= newest[run["name"]][0]:
                newest[run["name"]] = (stamp, sha, run)
    return [
        {
            "name": run["name"],
            "status": run["status"],
            "conclusion": run.get("conclusion") or "",
            "title": (run.get("output") or {}).get("title") or "",
            "sha": sha[:7],
        }
        for _, sha, run in sorted(newest.values(), key=lambda item: item[2]["name"])
    ]


def proposal(comments: list) -> dict:
    """What Release Autopilot has said so far about a flag, from its comments on the PR."""
    state, key, summary = "none", "", ""
    for comment in comments:
        if not is_bot(comment["user"]):
            continue
        body = comment["body"]
        if FLAG_CREATED.search(body):
            state, key = "created", FLAG_CREATED.search(body).group(1)
        elif PLAN_RECOMMENDED.search(body):
            state, key = "recommended", PLAN_RECOMMENDED.search(body).group(1)
        elif "suggests no changes" in body:
            state, key = "no-flag", ""
        else:
            state = state if state in ("created", "recommended") else "other"
        summary = plain(body)
    return {"state": state, "flagKey": key, "summary": summary}


def approved(comments: list) -> bool:
    return any(APPROVE_FLAG.search(c["body"]) for c in comments if not is_bot(c["user"]))


def events(pr: dict, commits: list, check_runs: dict, comments: list, flag, audit) -> list:
    """The rail: every event, newest first. Each has a time, a source, a title, and detail."""
    out: list = []

    def add(when: str, source: str, title: str, detail: str = "", url: str = "") -> None:
        out.append({"at": epoch(when), "source": source, "title": title, "detail": detail, "url": url})

    number = pr["number"]
    add(pr["created_at"], "github", f"Pull request #{number} opened", pr["title"], pr["html_url"])
    if pr.get("merged_at"):
        add(pr["merged_at"], "github", f"Pull request #{number} merged", "", pr["html_url"])
    elif pr["state"] == "closed":
        add(pr["closed_at"], "github", f"Pull request #{number} closed without merging", "", pr["html_url"])

    for commit in commits:
        info = commit["commit"]
        by_launchdarkly = "launchdarkly" in info["author"]["name"].lower() or is_bot(commit.get("author"))
        add(
            info["author"]["date"],
            "launchdarkly" if by_launchdarkly else "you",
            f"Commit {commit['sha'][:7]}",
            info["message"].split("\n")[0],
            commit.get("html_url", ""),
        )

    for sha, runs in check_runs.items():
        for run in runs:
            if "LaunchDarkly" not in run["name"]:
                continue
            done = run["status"] == "completed"
            result = (run.get("conclusion") or "done") if done else run["status"]
            title = (run.get("output") or {}).get("title") or ""
            add(
                (run.get("completed_at") if done else run.get("started_at")) or run["started_at"],
                "launchdarkly",
                f"{run['name']}: {result}",
                f"{title} · on {sha[:7]}" if title else f"on {sha[:7]}",
            )

    for comment in comments:
        if is_bot(comment["user"]):
            body = comment["body"]
            if FLAG_CREATED.search(body):
                title = f"LaunchDarkly created the flag {FLAG_CREATED.search(body).group(1)}"
            elif PLAN_RECOMMENDED.search(body):
                title = f"LaunchDarkly recommends the flag {PLAN_RECOMMENDED.search(body).group(1)}"
            elif "suggests no changes" in body:
                title = "LaunchDarkly suggests no changes"
            else:
                title = "LaunchDarkly commented"
            add(comment["created_at"], "launchdarkly", title, plain(body, 120), comment.get("html_url", ""))
        elif "@launchdarkly" in comment["body"].lower():
            add(comment["created_at"], "you", "You commented", plain(comment["body"], 120), comment.get("html_url", ""))

    if audit is not None:
        for entry in audit:
            member = entry.get("member")
            who = " ".join(filter(None, [(member or {}).get("firstName"), (member or {}).get("lastName")]))
            who = who or (entry.get("token") or {}).get("name") or "LaunchDarkly"
            out.append(
                {
                    "at": entry["date"] / 1000,
                    "source": "you" if member else "launchdarkly",
                    "title": f"{who} {entry.get('titleVerb', 'changed')}",
                    "detail": "audit log",
                    "url": "",
                }
            )
    elif flag:
        out.append(
            {
                "at": flag["creationDate"] / 1000,
                "source": "launchdarkly",
                "title": f"Flag {flag['key']} created",
                "detail": "from the flag itself. No audit log",
                "url": "",
            }
        )

    return sorted(out, key=lambda event: event["at"], reverse=True)


def next_step(pr, checks: list, prop: dict, was_approved: bool, flag, flag_known: bool, environment: str) -> str:
    """One sentence on what happens or what to do next, in the order a run goes."""
    if pr is None:
        return "Open the pull request: run prove-setup.sh change from your repo clone."
    if pr.get("merged_at"):
        if not flag_known:
            return "Merged. Pull, run the app, and turn the flag on. This page cannot read the flag yet. The LaunchDarkly chip says why."
        if flag is None:
            return "Merged, but LaunchDarkly has no flag for the key in your code. Check the flag, or approve it again."
        if flag["on"]:
            return f"Done. The flag is on in {environment}. The Settings link appears in the app within a few seconds, with no reload. If it does not, restart the app with LD_SDK_KEY set."
        return f"Merged. Turn the flag on in {environment}: run prove-setup.sh flag on, or use the LaunchDarkly UI. Then reload the app."
    if pr["state"] == "closed":
        return "The pull request was closed without merging."
    if pr.get("draft"):
        return "The pull request is a draft. Mark it ready for review, so Release Autopilot analyzes it."
    if prop["state"] == "created":
        return "The flag is created. Click Merge pull request on GitHub. Do not use Squash and merge."
    if was_approved:
        return "Approved. Waiting for LaunchDarkly to create the flag and push its commit."
    if prop["state"] == "recommended":
        return "LaunchDarkly recommends a flag. Reply @launchdarkly approve flag on the pull request to create it."
    if prop["state"] == "no-flag":
        return "LaunchDarkly suggests no flag. To ask for one, comment @launchdarkly replan and give a reason."
    analysis = next((c for c in checks if "Analysis" in c["name"]), None)
    if analysis is None:
        return "Waiting for the LaunchDarkly check to appear. This can take a minute or two."
    if analysis["status"] != "completed":
        return "LaunchDarkly is analyzing the pull request. This can take up to about 10 minutes."
    if analysis["conclusion"] != "success":
        return f"The analysis did not succeed: {analysis['title'] or analysis['conclusion']}. See the README table."
    return "The analysis finished. Waiting for LaunchDarkly's comment."
