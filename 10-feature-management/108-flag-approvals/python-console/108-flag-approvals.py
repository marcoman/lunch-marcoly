#!/usr/bin/env python3
"""Console grid navigator for the approval lab.

The count stays hidden until an approval to turn the flag on is applied.
This process asks LaunchDarkly for that approval. It does not approve it.

Approvals
https://launchdarkly.com/docs/home/releases/approvals
"""

from __future__ import annotations

import curses
import os
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

import ldclient
from ldclient import Config
from ldclient import Context
from ldclient.client import LDClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from approvals import (  # noqa: E402
    FLAG_KEY,
    ApprovalError,
    api_config,
    apply_approval,
    approval_state,
    request_approval,
    reset_demo,
)

# LaunchDarkly: approvals — request, review, then apply.
# https://launchdarkly.com/docs/home/releases/approvals

ROWS = ("t", "m", "b")
COLS = ("l", "m", "r")
APP_BANNER = "108-flag-approvals[python-console]"
CONSOLE_PAIR = 1
LD_PAIR = 3
INK_PAIR = 7
APPROVAL_POLL_SECONDS = 3.0
RAIL_X = 28

_ld_client: LDClient | None = None


def init_launchdarkly() -> None:
    """Start the server SDK. The count flag is read here, not turned on here.

    LaunchDarkly: server-side Python SDK · boolean variation
    https://launchdarkly.com/docs/sdk/server-side/python
    """
    global _ld_client
    sdk_key = (os.environ.get("LD_SDK_KEY") or "").strip()
    if not sdk_key:
        return
    ldclient.set_config(Config(sdk_key))
    _ld_client = ldclient.get()


def evaluate_count(username: str) -> dict[str, Any]:
    """Read the one flag. The default is hidden.

    LaunchDarkly: boolean variation · evaluation reasons
    https://launchdarkly.com/docs/home/flags/boolean
    """
    username = username.strip()
    if _ld_client is None or not _ld_client.is_initialized():
        return {
            "flagKey": FLAG_KEY,
            "showMoveCount": False,
            "reason": "DEFAULT",
            "sdk": False,
        }
    context = Context.builder(username).kind("user").name(username).build()
    detail = _ld_client.variation_detail(FLAG_KEY, context, False)
    reason = getattr(detail, "reason", None)
    if isinstance(reason, dict):
        kind = str(reason.get("kind", "UNKNOWN"))
    else:
        kind = str(getattr(reason, "kind", None) or "UNKNOWN")
    return {
        "flagKey": FLAG_KEY,
        "showMoveCount": bool(detail.value),
        "reason": kind,
        "sdk": True,
    }


def format_pos(row: int, col: int) -> str:
    return f"{ROWS[row]}/{COLS[col]}"


def try_move(row: int, col: int, dr: int, dc: int) -> tuple[int, int, bool]:
    new_row = max(0, min(2, row + dr))
    new_col = max(0, min(2, col + dc))
    if (new_row, new_col) == (row, col):
        return row, col, False
    return new_row, new_col, True


def put(stdscr: curses.window, y: int, x: int, text: str, attr: int = curses.A_NORMAL) -> None:
    height, width = stdscr.getmaxyx()
    if y < 0 or y >= height or x >= width:
        return
    clipped = text[: max(0, width - x - 1)]
    try:
        stdscr.addstr(y, x, clipped, attr)
    except curses.error:
        pass


def wrap(text: str, width: int) -> list[str]:
    words = text.split()
    if not words or width < 8:
        return [text[:width]] if text else [""]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        if len(current) + 1 + len(word) <= width:
            current = f"{current} {word}"
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def approval_key(body: dict[str, Any] | None) -> str:
    request = (body or {}).get("request")
    if not body or not body.get("configured"):
        return "unconfigured"
    if not request:
        return "none"
    return "|".join(
        str(request.get(field))
        for field in ("id", "reviewStatus", "status", "applied")
    )


