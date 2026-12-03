# 807-capstone

**Status: stub — not implemented yet.**

One change, start to finish. A pull request opens, Release Autopilot classifies
it and recommends a flag, a person approves, a release plan rolls it out, a
regression triggers a rollback, a fix ships, and cleanup removes the flag.

The parts work better together than apart. This is the lesson that shows it.

Keywords: **Release Autopilot** · **auto-flagging** · **auto-releasing** ·
**guarded rollout** · **auto-cleanup** · **feature flags**

Docs: [Release Autopilot](https://launchdarkly.com/docs/home/release-autopilot)

## Intended aha

No single step is the product. The loop is: change, flag, release, watch, roll
back, fix, clean up. Each handoff is visible, and a person decides at the
points that matter.

## Direction

- Mirror [20-capstone-1](../../20-agent-management/20-capstone-1/): earlier
  lessons keep their own numbers and do not roll into this one.
- Do not build this before [802](../802-classification/) through
  [806](../806-cleanup/). It reuses what they establish.
- One narrative PR, one flag key, one metric, one reset script that puts the
  repo and LaunchDarkly back.
- Run it with the [monitor](../monitor/) beside the 801 baseline app
  (`:18010`). The rail is the storyline.
- Humans approve. The scripts never approve.

## When implementing

1. Write the sequence as a table first: step, who acts, where it shows up
   (GitHub, LaunchDarkly, the app).
2. Keep the app to the 801 hello app. The story is the loop, not new features.
3. Time budget: say how long a full run takes, because several steps wait on
   Release Autopilot.

## Implementation

| Language | Directory | Status |
|----------|-----------|--------|
| *(none yet)* | — | Stub |
