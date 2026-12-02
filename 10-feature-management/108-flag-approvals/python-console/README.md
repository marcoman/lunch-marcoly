# 108-flag-approvals — Python console

Curses grid navigator for LaunchDarkly **approvals**.

The number of moves is ordinary application state. One boolean flag, `show-navigation-move-count-approval`, decides whether **Count** is visible. This program cannot turn that flag on itself. **R** creates an approval whose only instruction is `turnFlagOn`. A person approves it in LaunchDarkly. **Y** applies it, and the next evaluation shows the count.

The request is named `Turn on the move count` plus a counter in `../.request-count`, the same file the web servers use. The comment records `108-flag-approvals[python-console]` and the local date and time. **Z** deletes the requests and turns the flag off. It does not put the counter back to 1.

Keywords: **approvals** · **feature flags** · **boolean variations**

Docs: [Approvals](https://launchdarkly.com/docs/home/releases/approvals)

## Prerequisites

- Python **3.12+** and the repository `.venv`
- A terminal with curses support, about 80×24
- Flag provisioned by [REST](../rest/)
- `LD_SDK_KEY` for evaluation
- `LD_API_ACCESS_TOKEN`, `LD_PROJECT_KEY`, and `LD_ENVIRONMENT_KEY` for **R** / **Y** / **Z**

## Run

```bash
source .venv/bin/activate
export LD_SDK_KEY="sdk-..."
export LD_API_ACCESS_TOKEN="api-..."
export LD_PROJECT_KEY="lunch-marcoly"
export LD_ENVIRONMENT_KEY="production"

cd 10-feature-management/108-flag-approvals/python-console
python 108-flag-approvals.py
```

## Keys

| Key | Action |
|-----|--------|
| **R** | Request approval (`turnFlagOn`). An open request is reused |
| **Y** | Apply, after LaunchDarkly reports the review approved |
| **Z** | Delete this flag's requests, turn the flag off, clear the count |
| Arrows / WASD | Move. The count still increases while the row is hidden |
| **L** | Logout |
| **Q** | Quit |

The Approvals dashboard hides a request that names no reviewer. The link on the right opens that request. Approve it in LaunchDarkly. Do not apply it there.

While nothing has changed, the last trace line stays **polling**.

## Where to look

| What you see | Where it is |
|--------------|-------------|
| SDK client starts | `init_launchdarkly` |
| The count-flag evaluation | `evaluate_count` |
| Poll until the review changes | `run_grid` |
| Create, apply, and reset | `../approvals.py` |

Keywords: feature flags · approvals · boolean variations
