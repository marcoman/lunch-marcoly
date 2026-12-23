# ResilienceBank — Application Specification

Shared specification for the [90-security](README.md) series (`901-base`,
`902-mitigation`, `903-zero-day`).

## 1. Purpose and boundaries

ResilienceBank simulates a small multi-service financial environment so a
presenter can demonstrate two ideas:

1. **Pre-emptive resilience (Demo A):** instead of staying fully open or going
   completely offline during a security incident, the application transitions
   into **degraded** mode—keeping essential operations running while
   tightening identity, transfer, reporting, and AI behavior—and then recovers
   progressively.
2. **Reactive containment and remediation (Demo B):** when a fictional SCA
   scanner flags a critical vulnerability in an optional logger, a kill-switch
   flag immediately routes away from the vulnerable library while essential
   audit logging continues, and Release Autopilot governs the replacement PR.

**Hard boundaries:**
- **Simulated only:** no real transactions, real money, real authentication,
  real PII, or real vulnerable packages.
- **Not a security product:** LaunchDarkly does not detect threats or replace
  IAM, WAF, SIEM, or SCA tools. The **About** tab on every web page states this
  plainly.
- **Offline deterministic reset:** the presenter can always reset synthetic
  state locally, even if LaunchDarkly or an LLM provider is unreachable.

**Python only:** the rest of this repository often repeats an example in several
languages. This series does not. Its subject is how to handle a specific
operational problem, not how each SDK is called, so there is one Python
application and no language variations are planned.

---

## 2. Simulated services

Implemented as clean Python modules inside one process (`python/`):

| Service | Code tag | Simulated activity |
|---------|----------|--------------------|
| Authentication & accounts | `AUTH` | `logon`, `logoff`, `account_create`, `session_timeout` |
| Transfers | `XFER` | Low-value transfers, high-value transfers (against company limit), approvals |
| Balances & history | `ACCT` | Balance inquiries, transaction history reads |
| Reporting | `RPT` | Full analytical reports vs essential operational summaries |
| AI analysis (`ai_stub.py`) | `AI` | Transaction risk review and recommended actions (stubbed in v1; Agent Management in Phase 2b) |
| Diagnostic logging (`demo_logger`) | `LOG` | Optional application diagnostic logs (the fictional vulnerable dependency in Demo B) |
| Essential audit logging (`audit_logger`) | `AUDIT` | Independent compliance/audit trail; **has no flag**, so nothing can turn it off |
| Incident simulator | `SEC` | Generates synthetic threat signals and SCA/SBOM advisories |

---

## 3. Operating modes and capability matrix

There is one flag per service, each with the variations `normal`, `degraded`,
and `emergency`. The **operating mode** in the banner is not a flag. It is
derived: the most restrictive service wins.

| Service / Capability | `normal` | `degraded` | `emergency` |
|----------------------|----------|--------------|-------------|
| `ACCT` View balances & history | Enabled | Enabled | Enabled |
| `ACCT` Update contact details | Enabled | **Refused** (read-only) | Refused (read-only) |
| `AUTH` Logon / logoff | Standard logon | **Step-up MFA** required on logon | Re-auth required; non-essential sessions expired |
| `AUTH` Account creation | Instant | **Queued for review** | Disabled |
| `AUTH` Session idle timeout | 30m (low timeout rate) | **5m** (visible `session_timeout` spike) | **2m** (aggressive expiration) |
| `XFER` Below company limit | Enabled | **Extra verification** (simulated) | Disabled |
| `XFER` At or above company limit | Enabled | **Manual approval** queue | Disabled |
| `RPT` Reports | Full reports | **Essential summaries** only | Disabled |
| `AI` Transaction analysis | Standard + automated actions | **Read-only** conservative stub; actions disabled | **Read-only** conservative stub; actions disabled |
| `LOG` Diagnostic logger | `demo_logger` | `safe-fallback` (no-op) | Off |
| `AUDIT` Essential audit log | Enabled | Enabled | Enabled |

### Local safety floor (non-negotiable)

LaunchDarkly server-side SDKs retain last-known flag values if disconnected.
`policy_engine.py` therefore enforces a local safety ceiling:

- Restrictiveness rank: `normal (0) < degraded (1) < emergency (2)`.
- For each service, `mode = max(flag_mode, local_floor)`.
- Startup default is conservative if the SDK fails to initialize.
- The floor lives in code and has no button. A stale or disconnected SDK stream
  can never loosen a restriction below it.

---

## 4. Customer cohorts, limits, and LaunchDarkly targeting

