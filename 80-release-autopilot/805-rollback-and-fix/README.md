# 805-rollback-and-fix

**Status: stub — not implemented yet.**

A release goes wrong, and LaunchDarkly stops it. A guarded rollout watches
metrics while a flag moves to more users. When a metric regresses, the rollout
can roll back. Then the team fixes the cause and tries again.

This lesson follows [804-release-plans](../804-release-plans/): the flag is
already released by a plan, and now a fault shows up.

Keywords: **guarded rollout** · **regression** · **rollback** · **metrics** ·
**Release Autopilot** · **flag release plans**

Docs: [Guarded rollouts](https://launchdarkly.com/docs/home/releases/guarded-rollouts)

## Intended aha

A bad release is detected by a metric, not by someone noticing. The rollback is
automatic. The fix is a second, normal change, and the flag lets the team ship
it safely.

## Direction

- Reuse the metrics and the latency-violation idea from
  [15-guarded-rollout](../../99-use-cases/15-guarded-rollout/) and
  [23-api-guarded-rollout](../../99-use-cases/23-api-guarded-rollout/).
- A guarded rollout must serve each step to a minimum number of contexts, or it
  extends or rolls back. One person clicking the page will not do it. Add a
  traffic generator, like the monitor in 15.
- Reuse the 801 baseline app (`:18010`). The fault and the fix both arrive as
  patches, so each is a PR that Release Autopilot can see.
- Define "fix" before building. Two options: toggle the fault off, or open a
  second PR that Release Autopilot classifies again. The second is the better
  story.
- Keep the stage length short for demos, but check that LaunchDarkly accepts it.

## When implementing

1. Own metric keys and flag key. Do not reuse 15's.
2. Decide how the app emits the metric (a `track` call) without changing the
   baseline. The fault patch is the likely home.
3. The [monitor](../monitor/) shows the guardrail state and the rollout stage.
   The app only has to make the fault visible on the page.

## Implementation

| Language | Directory | Status |
|----------|-----------|--------|
| *(none yet)* | — | Stub |