def describe_approval(body: dict[str, Any] | None) -> str:
    request = (body or {}).get("request")
    if not body or not body.get("configured"):
        return "approval API is not configured"
    if not request:
        return "no open approval"
    if request.get("reviewStatus") == "declined":
        return "review declined"
    if request.get("applied") or request.get("status") == "completed":
        return "applied · flag instruction completed"
    if request.get("reviewStatus") == "approved":
        return "review approved · not applied · Y applies"
    return "review pending · waiting for a person in LaunchDarkly · Y off"


def approval_status(body: dict[str, Any] | None) -> str:
    if not body or not body.get("configured"):
        missing = ", ".join((body or {}).get("missing") or [])
        return f"Approval API is not configured. Set {missing}."
    request = body.get("request") or {}
    name = str(request.get("description") or "").strip()
    prefix = f"{name}. " if name else ""
    review = request.get("reviewStatus")
    if not request:
        return "No open request. R asks LaunchDarkly to turn the flag on."
    if review == "declined":
        return f"{prefix}Declined. R requests another."
    if request.get("applied") or request.get("status") == "completed":
        return f"{prefix}Applied. The count shows on the next evaluation."
    if review == "approved":
        return f"{prefix}Approved. Y applies it and turns the flag on."
    return f"{prefix}Pending. Approve it in LaunchDarkly. Y stays off."


def can_apply(body: dict[str, Any] | None) -> bool:
    request = (body or {}).get("request") or {}
    if not request.get("id"):
        return False
    if request.get("reviewStatus") != "approved":
        return False
    if request.get("applied") or request.get("status") == "completed":
        return False
    return True


def approval_link(body: dict[str, Any] | None) -> str:
    request = (body or {}).get("request") or {}
    request_id = request.get("id")
    project = (body or {}).get("projectKey")
    environment = (body or {}).get("environmentKey")
    if not request_id or not project or not environment:
        return ""
    origin = str((body or {}).get("appOrigin") or "https://app.launchdarkly.com").rstrip("/")
    return (
        f"{origin}/projects/{quote(str(project))}/approvals/{quote(str(request_id))}"
        f"?env={quote(str(environment))}&selected-env={quote(str(environment))}"
    )


def show_polling(trace: list[dict[str, Any]]) -> None:
    last = trace[-1] if trace else None
    if last and last.get("poll"):
        return
    trace.append({"where": "LaunchDarkly", "text": "polling", "poll": True})


def note_change(trace: list[dict[str, Any]], text: str) -> None:
    last = trace[-1] if trace else None
    if last and last.get("poll"):
        last["text"] = text
        last["poll"] = False
        return
    trace.append({"where": "LaunchDarkly", "text": text})


def note_steps(trace: list[dict[str, Any]], body: dict[str, Any] | None) -> None:
    for step in (body or {}).get("steps") or []:
        where = step.get("where") or "LaunchDarkly"
        if where == "Lab API":
            where = "Console"
        trace.append({"where": where, "text": step.get("text") or ""})


def note_approval(
    trace: list[dict[str, Any]], seen: str | None, body: dict[str, Any]
) -> str:
    key = approval_key(body)
    if seen is None:
        trace.append({"where": "LaunchDarkly", "text": describe_approval(body)})
        return key
    if key == seen:
        show_polling(trace)
        return seen
    note_change(trace, describe_approval(body))
    return key


def note_eval(
    trace: list[dict[str, Any]], seen: str | None, flags: dict[str, Any]
) -> str:
    key = f"{flags.get('showMoveCount')}|{flags.get('reason')}"
    text = (
        f"evaluation {'true' if flags.get('showMoveCount') else 'false'}"
        f" · {flags.get('reason') or ''} · {'SDK' if flags.get('sdk') else 'SDK default'}"
    )
    if seen is None:
        trace.append({"where": "LaunchDarkly", "text": text})
        return key
    if key == seen:
        show_polling(trace)
        return seen
    note_change(trace, text)
    return key