Simulated traffic draws from a pool of synthetic customers with explicit
attributes so vigilance visibly concentrates on higher-risk cohorts.

### `customer` context attributes (used directly in `902`)

| Attribute | Values / shape | Purpose |
|-----------|----------------|---------|
| `key` | e.g. `cust-001` … `cust-020` | Stable customer identifier |
| `tier` | `standard`, `large`, `vip` | Identifies elevated-vigilance cohorts |
| `balanceBucket` | `under-1000`, `over-1000` | Distinguishes higher-balance accounts |
| `accountBalance` | Numeric (e.g. `250` – `250000`) | Displayed in simulated activity |

### Cohort behavior and LaunchDarkly surfaces in `902-mitigation`

- **Segment `large-customers`:** matches `tier` in `["large", "vip"]` (or
  `balanceBucket == "over-1000"`).
- **Automatic elevated vigilance:** events for `large` / `vip` customers are
  automatically tagged, timed, written to `audit_log`, and highlighted in the
  live feed—and can be targeted with stricter rules or staged separately during
  recovery.
- **Company transfer limit (`transfer-approval-limit`, number flag):** company-
  defined threshold (default `500` or `1000`). When `XFER` is `degraded`, transfers
  below the limit require simulated extra verification; transfers at or above
  the limit enter the manual approval queue. Tightening the flag in LaunchDarkly
  immediately lowers the threshold without redeployment.

### Flag inventory (`902-mitigation`)

| Key | Kind | Variations / default | Purpose |
|-----|------|----------------------|---------|
| `auth-service-mode`, `xfer-service-mode`, `acct-service-mode`, `rpt-service-mode`, `ai-service-mode`, `log-service-mode` | String | `normal`, `degraded`, `emergency`; off variation `emergency` | Per-service posture. `log-service-mode` is the Demo B kill switch |
| `bank-operations-enabled` | Boolean | `true` | Prerequisite of every service flag. Turning it **off** is the emergency stop |
| `transfer-approval-limit` | Number | e.g. `1000` (normal) / `500` (tightened) | Company-defined high-value threshold; targetable by `large-customers` segment |

