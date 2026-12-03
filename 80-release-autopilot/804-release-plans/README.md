# 804-release-plans

**Status: stub — not implemented yet.**

Pick a release plan for a flag that Release Autopilot already created. A flag
release plan lists the environments to release to, in order. For each one it
names the environment release plan to use and the signal that starts the
release.

[801-hello-app](../801-hello-app/) leaves auto-releasing off, because it needs a
default flag release plan first. This lesson creates that plan and turns
auto-releasing on.

Keywords: **Release Autopilot** · **auto-releasing** · **flag release plans** ·
**environment release plans** · **deploy signals** · **progressive rollout**

Docs: [Deploy signals and flag release plans](https://launchdarkly.com/docs/home/release-autopilot/deploy-signals) ·
[Setting up Release Autopilot](https://launchdarkly.com/docs/home/release-autopilot/setup)
(see "Set default environment release plans")

## Intended aha

Approving a flag is one decision. Releasing it is another. The release plan is
a reusable recipe, so the flag moves through environments by a plan and not by
hand. LaunchDarkly does not ship a default flag release plan. The project needs
one before auto-releasing can do anything.

## Direction

- Reuse the 801 baseline app (`:18010`). A release plan needs a flag, so reach
  flagged code the 801 way: the settings-page PR, then `approve flag`.
- Create a default flag release plan and default environment release plans.
  Flag release plans are a beta API, and the LaunchDarkly UI cannot create or
  edit them. Use the REST API or the MCP server. That fits the `rest/` folder
  convention.
- Turn auto-releasing on for the repo. Once the flag exists, reply
  `@launchdarkly approve release` on the PR. (Before the flag exists, the
  command is `approve`.)
- The default deploy signal, flag evaluation, can start a release up to about
  an hour after the first evaluation. Pick a signal a demo can fire on demand
  (the webhook signal, or a manual trigger). Check the deploy signals docs for
  the current options before choosing.
- No new GitHub work. The PR from 803 or 801 is enough.

## When implementing

1. `rest/` that creates the plans idempotently, with its own keys.
2. A `flag` style script that shows the release state per environment.
3. Make the "auto-releasing is off" message from 801 the starting point, and
   show it change.

## Implementation

| Language | Directory | Status |
|----------|-----------|--------|
| *(none yet)* | — | Stub |
