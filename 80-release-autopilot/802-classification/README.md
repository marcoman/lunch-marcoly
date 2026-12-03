# 802-classification

**Status: stub — not implemented yet.**

Release Autopilot reads a pull request and decides whether the change needs a
feature flag. The decision is one of four outcomes: `suggested`,
`reuse-existing`, `already-flagged`, or `not-suited`. Each comes with a
confidence, a risk, and reasons.

[801-hello-app](../801-hello-app/) already showed `suggested`: a new settings
page that writes data. This lesson shows the other outcomes, and shows that the
same diff can change outcome when the repository guidance changes.

Keywords: **Release Autopilot** · **auto-flagging** · **flag recommendation** ·
**repository guidance** · **release posture**

Docs: [Release Autopilot FAQ](https://launchdarkly.com/docs/home/release-autopilot/faq)
(see "What drives a recommendation" and "Change Release Autopilot behavior for your repository")

## Intended aha

Release Autopilot does not flag everything. It recommends a flag when a change
reaches users on a live path, and it recommends against one when nothing in
production would notice. The reasons name the files and behaviors it saw, and
the guidance file it used.

## Direction

- Three small PRs against the 801 app: one that gets `suggested`, one that gets
  `not-suited` (a refactor, a docs change, or a test change), and one that gets
  `already-flagged` (the diff already checks a flag).
- `reuse-existing` needs a flag that already guards the same unreleased
  feature. It is costly to stage. Leave it out unless it earns a place.
- A fourth variation: the same diff under a conservative guidance file and a
  low-overhead one. Show that the verdict can flip, and where the guidance is
  named in the reasons.
- Classification is not deterministic. Keep each diff as a checked-in patch,
  state the outcome to expect, and say what to do when the model disagrees
  (reply `@launchdarkly replan` with a reason).
- Do not script an approval. The runner reads the comment and decides.

## When implementing

1. Reuse the 801 baseline app (`:18010`). Start from `reset` and `baseline`,
   then apply this example's patches. The example has no app and no port of its
   own. Branch names carry the number, like 801.
2. One branch and one PR per outcome, each opened non-draft so Release Autopilot
   runs on open. A push to an open PR does not start a new analysis.
3. `verify`-style output that prints the outcome and the guidance source named
   in the reasons.

## Implementation

| Language | Directory | Status |
|----------|-----------|--------|
| *(none yet)* | — | Stub |
