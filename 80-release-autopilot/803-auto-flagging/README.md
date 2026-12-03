# 803-auto-flagging

**Status: stub — not implemented yet.**

After Release Autopilot recommends a flag, a person decides what happens to the
plan. This lesson covers the commands and the shape of the flag it creates:
approve, refine, replan, reject, and revert.

[801-hello-app](../801-hello-app/) already covered `@launchdarkly approve flag`:
the flag `settings-page` was created off, and LaunchDarkly pushed one commit
that gated the page. This lesson goes further, on the same kind of PR.

Keywords: **Release Autopilot** · **auto-flagging** · **feature flags** ·
**pull request commands** · **flag naming** · **repository guidance**

Docs: [Release Autopilot FAQ](https://launchdarkly.com/docs/home/release-autopilot/faq)
(see "Respond to a proposal" and "Commands you can use on a pull request")

## Intended aha

The flag is a proposal until someone approves it. A person can change the plan
(`refine`), throw it away (`replan`), decline it (`reject`), or undo a flag
that was already created (`revert`). The code that LaunchDarkly writes follows
the guidance in the repo: the SDK variable, the flag name, the flag type.

## Direction

- One PR, then walk the commands in order: `refine` the flag shape (for
  example a string flag instead of a boolean), `replan` with context, `reject`,
  and `revert` after approval.
- Use repository guidance for naming and SDK usage, as 801 does for
  `LD_SDK_KEY`. Show the commit LaunchDarkly pushes and compare it with the
  guidance.
- Keep the instruction text as files, plus a checked-in patch for each
  step, as a deterministic fallback when the model drifts.
- Do not turn on auto-releasing here. That is
  [804-release-plans](../804-release-plans/).

## When implementing

1. Reuse the 801 baseline app (`:18010`). Start from `reset` and `baseline`,
   then apply this example's patches. No app or port of its own. Branch names
   carry the number.
2. The reset script must also remove the flag, because a leftover flag changes
   the next run. 801's `reset --delete-flag` is the model.
3. Say plainly which commands need a connected GitHub account. Every
   `@launchdarkly` command except `help` does.

## Implementation

| Language | Directory | Status |
|----------|-----------|--------|
| *(none yet)* | — | Stub |
