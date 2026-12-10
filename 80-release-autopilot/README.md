# 80-release-autopilot

Release Autopilot, one step at a time. Each folder proves one part against a private GitHub repo that you own.

| Folder | What it proves | Status |
|---|---|---|
| [801-hello-app](801-hello-app/) | A private repo is ready: a PR that adds a settings page gets a LaunchDarkly check and a plan, and approving wraps the page in a flag | Built: web app, patch, README, and script |
| [802-classification](802-classification/) | What Release Autopilot says about a refactor, a small copy change, that same diff under low-overhead guidance, and a flag check for a key that does not exist yet | Calibrated twice (December 8, 2026): see its README |
| [803-auto-flagging](803-auto-flagging/) | Refine, replan, reject, and revert a flag proposal | Stub |
| [804-release-plans](804-release-plans/) | A default flag release plan, and auto-releasing turned on | Stub |
| [805-rollback-and-fix](805-rollback-and-fix/) | A guarded rollout catches a regression, rolls back, and a fix ships | Stub |
| [806-cleanup](806-cleanup/) | Auto-cleanup opens a PR that removes the flag | Stub |
| [807-capstone](807-capstone/) | One change from PR to cleanup | Stub |

801 already shows a first pass at classification (`suggested`) and auto-flagging (`approve flag`). 802 and 803 cover what 801 does not. Stubs are README only. Build them in order, and build 807 last.

The lab is about Release Autopilot variations, not application variations. Every example reuses the 801 baseline app. Each later folder holds patches, guidance files, and a README.

| Folder | What it is | Status |
|---|---|---|
| [monitor](monitor/) | A read-only companion that draws the PR, the checks, the proposal, and the flag as a timeline, beside the app | Built (version 1, covers 801): Python, port 18000 |

## Ports

This series uses five-digit ports, an exception to the four-digit pattern elsewhere. The last digit is the language: `0` Python, `1` Node, `3` Java, `4` .NET.

| Port | Use |
|---|---|
| 18000 | monitor |
| 18010 / 18011 / 18013 / 18014 | the 801 baseline app, in Python / Node / Java / .NET |

802–807 run the 801 baseline app, so they have no ports of their own. 801 runs on `:18010`.

## One virtual environment for the series

Every example in this series shares one Python virtual environment at `80-release-autopilot/.venv`. It is git-ignored. Each example's README says when to create it and what to install. If two examples ever need conflicting package versions, give the later one its own venv.

Docs: [Release Autopilot](https://launchdarkly.com/docs/home/release-autopilot)