def where_attr(where: str) -> int:
    if where == "Console":
        return curses.color_pair(CONSOLE_PAIR)
    return curses.color_pair(LD_PAIR)


def draw_cell(stdscr: curses.window, y: int, x: int, selected: bool) -> None:
    top = "┏━━━┓" if selected else "┌───┐"
    mid = "┃ X ┃" if selected else "│   │"
    bot = "┗━━━┛" if selected else "└───┘"
    attr = curses.A_BOLD if selected else curses.A_NORMAL
    put(stdscr, y, x, top, attr)
    put(stdscr, y + 1, x, mid, attr)
    put(stdscr, y + 2, x, bot, attr)


def draw_screen(
    stdscr: curses.window,
    username: str,
    row: int,
    col: int,
    previous: tuple[int, int] | None,
    move_count: int,
    flags: dict[str, Any],
    approval: dict[str, Any],
    trace: list[dict[str, Any]],
    error: str,
) -> None:
    stdscr.clear()
    stdscr.bkgd(" ", curses.color_pair(INK_PAIR))
    _, width = stdscr.getmaxyx()
    rail_width = max(20, width - RAIL_X - 1)
    prev_text = format_pos(*previous) if previous else "—"
    put(stdscr, 0, 0, APP_BANNER)
    put(stdscr, 1, 0, f"Name: {username}")
    put(stdscr, 2, 0, f"Current: {format_pos(row, col)}")
    put(stdscr, 3, 0, f"Previous: {prev_text}")
    if flags.get("showMoveCount"):
        put(stdscr, 4, 0, f"Count: {move_count}")
    for r in range(3):
        for c in range(3):
            draw_cell(stdscr, 6 + r * 4, 2 + c * 6, r == row and c == col)

    put(stdscr, 1, RAIL_X, "Approval", curses.A_BOLD)
    line = 2
    for chunk in wrap(approval_status(approval), rail_width)[:3]:
        put(stdscr, line, RAIL_X, chunk)
        line += 1
    source = "SDK" if flags.get("sdk") else "SDK default"
    put(
        stdscr,
        line,
        RAIL_X,
        f"{flags.get('flagKey')}  {'true' if flags.get('showMoveCount') else 'false'}  "
        f"{flags.get('reason')}  {source}",
    )
    line += 1
    link = approval_link(approval)
    if link:
        put(stdscr, line, RAIL_X, link)
        line += 1
    put(stdscr, line, RAIL_X, "R request   Y apply   Z reset")
    line += 1
    put(stdscr, line, RAIL_X, "arrows/WASD   L logout   Q quit")
    line += 1
    if error:
        put(stdscr, line, RAIL_X, error, curses.A_BOLD)
        line += 1
    line += 1
    put(stdscr, line, RAIL_X, "Trace", curses.A_BOLD)
    line += 1
    shown = trace[-6:]
    if not shown:
        put(stdscr, line, RAIL_X, "Repeated polls stay on one line.")
    for entry in shown:
        where = str(entry.get("where") or "")
        put(stdscr, line, RAIL_X, where, where_attr(where))
        put(stdscr, line, RAIL_X + len(where) + 1, str(entry.get("text") or ""))
        line += 1
    stdscr.refresh()


def fetch_approval() -> dict[str, Any]:
    config = api_config()
    if not config["configured"]:
        return {**config, "ok": True, "request": None}
    return approval_state()


