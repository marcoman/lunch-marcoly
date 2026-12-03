# 80-release-autopilot

Release Autopilot, one step at a time. Each folder proves one part against a private GitHub repo that you own.

| Folder | What it proves | Status |
|---|---|---|
| [801-hello-app](801-hello-app/) | A private repo is ready: a PR that adds a settings page gets a LaunchDarkly check and a plan, and approving wraps the page in a flag | Built: web app, patch, README, and script |

Later folders are not built yet. The candidates are classification, auto-flagging, release plans, rollback, and cleanup.

## One virtual environment for the series

Every example in this series shares one Python virtual environment at `80-release-autopilot/.venv`. It is git-ignored. Each example's README says when to create it and what to install. If two examples ever need conflicting package versions, give the later one its own venv.

Docs: [Release Autopilot](https://launchdarkly.com/docs/home/release-autopilot)
