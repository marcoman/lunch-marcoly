"""801 hello app: a login page, a hello page, and a logout link.

No dependencies. Run it, then open http://127.0.0.1:8801

    python3 server.py

Demo user: demo / demo. The login is fake on purpose. This is a teaching app for
Release Autopilot, not an example of real authentication.
"""
from __future__ import annotations

import secrets
from html import escape
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

PORT = 8801
DEMO_USER, DEMO_PASSWORD = "demo", "demo"
SESSIONS: dict[str, str] = {}  # session token -> username, kept in memory only


def page(title: str, body: str, user: str | None = None) -> bytes:
    """Wrap a body in the shared layout. The nav only shows for a logged-in user."""
    nav = ""
    if user:
        nav = '<nav><a href="/hello">Hello</a> <a href="/logout">Log out</a></nav>'
    html = (
        f"<!doctype html><meta charset=utf-8><title>{escape(title)}</title>"
        "<style>body{font-family:sans-serif;max-width:32rem;margin:3rem auto}"
        "nav a{margin-right:1rem}label{display:block;margin:.5rem 0}</style>"
        f"{nav}<main>{body}</main>"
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

    def send_page(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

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
    print(f"801 hello app on http://127.0.0.1:{PORT}  (demo / demo)")
    HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
