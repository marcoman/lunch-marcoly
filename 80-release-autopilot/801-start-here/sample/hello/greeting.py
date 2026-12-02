"""Greeting logic for the Release Autopilot proof repo.

Before the patch, every visitor gets the same greeting. The patch adds a
time-of-day greeting, which is a user-visible change on a live path.
"""


def greeting(name: str) -> str:
    # Baseline: one greeting for everyone.
    return f"Hello, {name}!"
