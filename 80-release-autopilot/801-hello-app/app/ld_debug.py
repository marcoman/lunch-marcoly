"""Debug logging for the LaunchDarkly SDK. A lab aid, not part of the lesson.

The gate Release Autopilot writes fails quietly: with no SDK, no SDK key, or the wrong
environment, the flag just reads as off and nothing says why. `install()` makes the app
say what happens, using the standard `logging` module. It prints:

- which Python runs the app, whether `LD_SDK_KEY` is set (never its value), and whether
  the SDK is installed
- whether the client initialized, and every data source status change
  (valid, interrupted, off), including the error when the SDK key is rejected
- the first evaluation of each flag for each user, with the reason, so a wrong
  environment shows up as FLAG_NOT_FOUND
- every later change in a flag's value, as the SDK reports it

It never logs on every page load, and it works with whatever gate Release Autopilot
wrote, because it hooks the SDK's client class instead of the app's code. The app only
calls `install()` once at startup.

LaunchDarkly docs, each linked below at the line that uses it:
  SDK logging:           https://launchdarkly.com/docs/sdk/features/logging
  Flag change listeners: https://launchdarkly.com/docs/sdk/features/flag-changes
  Monitoring SDK status: https://launchdarkly.com/docs/sdk/features/monitoring
  Evaluation reasons:    https://launchdarkly.com/docs/sdk/features/evaluation-reasons
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import logging
import os
import sys
import threading

log = logging.getLogger("lab")

_lock = threading.Lock()
_installed = False
_originals: dict = {}  # the SDK methods we replaced, so uninstall() can put them back
_seen: dict = {}  # (flag key, context key) -> the last value we logged


def install() -> None:
    """Turn on logging and hook the SDK if it is installed. Safe to call twice.

    LaunchDarkly: SDK logging. The SDK writes to the standard `ldclient` logger, so
    `basicConfig` below is what makes its own connection messages visible too.
    https://launchdarkly.com/docs/sdk/features/logging
    """
    global _installed
    if _installed:
        return
    _installed = True
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)-8s %(message)s", datefmt="%H:%M:%S")

    log.info("python: %s", sys.executable)
    log.info("LD_SDK_KEY: %s", "set" if os.environ.get("LD_SDK_KEY") else "not set (flags read as off)")
    if importlib.util.find_spec("ldclient") is None:
        log.info("SDK: not installed in this Python (flags read as off). Run the app with the venv's Python")
        return

    from ldclient.client import LDClient

    log.info("SDK: launchdarkly-server-sdk %s", importlib.metadata.version("launchdarkly-server-sdk"))
    _originals["__init__"] = LDClient.__init__
    _originals["variation"] = LDClient.variation
    LDClient.__init__ = _init
    LDClient.variation = _variation


def uninstall() -> None:
    """Undo `install()`. The tests use this; the app never needs it."""
    global _installed
    if _originals:
        from ldclient.client import LDClient

        LDClient.__init__ = _originals.pop("__init__")
        LDClient.variation = _originals.pop("variation")
    _seen.clear()
    _installed = False


def _init(self, *args, **kwargs) -> None:
    """Replaces `LDClient.__init__`: runs the real one, then reports how startup went."""
    _originals["__init__"](self, *args, **kwargs)
    try:
        _report_startup(self)
    except Exception as exc:  # logging must never break the app
        log.warning("debug hook failed at startup: %s", exc)


def _report_startup(client) -> None:
    if client.is_initialized():
        log.info("client: initialized, it has flag data from LaunchDarkly")
    else:
        log.warning("client: NOT initialized. Flags return their defaults until it connects. Check the SDK key and the network")
    # LaunchDarkly: data source status tells you whether the SDK can reach LaunchDarkly.
    # https://launchdarkly.com/docs/sdk/features/monitoring
    provider = client.data_source_status_provider
    _on_status(provider.status)
    provider.add_listener(_on_status)


def _on_status(status) -> None:
    error = status.error
    detail = f" ({error.kind.value}, HTTP {error.status_code}: {error.message})" if error else ""
    if error and error.status_code in (401, 403):
        detail += ". LaunchDarkly rejected the SDK key. Use the server-side key"
    level = logging.INFO if status.state.value == "valid" else logging.WARNING
    log.log(level, "data source: %s%s", status.state.value, detail)


def _variation(self, key, context, default):
    """Replaces `LDClient.variation`: returns the real answer and notes it if it is news."""
    value = _originals["variation"](self, key, context, default)
    # The SDK re-evaluates flags itself, with a default of None, when it checks for
    # changes. Skip those: our change listener reports them.
    if default is not None:
        try:
            _note_evaluation(self, key, context, value, default)
        except Exception as exc:
            log.warning("debug hook failed on %s: %s", key, exc)
    return value


def _note_evaluation(client, key, context, value, default) -> None:
    who = context.key
    with _lock:
        first = (key, who) not in _seen
        old = _seen.get((key, who))
        _seen[(key, who)] = value
    if first:
        level, message, args = _first_evaluation(client, key, context, value, default)
        log.log(level, message, *args)
        # LaunchDarkly: a flag value change listener is called when this flag's value
        # for this context changes, even if nobody loads a page.
        # https://launchdarkly.com/docs/sdk/features/flag-changes
        client.flag_tracker.add_flag_value_change_listener(key, context, lambda change: _on_change(who, change))
    elif old != value:
        log.info("flag %s for %s changed: %s -> %s", key, who, _show(old), _show(value))


def _first_evaluation(client, key, context, value, default):
    """Return (level, message, args) for the first time a flag is evaluated for a user."""
    # LaunchDarkly: the evaluation reason says why this value came back.
    # https://launchdarkly.com/docs/sdk/features/evaluation-reasons
    reason = client.variation_detail(key, context, default).reason or {}
    kind, error = reason.get("kind", "unknown"), reason.get("errorKind")
    base = "flag %s for %s: %s (first evaluation, reason: %s%s)"
    args = (key, context.key, _show(value), kind, f" {error}" if error else "")
    if error == "FLAG_NOT_FOUND":
        return logging.WARNING, base + ". This flag key is not in the environment of your SDK key", args
    if error == "CLIENT_NOT_READY":
        return logging.WARNING, base + ". The client is not connected, so this is the default", args
    return (logging.WARNING if kind == "ERROR" else logging.INFO), base, args


def _on_change(who, change) -> None:
    with _lock:
        old = _seen.get((change.key, who))
        if old == change.new_value:
            return
        _seen[(change.key, who)] = change.new_value
    log.info("flag %s for %s changed: %s -> %s", change.key, who, _show(old), _show(change.new_value))


def _show(value) -> str:
    """Booleans read as on and off. None means the SDK has no value for the flag."""
    if value is True:
        return "on"
    if value is False:
        return "off"
    if value is None:
        return "no value (flag missing or client not ready)"
    return repr(value)
