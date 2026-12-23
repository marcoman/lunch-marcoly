# TODO

Work queue for new lunch-marcoly examples. Ship in this order.

## Next

30-client-sdk folders are **301–309**. JavaScript, React, and Vue in **301–306** use the new numbers, including an About tab. The portal still uses the old names. Remaining stubs:

- [401-no-sdk-singleton](40-dont-do-this/401-no-sdk-singleton/)
- [402-local-if-no-sdk](40-dont-do-this/402-local-if-no-sdk/)
- [99-use-cases/17-migration-flags](99-use-cases/17-migration-flags/)
- [99-use-cases/20-multi-arm-bandit](99-use-cases/20-multi-arm-bandit/) — grid bandit; not `503-mobile-experiment`
- [20-agent-management/20-capstone-1](20-agent-management/20-capstone-1/) — outside **201–209**. Python **:8290**, Node **:8291**, Java **:8292**, .NET **:8293** built, not in the portal. Graph is assess → specialist → finalize. Checked tools (Pig Latin, ROT13, joke tagline) run after the draft and before finalize. Judges and feedback stay on the draft. `201`–`205` stay as they are. English and Spanish live here. Later lessons keep their own numbers and do not roll into the capstone.

New stubs (README only, not built):

- [108-flag-approvals](10-feature-management/108-flag-approvals/) — Web **:8180–:8183** (Python / Node / Java / .NET) and a Python console (**R** / **Y** / **Z**). Node, Java, and .NET consoles are not built. Not in the portal.
- [109-evaluation-reasons](10-feature-management/109-evaluation-reasons/) — `PREREQUISITE_FAILED`, `RULE_MATCH`, `FALLTHROUGH`, `ERROR` on screen. Ports **:8190–:8193** when built.
- [segment-targeting](10-feature-management/segment-targeting/) — included-targets segment, server SDK. Still unnumbered. Read this before [303-synced-segments](30-client-sdk/303-synced-segments/).
- [207-agent-mode](20-agent-management/207-agent-mode/) — agent mode only, one instructions value. Does not roll into the capstone. Ports **:8270–:8273**.
- [208-context-attributes](20-agent-management/208-context-attributes/) — region and audience select a variation. Not `{{ }}` prompt variables. Ports **:8280–:8283**.
- [209-team-rollout](20-agent-management/209-team-rollout/) — sticky percentage rollout bucketed by `team`. Not [14-progressive-rollout](99-use-cases/14-progressive-rollout/). Do not use ports **:8290–:8293** (capstone).
- [307-client-evaluation-details](30-client-sdk/307-client-evaluation-details/) — client `variationDetail()` next to `variation()`.
- [308-client-secure-mode](30-client-sdk/308-client-secure-mode/)
- [309-client-context-cache](30-client-sdk/309-client-context-cache/) — local storage cache, called out in the UI. Not [305-client-bootstrap](30-client-sdk/305-client-bootstrap/).
- [505-automatic-environment-attributes](50-mobile/505-automatic-environment-attributes/)
- [506-mobile-multi-environment](50-mobile/506-mobile-multi-environment/)
- [603-server-errors](60-observability/603-server-errors/) — one deliberate error, visible as an error and a log line. **604** stays free.
- [605-server-metrics](60-observability/605-server-metrics/) — custom metric. [602-server-traces](60-observability/602-server-traces/) is spans only.
- [606-observability-alerts](60-observability/606-observability-alerts/) — one constant-threshold alert on the 605 move counter. Error count and span duration are the same alert, later. **604** stays free. Port **:8660**.
- [701-image-processing](70-model-demos/701-image-processing/), [702-text-origin](70-model-demos/702-text-origin/), [703-guess-the-animal](70-model-demos/703-guess-the-animal/) — plan these next to [704-terraform-codegen](70-model-demos/704-terraform-codegen/). Not a new decade.
- [25-prerequisite-tree](99-use-cases/25-prerequisite-tree/) — six flags: one grandparent, two parents, three children. The drawer tree is the lesson. Extends [105-prerequisite-flags](10-feature-management/105-prerequisite-flags/).
- [26-agent-adaptive-trigger](99-use-cases/26-agent-adaptive-trigger/) — Agent Management stand-in for [16-adaptive-triggers](99-use-cases/16-adaptive-triggers/). A metric switches the briefing to a safer model. Placeholder only.
- [27-archive-flag](99-use-cases/27-archive-flag/) — selected cell blinks while the flag is on, then stops when the flag is archived. The page steps through setup, run, and archive. Not a 10-series number.
- [playgrounds](20-agent-management/playgrounds/) — unnumbered. Sandbox Toby against Charlie on the existing stock-picker configs. Not a 70 app, and not **210**.
- [28-big-segment](99-use-cases/28-big-segment/) — server-side big segment backed by one DynamoDB table in us-east-1. Not [303-synced-segments](30-client-sdk/303-synced-segments/).
- [705-offline-evaluations](70-model-demos/705-offline-evaluations/) — dataset of Terraform briefs, two models, pass or fail per row. Not the 204 runtime judges.
- [29-rollout-notifications](99-use-cases/29-rollout-notifications/) — follow the short progressive rollout. Email, and Slack when the app is installed. Not a 10-series number. Guarded-rollout mail stays the regression path in 15 and 23.
- [30-pii](99-use-cases/30-pii/) — data-entry screen. Region is a public attribute, email is private and still targets, the child's name is never on the context. Searchable context, opaque key. Python **:8790**.
- [802-classification](80-release-autopilot/802-classification/) — **Calibrated twice** (December 8, 2026, lunch-privately #8–#11). Refactor, the plain greeting, and the low-overhead greeting were `not-suited` both times. The greeting checked for an absent flag (`time-of-day-greeting`) was `suggested` on the first run and `already gated` on the second. The reason is not known. Next: capture the second-run comment, then the monitor verdict table.
- [803-auto-flagging](80-release-autopilot/803-auto-flagging/) — `refine`, `replan`, `reject`, `revert`. 801 already showed `approve flag`.
- [804-release-plans](80-release-autopilot/804-release-plans/) — default flag release plan through REST or MCP (beta, no UI), then auto-releasing on. Default deploy signal can lag about an hour.
- [805-rollback-and-fix](80-release-autopilot/805-rollback-and-fix/) — guarded rollout, traffic generator, regression, rollback, then a fix. Reuses the ideas in [15-guarded-rollout](99-use-cases/15-guarded-rollout/).
- [806-cleanup](80-release-autopilot/806-cleanup/) — needs a critical environment, Vega's GitHub connection, and the add-on. Archival is a separate beta step.
- [807-capstone](80-release-autopilot/807-capstone/) — build last. Mirrors [20-capstone-1](20-agent-management/20-capstone-1/).
- [80-release-autopilot/monitor](80-release-autopilot/monitor/) — read-only timeline of the PR, checks, proposal, and flag, beside the 801 app. Port **:18000**. Unnumbered series companion. **Version 1 is built and covers 801.** Later examples add a panel each: release phases (804), guarded-rollout stage (805), cleanup PR (806).
- [901-base](90-security/901-base/), [902-mitigation](90-security/902-mitigation/), [903-zero-day](90-security/903-zero-day/) — **ResilienceBank** (`90-security/`, spec in [application.md](90-security/application.md)). Python only; no language variations. Build piecemeal: `901` built (Python stdlib/SQLite mock, `:8910`, no LD), `902` built and run against a live project (`:8920`: one `<service>-service-mode` flag per service, `bank-operations-enabled` prerequisite, `transfer-approval-limit`, `large-customers` segment, local safety floor), `903` stub (zero-day Release Autopilot remediation over `902`). Later for `902`: a guarded rollout for `XFER` with a real metric. Agent Management (`transaction-analysis-agent`) follows in Phase 2b.

## Cross-cutting

- **Rethink how the other examples introduce themselves.** Use the opening screen in [902-mitigation](90-security/902-mitigation/) as the inspiration (the page is shared with [901-base](90-security/901-base/)). It works because it is very clear, it includes the customer's name, and its colors are the ones the demo uses. It shows on first open and after Reset. Next: pick which examples would gain from one. Customer names stay in git-ignored files, as `90-security/bank.json` does.
- **Fresh 801 pass on the reworked baseline.** Done locally: the baseline has `static/` (hand-written CSS with Auto / Light / Dark theme, drawer with About, Steps, and a git-based Code tab), `deltas.py`, `ld_debug.py` (logs SDK startup, each flag's first evaluation with its reason, and flag changes; checked against a fake stream and a read-only real connection, not yet in a full PR run), a 35-test smoke test (4 skip without the SDK), a header that follows the flag with no reload (`live.js`), and status pulses with up and down sounds (`cue.js`, shared with the monitor), the `801-hello-app[python]` header banner, and a footer that shows the running branch and commit and says to restart after a pull (`gitinfo.py`), port **:18010**, and a regenerated `settings-page.patch` that applies cleanly. The flag key is read from the code (`scripts/flag_key.py`), not assumed. One run named the flag `enable-settings-page` and a later run `settings-page`. The docs and the script follow whatever the code uses. Still to check on Ubuntu: `flag` and `reset --delete-flag` against that key. The CLI uses bold and color labels in a terminal, with `NO_COLOR` to turn them off. The drawer has a left-edge splitter (drag, arrow keys, double-click to reset; width saved in the browser), and diff lines wrap. A headless Chrome screenshot of the app, framed by the monitor, looked right in light and dark. Not done: a look at the splitter and the Code tab in a browser, and `preflight` → `baseline` → `change` → `verify` → approve → merge → pull → run → `flag on`. That writes to GitHub and LaunchDarkly, so it waits for a go. The run also tests the guidance file, which is still unverified.
- **Check monitor v1 on a live run.** [monitor](80-release-autopilot/monitor/) is built: `python/` with `server.py`, `sources.py`, `timeline.py`, a drawer (Timeline, Changes, About, Steps), the 801 app in a frame, a 37-test suite, and the shared 801 stylesheet and theme toggle. Checked so far: the tests on Python 3.12 and 3.9; a read-only run against the real merged PR #4, which rebuilt the whole rail, the checks, the plan, and the diffs; and a headless Chrome screenshot in light and dark. Not yet seen: an open PR moving through the run, the flag card and the audit log with a valid access token (the token in the build shell was rejected, so only the error path ran live; the audit entry shape was read once through the LaunchDarkly MCP), the theme choice reaching the framed app (the code and syntax are checked, not a click), the Changes tab in a browser, and the debug text from `ld_debug.py` in the same run. Left out of v1: a drawer splitter, and the panels for 804 to 806.
- **Move the shared script logic.** `preflight`, `baseline`, `reset`, and `flag` in `prove-setup.sh` are the same for every example. 802 took a lighter route: `prove-setup.sh` now accepts `LAB_*` overrides and `classify.sh` wraps it. Revisit only if 803 needs more.

- **Reconcile the LaunchDarkly environment variable names.** The repo uses them inconsistently today. `project.md` defines `LD_SDK_KEY` (server-side SDK key), `LD_API_ACCESS_TOKEN` (REST examples), and `LD_ACCESS_TOKEN` (Terraform), plus `LD_PROJECT_KEY`, `LD_ENVIRONMENT_KEY`, and `LD_API_HOST`. [801-hello-app](80-release-autopilot/801-hello-app/) uses `LD_ACCESS_TOKEN` for its REST calls and falls back to `LD_API_ACCESS_TOKEN`. Pick one token name for REST and Terraform. Then update `project.md`, every example's README and scripts, and remove the fallback from `prove-setup.sh`.

## Don't do

| Idea | Why not |
|------|---------|
| **26-offline-evaluation** (Agent Management) | Name collides with SDK offline mode. The fixture / side-by-side prompt idea was declined. **Don't do.** |
| **Client offline mode** | Server fallbacks already live in [18-sdk-fallbacks](99-use-cases/18-sdk-fallbacks/). Client airplane-mode is a weak classroom demo. **Don't do.** It does not own a number. **307** is [307-client-evaluation-details](30-client-sdk/307-client-evaluation-details/). |
| **Online evals as their own series** | Dropped. Do not use **80** for it. **80** is [80-release-autopilot](80-release-autopilot/). Judges already link the product docs from [204-agent-judges](20-agent-management/204-agent-judges/). |

Do not create a folder for offline evaluation, client offline mode, or an online-evals series.

## Notes

- 10-series children are **101–109**. **106** is percentage rollout, not migration flags. Migration remains [99-use-cases/17-migration-flags](99-use-cases/17-migration-flags/). **108** is approvals. **109** is evaluation reasons. Included-targets segments are the unnumbered [segment-targeting](10-feature-management/segment-targeting/) folder. Web and console entrypoints for 101–107 use those numbers. Ports for 101–107 stay **8110–8170**. Letter suffixes stay unused. **20-agent-management** children are **201–209**, and the capstone is [20-capstone-1](20-agent-management/20-capstone-1/). **30-client-sdk** children are **301–309**. JavaScript, React, and Vue in **301–306** use those numbers, including an About tab. Stub READMEs use **307–309**. The portal still uses the old names. Ports stay **8310–8362**. **40-dont-do-this** children are **401** and **402**. **60-observability** children are **601**, **602**, **603**, **605**, and **606**. **604** stays free. Ports stay **8610**, **8620**, **8630**, **8650**, and **8660**. Other series stay two-digit until their own renumber (`501`–`599`, …). A fourth digit is not part of the scheme.
- 20-series **206** is [206-flags-vs-agent-management](20-agent-management/206-flags-vs-agent-management/). **207** is agent mode, **208** is context attributes, **209** is the team percentage rollout. [20-capstone-1](20-agent-management/20-capstone-1/) does not consume **207** and does not use the **209** lesson's ports. Capstone ports stay **:8290–:8293**. Web entrypoints for 201–206 and 20-capstone-1 use the new numbers in Python, Node, Java, and .NET. Portals use tab ids 201–206. Console entrypoints in this series still use the old names. The image / essay / animal apps stay **70-model-demos**.
- **70-model-demos** children are `701`–`704` inside that folder (`701`–`703` are stubs). `704-terraform-codegen` is Python **:8740**.
- **80-release-autopilot** is in use. Its first child, [801-hello-app](80-release-autopilot/801-hello-app/), is built: a Python web app on **:18010**, a settings-page patch, a README, and `scripts/prove-setup.sh`. Stubs exist for **802–807** (classification, auto-flagging, release plans, rollback and fix, cleanup, capstone); see "New stubs" above. The series shares one virtual environment at `80-release-autopilot/.venv`.
- Client bootstrap folder is `305-client-bootstrap`, not `bootstrapRender`.
- Track events: `login_completed` + `grid_move` only unless `cell_selected` is specified later.
