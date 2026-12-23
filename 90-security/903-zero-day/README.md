# 903-zero-day

**Status: stub — not implemented yet.**

Reactive **Log4j-style remediation** (Demo B) using **Release Autopilot**
against a private GitHub repository that you own, modeled on
[80-release-autopilot](../80-release-autopilot/).

Spec: [../application.md](../application.md)

Keywords: **Release Autopilot** · **kill switch** · **guarded rollouts** ·
**auto-flagging** · **remediation**

Docs: [Release Autopilot](https://launchdarkly.com/docs/home/release-autopilot)

## Intended aha

Security detection, immediate containment, and safe code remediation are three
separate steps:

1. **Detection (simulated):** `CycloneDX SBOM` → **UberSoftSec SCA** flags
   `demo_logger@1.4.2` with fictional **`DEMO-CVE-2026-0042` (CVSS 9.8)**.
2. **Immediate containment (`902`):** setting `log-service-mode` to
   `degraded` stops `demo_logger` immediately while transactions and the
   independent `audit_logger` keep running.
3. **Controlled remediation (`903`):** a PR introduces `safe_logger` (authored
   by a developer or coding agent). Release Autopilot classifies the PR,
   proposes a flag around the replacement path, and rolls it out under
   guardrails before `demo_logger` is removed.

## Direction & calibration notes

- Reuse the `902-mitigation` app as the baseline (patches, `.launchdarkly`
  guidance, and runner script live here—no third copy of the whole app).
- Keep the `safe_logger` PR diff clean without pre-wiring an existing flag
  check in the diff, so Release Autopilot does not classify it as `already
  gated` (lesson from [802-classification](../../80-release-autopilot/802-classification/)).
- Calibrate against your private GitHub repo before presenting live.

## Implementation

| Artifact | Directory | Status |
|----------|-----------|--------|
| Guidance, patches, scripts | `guidance/`, `patches/`, `scripts/` | Stub |
