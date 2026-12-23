# 90-security

**ResilienceBank** — cyber-resilience examples showing how LaunchDarkly helps an
application stay open in a degraded state during a security incident, recover
progressively, and contain a simulated zero-day dependency.

> **Disclaimer:** LaunchDarkly is **not** a security product, scanner, or
> firewall. It sits downstream of security detection tools and controls runtime
> operating posture and release flow. Every transaction, account event, balance,
> security alert, and CVE in this series is **synthetic**.

Keywords: **feature flags** · **multivariate variations** · **segments** ·
**contexts** · **guarded rollouts** · **kill switch** · **Release Autopilot**

Docs:
- [Feature flags](https://launchdarkly.com/docs/home/flags)
- [Segments](https://launchdarkly.com/docs/home/segments)
- [Guarded rollouts](https://launchdarkly.com/docs/home/releases/guarded-rollouts)
- [Release Autopilot](https://launchdarkly.com/docs/home/release-autopilot)

## Examples in this series

| Folder | What it shows | Port | Status |
|--------|---------------|------|--------|
| [901-base](901-base/) | Standalone mock ResilienceBank with no LaunchDarkly. Synthetic traffic, incident pipeline, and simulated per-service flags in `policy_engine.py` | `:8910` | Built (Python) |
| [902-mitigation](902-mitigation/) | One flag per service (`normal` / `degraded` / `emergency`) with a `bank-operations-enabled` prerequisite (off = emergency stop), `customer` context + `large-customers` segment, company transfer limit, local safety floor, percentage rollouts, and a progressive rollout for `XFER` | `:8920` | Built (Python) |
| [903-zero-day](903-zero-day/) | Reactive Log4j-style containment (`demo_logger` → `safe-fallback`) plus Release Autopilot PR workflow for shipping `safe_logger` against a private GitHub repo | reuses `:8920` (or `:8930`) | Stub |

Shared behavior, capability matrix, event styling, SQLite schema, and API
endpoints live in [application.md](application.md).

## Branding (`bank.json`)

Copy [bank.json.example](bank.json.example) to `bank.json` to customize the bank
name, icon, and account count for every example in the series.

| Field | Meaning |
|-------|---------|
| `bankName` | Main heading and page title |
| `icon` | Image path relative to `90-security/` (put customer logos in `customizations/`) |
| `accountCount` | Displayed total. The activity log samples 20 customers (200 in `902`) |

A missing `bank.json` or bad value falls back to ResilienceBank and
`assets/bank-icon.svg`. Both `bank.json` and `customizations/` are git-ignored
so customer names and logos stay local.

## Build order

1. **901-base** — prove the simulated multi-service bank, live event feed, and
   incident degradation loop without LaunchDarkly.
2. **902-mitigation** — import the `901-base` modules, answer the
   `policy_engine.py` seam with the LaunchDarkly server-side SDK, add `rest/`
   provisioning scripts, and verify
   Demo A (Normal → Incident → Degraded → Recovery).
3. **903-zero-day** — add the `safe_logger` patch, guidance, and runner script
   modeled on [80-release-autopilot](../80-release-autopilot/) and calibrate
   Demo B against a private GitHub repository.
4. **Later (Phase 2b)** — replace `ai_stub.py` with a LaunchDarkly Agent
   Management configuration (`transaction-analysis-agent`) so AI model and tool
   permissions shift automatically in `degraded` mode.

## Stack

This series is **Python only**. It shows how to address specific problems, not
how the SDK differs by language.

- **Backend:** Python 3.12+ standard library (`ThreadingHTTPServer`, `sqlite3`)
  in the root `.venv`, plus `launchdarkly-server-sdk` starting in `902`.
- **Frontend:** Vanilla HTML/CSS/JS with the standard **LaunchDarkly · lab**
  drawer (`About`, controls/status, trace).
- **Reset:** Every runnable app includes a local **Reset** control that clears
  synthetic state and restores the baseline even when LaunchDarkly is offline.
