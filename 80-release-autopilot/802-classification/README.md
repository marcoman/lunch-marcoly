# 802-classification

**Status: patches, guidance, and scripts are built and tested offline. Not yet run against real Release Autopilot, so no result below is confirmed. The monitor table waits for that run.**

Release Autopilot reads a pull request and decides whether the change needs a
feature flag. The decision is one of four outcomes: `suggested`,
`reuse-existing`, `already-flagged`, or `not-suited`. Each comes with a
confidence, a risk, and reasons. The GitHub app also has `ask_human`, for when
it needs to ask you a question first. You cannot force that one.

[801-hello-app](../801-hello-app/) already showed `suggested`: a new settings
page that writes data. This lesson shows the other outcomes, and shows that the
same diff can change outcome when the repository guidance changes. It stops at
the verdict. Nothing here is approved, so no flag is created.

Keywords: **Release Autopilot** · **auto-flagging** · **flag recommendation** ·
**repository guidance** · **release posture**

Docs: [Release Autopilot FAQ](https://launchdarkly.com/docs/home/release-autopilot/faq)
(see "What drives a recommendation", "Where Release Autopilot looks for guidance", and "What guidance can set")

## Intended aha

Release Autopilot does not flag everything. It recommends a flag when a change
reaches users on a live path, and it recommends against one when nothing in
production would notice. The reasons name the files and behaviors it saw, and
the guidance file it used. One small feature can get three different answers,
depending on how it is written and what your repo says about flags.

## The four pull requests

All four run against the 801 baseline app. They are independent branches from
the same baseline. Nothing is merged or approved.

| PR | Branch | The diff | Expected | What it shows |
|---|---|---|---|---|
| A | `802-refactor` | A pure refactor: the nav builder moves out of `page()`. No behavior change | `not-suited`, high confidence | Nothing in production would notice, so no flag |
| B1 | `802-greeting` | A time-of-day greeting on `/hello`, under the baseline guidance (default conservative posture) | Probably no flag, lower confidence | A small visible change can go either way |
| B2 | `802-greeting-low-overhead` | The same diff, opened after a guidance commit sets a low-overhead posture | `suggested` | Guidance alone flips the verdict |
| C | `802-greeting-flagged` | The same greeting, already wrapped in a flag check in the diff | `already-flagged` | The classifier sees an existing gate |

Left out: `reuse-existing`. It needs an unreleased flag that already guards the
same feature in LaunchDarkly, which is costly to stage, and it adds no new idea
here. `ask_human` cannot be forced.

## Things we do not know yet

Settle these in a calibration run before the README states any result.

- **Classification is not deterministic.** The FAQ says two analyses of a
  borderline change can differ. B1 and B2 are borderline on purpose. Record the
  real outcome of each run, state the expected one, and say what to do when the
  model disagrees: reply `@launchdarkly replan` with a reason.
- **Where guidance is read from.** The FAQ lists the sources, not whether the
  default branch or the PR branch wins. Test it. B2 depends on it.
- **How `already-flagged` behaves when the flag does not exist in
  LaunchDarkly.** PR C carries its own small `flag_on` helper, shaped like the
  one Release Autopilot wrote in 801, because the baseline has no SDK code.
  The flag is never created here.
- **The comment text** for every outcome except `suggested` and "suggests no
  changes". Capture the real comments as test fixtures before writing a parser.

## Run it

From your private repo clone, after the 801 `preflight` and `baseline` steps
(the 801 README has them). Each command is its own step, and `open` creates a
real pull request.

```bash
classify.sh list                       # the variants and what to expect
classify.sh open refactor              # A
classify.sh open greeting              # B1
classify.sh open greeting-flagged      # C
classify.sh posture low-overhead       # commits the guidance variant to the default branch
classify.sh open greeting-low-overhead # B2
classify.sh verify <variant>           # checks, the comment, and the outcome
classify.sh verdicts                   # one line per 802 PR
```

`open` refuses when the guidance posture does not match the variant, because
Release Autopilot reads guidance when it analyzes. A, B1, and C can run
together. `prove-setup.sh reset` closes every `802-` PR and deletes those
branches. Do not approve any of them. `classify.sh` has no approve command, on
purpose.

`classify.sh` is a thin wrapper over `801-hello-app/scripts/prove-setup.sh`,
which takes the branch, patch, title, and body from `LAB_*` variables.

## Files

- `patches/refactor.patch`, `greeting.patch`, `greeting-flagged.patch`: one per PR. B1 and B2 share `greeting.patch`.
- `guidance/801-hello-app-low-overhead.md`: the baseline guidance plus a "Release posture" section.
- `scripts/classify.sh`: the runner.
- `scripts/test_patches.py`: every patch applies to the baseline and the app's tests pass. The refactor renders identical pages. The low-overhead guidance differs from the baseline only by the posture section. Run it with `python3 -m unittest test_patches`.

## Still to do

1. **Calibration.** Run the sequence above on real Release Autopilot. Save each
   real comment as a fixture, and record where guidance is read from. Each run
   takes up to about 10 minutes. `classify.sh` recognizes only "Feature flag
   recommended" and "suggests no changes" so far.
2. **Monitor.** Read the outcome, confidence, risk, and guidance source from the
   plan comment, and show them on the Plan card. Follow pull requests by branch
   prefix (`802-`). Add a "this run" table with one row per PR. Poll only the PRs
   that are still running, because four PRs at the current rate would pass
   GitHub's hourly limit. A verdict arriving pulses like the other status
   changes.
3. **README.** What each verdict looks like for real, and what to do when the
   model disagrees.

## When implementing

- Reuse the 801 baseline app (`:18010`). Start from `reset` and `baseline`,
  then apply this example's patches. The example has no app and no port of its
  own. Branch names carry the number, like 801.
- Each PR is non-draft, so Release Autopilot runs on open.

## Implementation

| Language | Directory | Status |
|----------|-----------|--------|
| Shell + patches (runs on the 801 Python app) | `scripts/`, `patches/`, `guidance/` | Built, offline-tested |
