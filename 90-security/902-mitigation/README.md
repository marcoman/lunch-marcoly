# 902-mitigation

**Status: stub — not implemented yet.**

Adds the LaunchDarkly server-side SDK to the ResilienceBank application from
[901-base](../901-base/) so a presenter can run **Demo A** (graceful
degradation into `degraded` mode and progressive recovery) and the
containment half of **Demo B** (`log-service-mode = degraded`).

Spec: [../application.md](../application.md)

Keywords: **feature flags** · **multivariate variations** · **contexts** ·
**segments** · **guarded rollouts** · **kill switch**

Docs:
- [Feature flags](https://launchdarkly.com/docs/home/flags)
- [Segments](https://launchdarkly.com/docs/home/segments)
- [Guarded rollouts](https://launchdarkly.com/docs/home/releases/guarded-rollouts)

## Intended aha

The key moment is not turning the app off—it is watching ResilienceBank stay
open in **degraded** mode without a redeployment: balances and essential
audit logging continue, `AUTH` tightens MFA and session timeouts, high-value
transfers queue for approval against `transfer-approval-limit`, and
`large-customers` receive heightened scrutiny—all backed by a local safety
floor so a disconnected SDK can never weaken a restriction.

## LaunchDarkly resources (`rest/`)

- `auth-`, `xfer-`, `acct-`, `rpt-`, `ai-`, and `log-service-mode` (string:
  `normal`, `degraded`, `emergency`; off variation `emergency`)
- `emergency-stop` (boolean; prerequisite of every service flag, which requires
  it to be `false`)
- `transfer-approval-limit` (number: company limit, targeted with segment)
- Segment `large-customers` on the `customer` context (`tier` in `large`/`vip`)

*(Phase 2b later adds Agent Management config `transaction-analysis-agent` in
place of `ai_stub.py`.)*

## Implementation

| Language | Directory | Port | Status |
|----------|-----------|------|--------|
| Python | `python/` | `:8920` | Stub |
| REST | `rest/` | — | Stub |