Each service flag requires `bank-operations-enabled` to be `true`. A prerequisite
flag that is off always counts as unmet, which is why off means stop. An unmet
prerequisite serves the **off variation**, so that must be `emergency`. See
[flag prerequisites](https://launchdarkly.com/docs/home/flags/prereqs).

`901-base` simulates these flags in memory and lets the presenter change them
in the **Controls** tab. The pipeline changes the same flags, the last write
wins, and **Clear** or **Reset** returns them all to `normal`. `AUDIT` has no
flag.

### Recovery ramp

| Stage | Services | Ramp |
|-------|----------|------|
| 1 | `ACCT`, `AUDIT` | None. Confirms they held |
| 2 | `AUTH` | 5/10/20/50/100% over about 20 seconds |
| 3 | `XFER` | `901`: 5/10/20/50/100% over about 20 seconds. `902`: a LaunchDarkly progressive rollout, 25/50/100%, one minute each |
| 4 | `ACCT`, `RPT`, `AI`, `LOG` | 5/10/20/50/100% over about 10 seconds, then `SCAN` |

Stage 4 opens with a **PATCHED** signal: `demo_logger@1.4.2` becomes
`demo_logger@1.4.3`, so `LOG` never returns on the vulnerable build. It stands in
for a manual dependency bump and redeploy. `903-zero-day` shows the governed
version. The next detection starts over on `1.4.2`.

Each customer has a fixed bucket, so a restored customer stays restored as the
percentage grows. With 20 sample customers, 20% is exactly four. LaunchDarkly
hashes the context key instead, so real percentages are approximate. `902` uses
200 sample customers, so that 5% reliably finds somebody.

The guardrail runs before each increase. More than 10% of
transfers failing in the last 60 seconds (with at least 20 transfers), or an engaged emergency stop, rolls the
stage back. Below 20 transfers the page says
"collecting data" and not "passing". Balance lookups are left out, because they
never fail and would hide failing transfers. Traffic rises to 120 events a minute
during recovery, so there is enough to judge. That check is what makes this a guarded rollout and not only a
progressive one.

*(Optional later addition: Agent Management config `transaction-analysis-agent`
in Phase 2b.)*

---

## 5. Fictional security signal lineage (Demo B)

To show how LaunchDarkly sits downstream of an AppSec toolchain without naming
real vendors or colliding with real CVE numbers, the logger incident emits an
explicit synthetic lineage:

1. **SBOM inventory:** `CycloneDX` manifest lists `demo_logger@1.4.2`.
2. **Fictional SCA alert:** **UberSoftSec SCA** flags `demo_logger@1.4.2`.
3. **Fictional advisory:** **`DEMO-CVE-2026-0042`** (**CVSS 9.8 Critical**,
   fictional) — unsafe diagnostic log interpolation.
4. **Incident policy recommendation:** set `log-service-mode` to
   `degraded` (`safe-fallback`) while keeping `audit_logger` active, then ship `safe_logger`
   through Release Autopilot (`903-zero-day`).

---

## 6. Dashboard layout and live event styling

Vanilla HTML/CSS/JS with the standard **LaunchDarkly · lab** drawer on the
right (splitter optional, **About** tab required).

### Five main panels

1. **Operating Status (hero element):** large color-coded mode banner —
   **Green** (`NORMAL`), **Amber** (`DEGRADED`), **Red** (`EMERGENCY`) —
   derived from the service flags, plus threat status badge and emergency-stop
   state.
2. **Per-Service Status Strip:** compact cards for `AUTH`, `XFER`, `ACCT`,
   `RPT`, `AI`, `LOG`, and `AUDIT` showing each service's effective state,
   event rate, and last state transition.
3. **Incident Control:** a five-stage pipeline under button control —
   `SCAN` (pulsing; most scanner findings do not apply) → `Vulnerability
   detected` (in our SBOM, not active exploitation) → `Triage` →
   `Mitigating` (person authorizes degraded mode, or an automated reaction
   fires) → `Recovering`, then back to `SCAN`. `Clear threat signal` returns
   to `SCAN` and keeps the log. `Reset` wipes it. Traffic rate defaults to
   ~60 events/min.
4. **Application Health:** rolling 60-second metrics — Transaction Success Rate,
   P95 Latency, Error Rate, AI Completion Rate, % Restricted, MFA Challenges, and
   audit total. A metric names its cause (`XFER DEGRADED`) only when that
   service's mode really moves it.
5. **Unified Live Activity Feed:** single scrolling stream with **service
   filter pills** (`All | AUTH | XFER | ACCT | RPT | AI | LOG | AUDIT | SEC`)
   plus a `Large/VIP only` toggle.

### Security posture

| Status | Meaning |
|--------|---------|
| `CLEAR` | No finding applies to our software |
| `CRITICAL` | A finding applies. No response has been chosen |
| `EXPOSED` | Services are degraded or recovering, but `LOG` still runs the vulnerable version |
| `PROTECTED` | `LOG` no longer uses the vulnerable version |
| `RECOVERING` | Services are ramping back while `LOG` stays contained |
| `PATCHED` | The dependency was replaced. The last recovery stage is running |

### Data-flow icons

A two-way arrow means data moves both ways. A diode points the one way data can
still move: out of `ACCT` (balances can be read, not changed) and into `AI`
(transactions are analyzed, no actions come back).

### Visual hierarchy for event rows

Use color and typography deliberately so changes jump off the screen without
turning into noise:

- **Service pill:** fixed-width badge per service (`AUTH`, `XFER`, `ACCT`,
  `RPT`, `AI`, `LOG`, `AUDIT`, `SEC`).
- **Outcome color:**
  - **Green:** normal completion
  - **Amber:** degraded / step-up verification / pending approval / tightened
    timeout
  - **Red:** blocked / error / critical security advisory
  - **Blue / Cyan:** essential audit entry or mode/recovery transition
- **Bold:** the trigger value or cohort (**`$1,250`**, **`VIP`**, **`LARGE`**,
  **`CVSS 9.8`**, **`DEGRADED`**).
- *Italics:* the policy reason or effect (*`step-up MFA`*, *`idle timeout 5m`*,
  *`manual approval required`*, *`audit logged automatically`*).

---

## 7. Local storage and HTTP API

### SQLite (`python/data/resiliencebank.db`, git-ignored)

- `transactions(id, ts, customer_key, tier, balance_bucket, kind, amount, mode, duration_ms, outcome, reason)`
- `events(id, ts, service, event_type, severity, customer_key, tier, mode, summary, detail_json)`
- `audit_log(id, ts, service, customer_key, tier, action, details)` — written
  directly by `audit_logger`. No flag affects it.

### HTTP endpoints (`server.py`)

| Method & Path | Behavior |
|---------------|----------|
| `GET /api/state` | Bank branding, derived operating mode, each service flag with its evaluation reason, emergency stop, reaction and ramp progress, transfer limit, threat state, active SCA advisory, recovery stage, per-service summaries |
| `GET /api/metrics` | Rolling health metrics (baseline vs current), recent filtered events (`?service=...&cohort=...`), recent transactions |
| `POST /api/pipeline/detect` | SCAN → vulnerability detected. The fictional CVE is in our SBOM. Operations stay `normal`. Not active exploitation |
| `POST /api/pipeline/triage` | Vulnerability detected → triage, where a person or an automated reaction responds |
| `POST /api/pipeline/authorize` | Triage → mitigating. Sets every service flag except `LOG` to `degraded` |
| `POST /api/pipeline/automate` | Triage → mitigating. Three steps, 5 seconds apart: `LOG`, then `AUTH`, then `XFER`, `ACCT`, `RPT`, `AI` |
| `POST /api/pipeline/recover` | Starts recovery, advances one stage, or retries a rolled-back stage. Refused while a reaction or ramp is running |
| `POST /api/incident/clear` | Stand down from any stage back to SCAN. Cancels timed steps and returns every flag to `normal`. Keeps the event history |
| `POST /api/flags` | One-off change: `{"service": "AUTH", "variation": "degraded"}`. The last write wins |
| `POST /api/flags/emergency-stop` | `{"engaged": true}` or `false` |
| `GET /brand/icon` | The icon named in `bank.json` |
| `GET /api/recovery/summary` | Measured SQLite summary: incident duration, events processed, restricted count, error-rate delta, recovery stages completed |
| `POST /api/reset` | Deterministic local reset (clears SQLite tables, incident state, flags, and counters; works offline) |

---

## 8. Demonstration flows

### Demo A — Intelligent degradation and recovery (`902-mitigation`)

1. **Healthy baseline:** `normal` mode, green status, steady ~60 events/min
   across `AUTH`, `XFER`, `ACCT`, `RPT`, `AI`, `AUDIT`.
2. **Vulnerability detected** (click `Simulate detection`): the pipeline leaves `SCAN`. The fictional CVE
   is in our software and operations stay `normal`. The presenter then
   authorizes degraded mode, or the automated reaction fires. In `902` that
   reaction is a LaunchDarkly flag change.
3. **Degraded operation:** mode switches to amber `DEGRADED` without
   redeploying. Balances and essential operations continue; `AUTH` enforces
   step-up MFA and 5m timeouts; transfers above `transfer-approval-limit` queue
   for approval; `Large/VIP` traffic shows elevated logging/alerts; metrics
   stabilize.
4. **Controlled recovery:** click `Begin recovery`, then advance. Each stage
   raises real percentage rollouts. `XFER` is a LaunchDarkly progressive rollout. Review the
   SQLite-backed recovery summary.
5. **Optional Emergency Containment:** engage the emergency stop, freezing transfers and new accounts while balances and
   `AUDIT` remain active.

### Demo B — Zero-day containment and remediation (`902` + `903-zero-day`)

1. **Normal logging:** `demo_logger@1.4.2` writes optional diagnostic logs;
   `audit_logger` writes independently.
2. **Advisory arrives:** click `Simulate detection`. The posture card shows
   `CycloneDX SBOM → UberSoftSec SCA → DEMO-CVE-2026-0042 (CVSS 9.8)`.
3. **Immediate containment:** set `log-service-mode = degraded`.
   `demo_logger` stops immediately; transactions and `audit_logger` continue.
4. **Remediation PR + Release Autopilot (`903-zero-day`):** open a clean PR
   introducing `safe_logger` against the private repo; Release Autopilot
   classifies the PR, proposes a flag, and governs rollout of the replacement;
   once verified, remove `demo_logger`.

---

## 9. Acceptance checks by variation

- **`901-base` (`:8910`):** runs with stdlib only (no LD SDK needed); generates
  synthetic `AUTH`/`XFER`/`ACCT`/`RPT`/`AI`/`AUDIT` traffic into SQLite;
  filter pills and bold/italic/colored rows render cleanly; the pipeline
  changes flags and recovery ramps; local reset restores clean baseline; **About** tab present.
- **`902-mitigation` (`:8920`):** changing a service flag, `bank-operations-enabled`, or
  `transfer-approval-limit` in LaunchDarkly
  updates live behavior with no restart; `large-customers` segment targets
  Large/VIP context; local safety floor overrides stale/disconnected SDK;
  recovery summary reflects actual SQLite counts.
- **`903-zero-day`:** patch applies cleanly on the private repo baseline;
  Release Autopilot classifies the `safe_logger` PR and creates/wraps the
  replacement flag; `audit_logger` stays uninterrupted throughout.
