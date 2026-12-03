"""801 hello app: a login page, a hello page, a logout link, and a guide drawer.

Standard library only. Run it, then open http://127.0.0.1:18010

    python3 server.py

Demo user: demo / demo. The login is fake on purpose. This is a teaching app for
Release Autopilot, not an example of real authentication.

Styles, the theme toggle, and the drawer live in static/. The drawer's Code tab asks
/code/deltas, which lists what changed in this file since the baseline commit (see
deltas.py). Only the static files named below are served, so a request cannot reach
anything else on disk.
"""

from __future__ import annotations

import json
import secrets
import time
from html import escape
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

import gitinfo
import ld_debug
from deltas import code_deltas

PORT = 18010
APP_NAME = "801-hello-app[python]"  # shown in the header, the same way the 10 and 20 series name their apps
HERE = Path(__file__).resolve().parent
# The commit this process started from. Python loads the code once, so this is the version
# that is running, even after you pull. The footer compares it with the checkout as it is now.
RUNNING_VERSION = gitinfo.read(HERE)
STARTED_AT = time.time()
STATIC_DIR = HERE / "static"
STATIC_FILES = {"app.css", "theme.js", "drawer.js", "drawer.html", "cue.js", "live.js"}  # served at /static/<name>
CONTENT_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".html": "text/html; charset=utf-8",
}
DEMO_USER, DEMO_PASSWORD = "demo", "demo"
SESSIONS: dict[str, str] = {}  # session token -> username, kept in memory only


def page(title: str, body: str, user: str | None = None) -> bytes:
    """Wrap a body in the shared layout: header, page, and drawer. The nav shows only when logged in."""
    nav = ""
    if user:
        nav = '<nav><a href="/hello">Hello</a> <a href="/logout">Log out</a></nav>'
    html = (
        "<!doctype html><html lang=en><meta charset=utf-8>"
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="color-scheme" content="light dark">'
        f"<title>{escape(title)} · 801 hello app</title>"
        '<link rel="stylesheet" href="/static/app.css">'
        # theme.js is not deferred: it sets the saved theme before the first paint.
        '<script src="/static/theme.js"></script>'
        '<script src="/static/drawer.js" defer></script>'
        # cue.js plays the status sounds. live.js keeps the header links current without a reload.
        '<script src="/static/cue.js" defer></script>'
        '<script src="/static/live.js" defer></script>'
        f'<header class="top"><span class="brand">LaunchDarkly · lab</span>'
        f'<span class="app-banner">{escape(APP_NAME)}</span>{nav}</header>'
        f'<div class="layout"><main>{body}</main>'
        '<aside class="drawer" id="drawer" aria-label="About this app"></aside></div>'
        # Which commit is running, and whether the checkout has moved on since. See gitinfo.py.
        + gitinfo.footer(RUNNING_VERSION, gitinfo.read(HERE), STARTED_AT)
    )
    return html.encode()


LOGIN_FORM = """
<h1>Log in</h1>
<form method="post" action="/login">
  <label>User <input name="user" value="demo"></label>
  <label>Password <input name="password" type="password"></label>
  <button>Log in</button>
</form>
<p>Demo login: demo / demo</p>
"""


class Handler(BaseHTTPRequestHandler):
    def current_user(self) -> str | None:
        """Return the username for this request's session cookie, if any."""
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        token = cookie["session"].value if "session" in cookie else ""
        return SESSIONS.get(token)

    def log_message(self, format: str, *args) -> None:
        """Print the access log, except for the page's own background checks (see live.js).

        They arrive every few seconds. Skipping them keeps the ld_debug lines easy to see.
        """
        headers = getattr(self, "headers", None)
        if headers is not None and headers.get("X-Lab-Poll"):
            return
        super().log_message(format, *args)

    def send_bytes(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_page(self, status: int, body: bytes) -> None:
        self.send_bytes(status, "text/html; charset=utf-8", body)

    def send_file(self, folder: Path, name: str, allowed: set[str]) -> None:
        """Serve one file from folder, but only if its name is on the allowlist."""
        if name not in allowed:
            self.send_bytes(404, "text/plain; charset=utf-8", b"not found")
            return
        path = folder / name
        content_type = CONTENT_TYPES.get(path.suffix, "application/octet-stream")
        self.send_bytes(200, content_type, path.read_bytes())

    def redirect(self, location: str, cookie: str | None = None) -> None:
        self.send_response(303)
        self.send_header("Location", location)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()

    def read_form(self) -> dict[str, str]:
        length = int(self.headers.get("Content-Length", 0))
        parsed = parse_qs(self.rfile.read(length).decode())
        return {key: values[0] for key, values in parsed.items()}

    def do_GET(self) -> None:
        path = self.path.partition("?")[0]
        user = self.current_user()
        if path == "/":
            self.redirect("/hello" if user else "/login")
        elif path.startswith("/static/"):
            self.send_file(STATIC_DIR, path.removeprefix("/static/"), STATIC_FILES)
        elif path == "/code/deltas":
            body = json.dumps(code_deltas(HERE)).encode()
            self.send_bytes(200, "application/json; charset=utf-8", body)
        elif path == "/login":
            self.send_page(200, page("Log in", LOGIN_FORM))
        elif path == "/hello" and user:
            self.send_page(200, page("Hello", f"<h1>Hello, {escape(user)}!</h1>", user))
        elif path == "/logout":
            token = SimpleCookie(self.headers.get("Cookie", ""))
            if "session" in token:
                SESSIONS.pop(token["session"].value, None)
            self.redirect("/login", "session=; Max-Age=0; Path=/")
        elif path == "/hello":
            self.redirect("/login")
        else:
            self.send_page(404, page("Not found", "<h1>Not found</h1>", user))

    def do_POST(self) -> None:
        path = self.path.partition("?")[0]
        if path == "/login":
            form = self.read_form()
            if form.get("user") == DEMO_USER and form.get("password") == DEMO_PASSWORD:
                token = secrets.token_urlsafe(16)
                SESSIONS[token] = DEMO_USER
                self.redirect("/hello", f"session={token}; HttpOnly; SameSite=Lax; Path=/")
            else:
                self.send_page(401, page("Log in", "<p>Wrong user or password.</p>" + LOGIN_FORM))
        else:
            self.send_page(404, page("Not found", "<h1>Not found</h1>"))


if __name__ == "__main__":
    # Lab aid: logs whether the LaunchDarkly SDK loads and what each flag does.
    # It works with any gate Release Autopilot adds. See ld_debug.py.
    ld_debug.install()
    print(f"801 hello app on http://127.0.0.1:{PORT}  (demo / demo)")
    HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
