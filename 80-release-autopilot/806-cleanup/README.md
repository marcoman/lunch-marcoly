# 806-cleanup

**Status: stub — not implemented yet.**

The flag has done its job. Release Autopilot cleans up: it finds flags that are
ready, opens a pull request that removes the flag code, and can archive the
flag after a grace period.

Keywords: **Release Autopilot** · **auto-cleanup** · **automatic archival** ·
**flag lifecycle** · **temporary flags** · **critical environments**

Docs: [Auto-cleanup and automatic archival](https://launchdarkly.com/docs/home/release-autopilot/autocleanup)

## Intended aha

Flags are meant to be removed. The same tool that wrapped the code removes it,
through a pull request that a person reviews and merges.

## Direction

- A flag is "ready for code removal" when it is temporary and launched in every
  critical environment. The project's flag lifecycle settings can add more
  requirements, such as a minimum age. Check the current default age in those
  settings and lower it for the demo.
- The project needs at least one environment marked critical. Check that before
  building. Without one, the flag never becomes ready.
- Use "Trigger now" on an upcoming cleanup, or start a cleanup from the flag.
  The scheduled run is daily.
- Prerequisites from the docs: the Release Autopilot add-on, a GitHub account
  connected to Vega with access to the repo, and a role that allows the
  lifecycle-settings and Vega actions. Scheduled cleanups run with the
  permissions of the member who last saved the cleanup settings.
- Automatic archival is a separate beta setting. Keep it a separate step.

## When implementing

1. Say up front what must be on: the add-on, Vega's GitHub connection, a
   critical environment, and the cleanup settings. Each is a place a runner can
   get stuck.
2. A script that prints the flag's lifecycle state, so the runner sees it move
   toward ready.
3. The cleanup PR is the payoff. Show it and merge it. Add the reset step that
   removes the flag and restores the repo.

## Implementation

| Language | Directory | Status |
|----------|-----------|--------|
| *(none yet)* | — | Stub |