def run_grid(stdscr: curses.window, username: str) -> str:
    """Navigate, request an approval, and apply it after the review.

    LaunchDarkly: approval request · boolean variation
    https://launchdarkly.com/docs/home/releases/approvals
    """
    row, col = 1, 1
    previous: tuple[int, int] | None = None
    move_count = 0
    error = ""
    trace: list[dict[str, Any]] = []
    approval_seen: str | None = None
    eval_seen: str | None = None
    approval: dict[str, Any] = {**api_config(), "request": None}
    last_approval = 0.0
    stdscr.timeout(500)
    try:
        while True:
            flags = evaluate_count(username)
            eval_seen = note_eval(trace, eval_seen, flags)
            now = time.monotonic()
            if now - last_approval >= APPROVAL_POLL_SECONDS:
                last_approval = now
                try:
                    approval = fetch_approval()
                    approval_seen = note_approval(trace, approval_seen, approval)
                except (RuntimeError, OSError) as exc:
                    error = str(exc)
            draw_screen(
                stdscr,
                username,
                row,
                col,
                previous,
                move_count,
                flags,
                approval,
                trace,
                error,
            )
            key = stdscr.getch()
            if key == -1:
                continue
            if key in (ord("q"), ord("Q")):
                return "quit"
            if key in (ord("l"), ord("L")):
                return "logout"
            if key in (ord("r"), ord("R"), ord("y"), ord("Y"), ord("z"), ord("Z")):
                # LaunchDarkly: create, apply, or delete the approval request.
                # https://launchdarkly.com/docs/api/approvals/post-approval-request-for-a-flag
                try:
                    if key in (ord("r"), ord("R")):
                        trace.append({"where": "Console", "text": "pressed R · request approval"})
                        approval = request_approval("108-flag-approvals[python-console]")
                    elif key in (ord("y"), ord("Y")):
                        if not can_apply(approval):
                            error = "Apply waits until the review is approved and still unapplied."
                            continue
                        trace.append({"where": "Console", "text": "pressed Y · apply"})
                        approval = apply_approval(str(approval["request"]["id"]))
                    else:
                        trace.append({"where": "Console", "text": "pressed Z · reset"})
                        approval = reset_demo()
                        row, col = 1, 1
                        previous = None
                        move_count = 0
                    note_steps(trace, approval)
                    approval_seen = approval_key(approval)
                    last_approval = time.monotonic()
                    error = ""
                except ApprovalError as exc:
                    note_steps(trace, {"steps": exc.steps})
                    error = str(exc)
                except (RuntimeError, OSError, ValueError) as exc:
                    error = str(exc)
                continue

            dr = dc = 0
            if key in (curses.KEY_UP, ord("w"), ord("W")):
                dr = -1
            elif key in (curses.KEY_DOWN, ord("s"), ord("S")):
                dr = 1
            elif key in (curses.KEY_LEFT, ord("a"), ord("A")):
                dc = -1
            elif key in (curses.KEY_RIGHT, ord("d"), ord("D")):
                dc = 1
            else:
                continue
            new_row, new_col, moved = try_move(row, col, dr, dc)
            if moved:
                previous = (row, col)
                row, col = new_row, new_col
                move_count += 1
    finally:
        stdscr.timeout(-1)


def read_username(stdscr: curses.window) -> str:
    stdscr.timeout(-1)
    curses.echo()
    stdscr.clear()
    put(stdscr, 0, 0, APP_BANNER)
    put(stdscr, 2, 0, "Login")
    put(stdscr, 3, 0, "The count stays hidden until an approval to turn the flag on is applied.")
    put(stdscr, 5, 0, "Username: ")
    stdscr.refresh()
    while True:
        username = stdscr.getstr(5, 10, 40).decode("utf-8").strip()
        if username:
            curses.noecho()
            return username
        put(stdscr, 7, 0, "Username is required. Try again.")
        stdscr.refresh()


def init_colors() -> None:
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(CONSOLE_PAIR, curses.COLOR_GREEN, curses.COLOR_BLACK)
    curses.init_pair(LD_PAIR, curses.COLOR_YELLOW, curses.COLOR_BLACK)
    curses.init_pair(INK_PAIR, curses.COLOR_WHITE, curses.COLOR_BLACK)


def main(stdscr: curses.window) -> None:
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    init_colors()
    stdscr.keypad(True)
    init_launchdarkly()
    try:
        while True:
            username = read_username(stdscr)
            if run_grid(stdscr, username) == "quit":
                break
    finally:
        if _ld_client is not None:
            _ld_client.close()


if __name__ == "__main__":
    curses.wrapper(main)
