# 901-base

**Status: built (Python web application on `:8910`).**

Standalone **ResilienceBank** mock application with **no LaunchDarkly SDK**.
It establishes the synthetic multi-service financial environment (`AUTH`,
`XFER`, `ACCT`, `RPT`, `AI` stub, `LOG`, and independent `AUDIT`), the
5-panel live dashboard, and the local incident simulator.

Spec: [../application.md](../application.md)

## Intended aha

One flag per service lets the bank degrade the parts at risk and keep the rest
open. Here those flags are **simulated in memory** in `policy_engine.py`. That
exact seam is where LaunchDarkly plugs in for [902-mitigation](../902-mitigation/).

## Scope for implementation

- **Port:** Python `:8910` (`ThreadingHTTPServer`, stdlib `sqlite3`, vanilla HTML/CSS/JS).
- **Simulated services:** auth/account lifecycle (`logon`, `logoff`,
  `account_create`, `session_timeout`), transfers (low/high vs company limit),
  balances, reports, stubbed AI analyzer, `demo_logger`, and independent
  `audit_logger`.
- **Customer cohorts:** `standard`, `large`, and `vip` tiers with
  `under-1000` / `over-1000` balance buckets; Large/VIP accounts automatically
  carry elevated logging and alert emphasis.
- **Dashboard:** hero Operating Status banner, per-service status strip,
  Incident Control (including offline deterministic **Reset**), Application
  Health metrics, unified live feed with service filter pills and
  color/bold/italic formatting, and **LaunchDarkly · lab** drawer with an
  **About** tab.
- **Tests:** stdlib `unittest` suite covering policy seam, SQLite store,
  service flags, the emergency stop, recovery ramp and rollback, and reset.

## Implementation

| Language | Directory | Port | Status |
|----------|-----------|------|--------|
| Python | [python/](python/) | `:8910` | Built (stdlib + SQLite + `test_app.py`) |
