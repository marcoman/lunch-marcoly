# monitor

**Status: stub — not implemented yet.**

A read-only companion for the whole 80 series. It watches your private GitHub
repo and your LaunchDarkly project, and draws what Release Autopilot is doing:
a timeline rail of events, plus the current state of the PR, the checks, the
proposal, and the flag.

It is not an example and it has no number. It sits beside the 801 baseline app
so the app and the monitor can share one screen.

Keywords: **Release Autopilot** · **pull request checks** · **auto-flagging** ·
**feature flags** · **flag status** · **audit log** · **timeline**

Docs: [Release Autopilot](https://launchdarkly.com/docs/home/release-autopilot)

## Intended aha

Release Autopilot works in GitHub and LaunchDarkly, away from the app. The
monitor puts both in one place, so a person can see the cause (a PR, a comment,
a check) next to the effect (a flag, a toggle, a release).

## Direction

- Read-only. The scripts act. The monitor never approves, merges, or toggles.
- Python standard library, plus `gh` for GitHub. LaunchDarkly reads use the REST
  API with `LD_ACCESS_TOKEN`. Keys stay on your machine, server-side, and never
  go to the browser.
- Poll every few seconds. There are no webhooks, because the monitor runs
  locally.
- Rail events: PR opened, the three `LaunchDarkly /` checks, the proposal
  outcome, `approve flag`, the LaunchDarkly[bot] commit, merge, flag created,
  flag on or off. Sources: PR, check runs, comments, the flag, and the audit log.
- A Changes panel: the PR's own commits, your change and LaunchDarkly's flag
  commit, as short diffs read from GitHub. It works before the merge, which is
  when the flag commit lands. The app's Code tab shows the same changes after
  the merge, from git history.
- Theme: use the same Auto / Light / Dark choice as the app. `localStorage` is
  per port, so pass the choice to the framed app instead of relying on it.
- Split screen: one page, with the 801 baseline app (`:18010`) in an iframe on
  the left and the rail on the right. Two windows also work.
- Grows with the series. Version 1 covers 801. Each later example adds a panel:
  release phases (804), guarded-rollout stage (805), cleanup PR (806).
- Port **:18000** (series level, like a portal).
- Follows the lab pattern: a drawer with About and Steps tabs, the "LaunchDarkly
  · lab" header, and one official docs link. It shows no keys and no project
  URLs.

## When implementing

1. Version 1 only needs 801's events. Do not build later panels until their
   example exists.
2. Take check titles and outcomes from `prove-setup.sh`'s `verify`, so there is
   one place to fix when LaunchDarkly renames a check.
3. Say plainly what it needs: `gh` logged in, `LD_ACCESS_TOKEN`,
   `LD_PROJECT_KEY`, `LD_ENVIRONMENT_KEY`, and the repo name.

## Implementation

| Language | Directory | Status |
|----------|-----------|--------|
| *(none yet)* | — | Stub |
