# Project Specification

This document defines the structure, conventions, and standards for **lunch-marcoly** — a collection of small, self-contained programming examples, each implemented across multiple languages.

For the reference grid navigator application behavior, see [00-reference-feature/application.md](00-reference-feature/application.md). For the browser-side twin, see [02-reference-client-code/application.md](02-reference-client-code/application.md). For the reference agent UI, see [01-reference-agent/application.md](01-reference-agent/application.md). For the mobile 2×2 tap navigator, see [50-mobile/501-reference/application.md](50-mobile/501-reference/application.md).

## Purpose

Each example demonstrates a specific concept, pattern, or technique using [LaunchDarkly](https://launchdarkly.com/docs/home). The same idea is implemented in several languages so they can be compared side by side. Examples are independent: they should run on their own without depending on other examples in the repository.

Not every example needs implementations in all languages — add language folders only where an implementation exists.

Supported languages and application types:

| Language | Directory | Application type | Package manager / build tool |
|----------|-----------|------------------|------------------------------|
| Python   | `python/` | Web application  | pyenv + pip (root `.venv`)   |
| Python   | `python-console/` | Console application | pyenv + pip (root `.venv`) |
| Node.js  | `node/`   | Web application  | nvm + npm                    |
| Node.js  | `node-console/` | Console application | nvm + npm              |
| Java     | `java/`   | Web application  | Maven (wrapper)              |
| Java     | `java-console/` | Console application | Maven (wrapper)         |
| .NET     | `dotnet/` | Web application  | dotnet CLI (SDK 10)          |
| C++      | `cpp/`    | Console application | Make                         |
| Go       | `go/`     | Console application | go modules                   |
| Rust     | `rust/`   | Console application | Cargo                     |
| JavaScript | `javascript/` | Browser application (static files) | nvm + npm (optional static server) |
| React Web | `react/` | Browser application (Vite + React Web SDK) | nvm + npm |
| Vue       | `vue/`   | Browser application (Vite + Vue SDK) | nvm + npm |
| Android  | `android/` | Mobile application (Kotlin / Compose) | Gradle Wrapper + Android SDK |
| iOS      | `ios/` | Mobile application (Swift / SwiftUI) | Xcode |
| React Native | `react-native/` | Mobile application (later) | nvm + Metro; not in 501 |

**Web applications** (`python/`, `node/`, `java/`, `dotnet/`) include a graphical component served in the browser. Each README should document how to start the local server and which URL to open.

**Browser applications** (`javascript/`, `react/`, `vue/`) put login and grid logic in the
page. A local process may serve the files; it must not evaluate the navigator on
the server. `javascript/` is the vanilla JS SDK. `react/` is the
[React Web SDK](https://launchdarkly.com/docs/sdk/client-side/react/react-web).
`vue/` is the [Vue SDK](https://launchdarkly.com/docs/sdk/client-side/vue).
Used by [02-reference-client-code](02-reference-client-code/) (`javascript/` only)
and [30-client-sdk](30-client-sdk/).

**Mobile applications** (`android/`, `ios/`, later `react-native/`) run on a
device or emulator. Evaluation (when present) uses a **mobile key**
(`LD_MOBILE_KEY`), not a server SDK key and not the browser client-side ID.
Used by [50-mobile](50-mobile/). Do not wrap the 00/02 WASD grid; 501 defines a
2×2 tap navigator.

**Console applications** (`python-console/`, `node-console/`, `java-console/`, `go/`, `cpp/`, `rust/`) run in the terminal with text-based input and output.

Every application includes an **About** page. It describes the one idea, the steps a person takes, and one official LaunchDarkly docs link. The usual place is a tab in the drawer that shows the application-related details. Console examples, and any example that has no drawer yet, put that same explanation in the example README. Details: [About tab](#about-tab).

Use the default language directory when adding a web implementation. Add the `-console` variant only when an example also needs a terminal-based version of the same concept in that language.

## Repository Layout

Examples are the primary organizational unit. Language folders live inside each example.

```
lunch-marcoly/
├── README.md
├── project.md
├── requirements.txt           # Python dependencies (repository-wide)
├── .python-version            # Python version for pyenv (repository-wide)
├── .nvmrc                     # Node.js version for nvm (repository-wide)
├── .venv/                     # Python virtual environment (local, not committed)
├── 00-reference-feature/              # Reference grid navigator — no LaunchDarkly
│   ├── README.md
│   ├── application.md         # Grid navigator behavior spec (00-reference-feature only)
│   ├── python/
│   ├── python-console/
│   ├── node/
│   ├── node-console/
│   ├── java/
│   ├── java-console/
│   ├── cpp/                   # Makefile → ./00-reference-feature
│   ├── go/
│   └── rust/
├── 01-reference-agent/             # Reference agent UI — web + console (config/env LLM)
│   ├── README.md
│   ├── application.md         # Agent UI behavior spec
│   ├── python/ · node/ · java/ · dotnet/   # Web apps
│   ├── python-console/ · node-console/ · java-console/
│   └── go/ · rust/ · cpp/     # Console-only languages
├── 02-reference-client-code/       # Browser grid navigator — no LaunchDarkly
│   ├── README.md
│   ├── application.md         # Same navigator; logic runs in the page
│   └── javascript/            # Static files + optional Node file server :8020
├── 10-feature-management/             # Feature-flag series (shared portal)
│   ├── README.md
│   ├── portal/                  # Series shell: Python :8100 · Node :8101 · Java :8102 · .NET :8103
│   ├── 101-flag-enablement/      # Boolean flags, contexts, private hostOs
│   │   ├── README.md · application.md · rest/ · terraform/
│   │   └── <language[-console]>/
│   ├── 102-flag-variations/      # String, number, JSON, anonymous context
│   │   ├── README.md · application.md · rest/ · terraform/
│   │   └── <language[-console]>/
│   ├── 103-flag-targeting-rules/ # Rules on public team context
│   ├── 104-multi-context-targeting/ # User + organization multi-context
│   ├── 105-prerequisite-flags/   # Flag prerequisites
│   ├── 106-percentage-rollout/   # Web :8160–:8163 + consoles; static %, sticky key
│   ├── 107-scheduled-changes/    # Web :8170–:8173 + consoles; scheduled turn-on
│   ├── 108-flag-approvals/       # Web :8180–:8183 + Python console; approval to enable move count
│   ├── 109-evaluation-reasons/   # Stub: four evaluation reason kinds
│   └── segment-targeting/       # Stub: included targets; still unnumbered
├── 20-agent-management/             # Agent Management series (shared setup README)
│   ├── README.md                # Ollama, AWS SSO, LD env — landing page
│   ├── portal/                  # Series shell: Python :8200 · Node :8201 · Java :8202 · .NET :8203
│   ├── stories/                 # Shared Yahoo headlines cache (all examples)
│   ├── 20-capstone-1/             # Python :8290 · Node :8291 · Java :8292 · .NET :8293; not in the portal
│   │   └── README.md · application.md · node/ · rest/
│   ├── 201-agent-completion-config/  # Completion config: model + system/user prompts
│   │   ├── README.md · application.md · rest/
│   │   └── python/ · node/ · java/ · dotnet/ · python-console/ · go/
│   ├── 202-config-outside-code/      # Tracked completion + feedback
│   │   ├── README.md · application.md · rest/
│   │   └── python/ · node/ · java/ · dotnet/ · go/
│   ├── 203-agent-tools/              # Library tools + tool loop
│   │   ├── README.md · application.md · rest/
│   │   └── python/ · node/ · java/ · dotnet/ · go/
│   ├── 204-agent-judges/             # Judges runtime gate + rewrite
│   │   ├── README.md · application.md · rest/
│   │   └── python/ · node/ · java/ · dotnet/ · go/  # Web :8240–:8243; Go console
│   ├── 205-agent-graph/              # Agent graph: assess → specialist → finalize
│   │   ├── README.md · application.md · rest/
│   │   └── python/ · node/ · java/ · dotnet/  # Web :8250–:8253
│   ├── 206-flags-vs-agent-management/   # Python :8260 · Node :8261 · Java :8262 · .NET :8263
│   │   └── README.md · application.md   # Web only
│   ├── 207-agent-mode/           # Stub: agent mode only; not the capstone
│   ├── 208-context-attributes/   # Stub: region + audience select a variation
│   └── 209-team-rollout/         # Stub: sticky % rollout bucketed by team
├── 30-client-sdk/               # Browser client-side SDK (client-side ID)
│   ├── README.md
│   ├── portal/                  # Series shell: JS :8300 · React :8301 · Vue :8302
│   ├── 301-client-evaluation/    # initialize · variation · change:  :8310 JS · :8311 React · :8312 Vue
│   │   ├── README.md · application.md · rest/ · terraform/
│   │   └── javascript/ · react/ · vue/
│   ├── 302-client-identify/      # identify() context switch  :8320 JS · :8321 React · :8322 Vue
│   │   ├── README.md · application.md · rest/ · terraform/
│   │   └── javascript/ · react/ · vue/
│   ├── 303-synced-segments/      # synced/big segment badge  :8330 JS · :8331 React · :8332 Vue
│   │   ├── README.md · application.md · rest/ · terraform/
│   │   └── javascript/ · react/ · vue/
│   ├── 304-synced-segments-twilio/  # Twilio Segment Audiences  :8340 JS · :8341 React · :8342 Vue
│   │   ├── README.md · application.md · rest/ · terraform/
│   │   └── javascript/ · react/ · vue/
│   ├── 305-client-bootstrap/     # bootstrap first paint  :8350 JS · :8351 React · :8352 Vue
│   ├── 306-client-track-events/  # track() login_completed + grid_move  :8360 JS · :8361 React · :8362 Vue
│   ├── 307-client-evaluation-details/  # Stub: variationDetail vs variation
│   ├── 308-client-secure-mode/   # Stub: secure-mode hash
│   └── 309-client-context-cache/ # Stub: local storage cache, not bootstrap
├── 40-dont-do-this/             # Anti-patterns (do not ship)
│   ├── README.md
│   ├── 401-no-sdk-singleton/    # Stub: new LDClient per evaluation
│   └── 402-local-if-no-sdk/     # Stub: local if / no variation()
├── 50-mobile/                   # Mobile SDK series (2×2 tap navigator)
│   ├── README.md                # Mobile key, simulators, no Agent Management
│   ├── 501-reference/            # No LaunchDarkly — android/ · ios/
│   ├── 502-mobile-evaluation/    # Mobile SDK init / variation / listeners
│   ├── 503-mobile-experiment/    # One Android+iOS experiment; platform analysis
│   ├── 504-platform-rollout/     # Android first, then iOS; one targeting rule
│   ├── 505-automatic-environment-attributes/  # Stub: SDK-supplied attributes
│   └── 506-mobile-multi-environment/          # Stub: two mobile keys
├── 60-observability/            # Server-side observability series
│   ├── 601-reference/            # Python-owned navigator API; no LaunchDarkly :8610
│   ├── 602-server-traces/        # ObservabilityPlugin + move spans :8620
│   ├── 603-server-errors/        # Stub: one error, also a log line; 604 stays free
│   ├── 605-server-metrics/       # Stub: one custom metric
│   └── 606-observability-alerts/ # Stub: constant threshold on the 605 counter
├── 70-model-demos/              # Model apps; children 701–705 inside the folder
│   ├── README.md                # Series index
│   ├── 701-image-processing/     # Stub: four cat photos
│   ├── 702-text-origin/          # Stub: human vs AI essay
│   ├── 703-guess-the-animal/     # Stub: yes/no until the model names it
│   └── 704-terraform-codegen/    # Two models, one Terraform file; Python :8740
├── 80-release-autopilot/        # Release Autopilot against your own private GitHub repo
│   ├── monitor/                  # Built (v1, covers 801): read-only timeline of PR, checks, flag; python/ :18000
│   ├── 801-hello-app/            # Login/hello/logout app, settings-page PR, flag proof
│   ├── 802-classification/       # Calibrated twice: see its README
│   ├── 803-auto-flagging/        # Stub
│   ├── 804-release-plans/        # Stub
│   ├── 805-rollback-and-fix/     # Stub
│   ├── 806-cleanup/              # Stub
│   └── 807-capstone/             # Stub
├── 90-security/                 # ResilienceBank cyber-resilience series (901–903, stubs)
│   ├── README.md · application.md
│   ├── 901-base/                 # Built (Python :8910): mock bank, no LaunchDarkly
│   ├── 902-mitigation/           # Stub: operating modes, segments, safety floor; Python :8920
│   └── 903-zero-day/             # Stub: Release Autopilot remediation over 902
├── 99-use-cases/              # Focused LaunchDarkly use-case examples
│   ├── README.md
│   ├── 01-abcd-test/          # A-B-C-D test on navigation count label
│   ├── 02-segments-by-name/   # Segment targeting from username context
│   ├── 11-create-eval-flag/   # Create and evaluate a single highlight flag
│   ├── 14-progressive-rollout/ # Time-based percentage ramp
│   ├── 15-guarded-rollout/    # Percentage ramp with regression guardrails
│   ├── 16-adaptive-triggers/  # Metric threshold switches flag variation
│   ├── 17-migration-flags/    # Stub: migration flag dual-store cutover
│   ├── 18-sdk-fallbacks/      # SDK defaults vs last-known (web apps)
│   ├── 19-terraform-sentinel/ # Sentinel policies for Terraform flags (no SDK)
│   └── 20-multi-arm-bandit/   # Stub: bandit on the grid; not 503-mobile-experiment
├── 01-hello-world/
│   ├── README.md
│   ├── rest/
│   ├── terraform/
│   ├── python/
│   ├── python-console/
│   └── rust/
└── <NN-example-name>/
    ├── README.md
    ├── rest/
    ├── terraform/
    └── <language[-console]>/
```

## Naming Conventions

### Example directories (top level)

- Prefix with a **two-digit number**: `00-reference-feature`, `01-hello-world`, `02-binary-search`
- Follow the number with a **kebab-case** name describing the concept
- Use the next available number when adding a new example (`03`, `04`, …)
- Decade series keep that two-digit folder (`10`, `20`, `30`, …). **10-feature-management** children are **101–109**. **20-agent-management** children are **201–209**, and the capstone folder is `20-capstone-1`. **30-client-sdk** children are **301–309**. **40-dont-do-this** children are **401** and **402**. **60-observability** children are **601**, **602**, **603**, and **605**. **604** stays free. Other series still use two-digit children (such as `99-use-cases`) until that series is renumbered the same way (`501`–`599`). Letter suffixes (`1a`, `1b`) stay unused. A fourth digit is not part of the scheme. The exception is **80-release-autopilot**, which uses five-digit ports: **18000** for the monitor, and **18010 / 18011 / 18013 / 18014** for the 801 baseline app, by language (last digit: 0 Python, 1 Node, 3 Java, 4 .NET). Inside a renumbered series, the first language pass uses the new number. Other language entrypoints keep their previous filenames until that platform is updated. JavaScript, React, and Vue in **301–306** use the new numbers, including an About tab. The client-SDK portal still uses the old names. Listen ports for 101–107 stay **8110–8170**. Agent Management ports stay **8210–8260**, with the capstone on **8290–8293**. Client SDK ports stay **8310–8362**.
- `70-model-demos` children are `701`–`709` (three-digit, renumbered). `99-use-cases` still counts children inside the folder (`01`, `02`, …). Neither consumes `71`–`79` or the next decade.
- `00-reference-feature` is reserved for the reference grid navigator app and repository conventions. It does **not** include LaunchDarkly integration.
- `02-reference-client-code` is the same navigator **in the browser** (client JavaScript). It does **not** include LaunchDarkly. Later client-SDK examples (series **30**) build on this shape.
- `01-reference-agent` is the baseline news → prompt → LLM agent UI (config/env and a prompt file only).
- `20-agent-management` groups LaunchDarkly **Agent Management** examples; shared LLM/AWS/LD setup lives in its README.
- `20-capstone-1` (under `20-agent-management/`) sits outside **201–209**. Python **8290**, Node **8291**, Java **8292**, and .NET **8293** are built and are not portal tabs. It composes `201`–`205`: assess → specialist → finalize, with Pig Latin, ROT13, and a joke tagline forced after the draft and before finalize. Judges and feedback stay on the draft. Those lessons stay as they are. Later `207`, `208`, and `209` keep their own numbers and do not roll into this app. English and Spanish belong here. Java uses `jsonValueVariationDetail` because there is no Java AI SDK.
- `201-agent-completion-config` (under `20-agent-management/`) adds a **completion config**: runtime **model**, **system prompt**, and **user prompt** on the agent shape from `01`.
- `202-config-outside-code` adds **tracked completion** (`TrackMetricsOf` / feedback) on that same config shape.
- `203-agent-tools` adds **Library tools**, a tool loop, and `TrackToolCall`.
- `204-agent-judges` adds **custom Judges** as a runtime quality gate (draft → scores → one Charlie rewrite).
- `205-agent-graph` (under `20-agent-management/`) adds an **agent graph** (assess → specialist → finalize; Python **8250** · Node **8251** · Java **8252** · .NET **8253**).
- `206-flags-vs-agent-management` (under `20-agent-management/`) compares an Agent Management completion config, four feature flags, and one JSON flag. Python **:8260**, Node **:8261**, Java **:8262**, .NET **:8263**. Series portal tab **Flag compare**. The screen shows Toby. A failed guardrail on Agent Management can run `reduce-briefing-uncertainty`. `201` keeps `equity-briefing-completion`.
- `207-agent-mode` is a stub. Agent mode only, one instructions value, no graph, tools, or judges. It does not roll into `20-capstone-1`. Intended ports **:8270–:8273**.
- `208-context-attributes` is a stub. North America or South America, plus an audience, select an Agent Management variation. The page shows the context it built. This is not `{{ }}` prompt substitution. Intended ports **:8280–:8283**.
- `209-team-rollout` is a stub. A fixed percentage rollout buckets by the public `team` attribute, so everyone on that team shares one variation. Not `16`'s username bucket and not `14-progressive-rollout`. Do not use ports **:8290–:8293**.
- Agent Management **web** ports: Python / Node / Java / .NET. **Go** is console-only under this series (raw-terminal TUI).
- `10-feature-management` groups grid-navigator **feature flag** examples; shared portal lives in its `portal/`.
- `101-flag-enablement` (under `10-feature-management/`) demonstrates feature flag naming, provisioning, and boolean enablement.
- `102-flag-variations` (under `10-feature-management/`) demonstrates string, number, JSON, and anonymous-context flag variation types.
- `103-flag-targeting-rules` demonstrates targeting rules on a public `team` context attribute.
- `104-multi-context-targeting` demonstrates one evaluation containing separate `user` and `organization` contexts.
- `105-prerequisite-flags` demonstrates a child flag that evaluates only when the parent serves `green`.
- `106-percentage-rollout` (under `10-feature-management/`) demonstrates a **static** percentage rollout with sticky context-key assignment (not progressive); Python / Node / Java / .NET web, consoles (Python / Node / Java / Go / Rust / C++), plus REST/Terraform.
- `107-scheduled-changes` (under `10-feature-management/`) demonstrates a replaceable scheduled `turnFlagOn` change with an elapsed timer (Python / Node / Java / .NET web **:8170–:8173**, consoles Python / Node / Java / Go / Rust / C++, REST/Terraform).
- `108-flag-approvals` (under `10-feature-management/`) is the web app on **:8180–:8183** (Python, Node, Java, .NET) plus a Python console. An approval request turns `show-navigation-move-count-approval` on. Approve it in LaunchDarkly, then apply it. Not in the portal.
- `109-evaluation-reasons` (under `10-feature-management/`) is a stub. The screen shows `PREREQUISITE_FAILED`, `RULE_MATCH`, `FALLTHROUGH`, and `ERROR`. Intended ports **:8190–:8193**.
- `segment-targeting` (under `10-feature-management/`) is an unnumbered stub. One included-targets segment on the server SDK, read before `303-synced-segments`. **18** and **19** fill the decade, so this folder does not take **20**.
- `30-client-sdk` groups **browser** client-side SDK examples (client-side ID, not `LD_SDK_KEY`); series portals live in its `portal/` (JavaScript **:8300** · React **:8301** · Vue **:8302**). The portal still launches the old `31-…` through `36-…` paths.
- `301-client-evaluation` (under `30-client-sdk/`) demonstrates initialize, client-side availability, variation, and `change:` (JavaScript **:8310**, React Web **:8311**, Vue **:8312**). Each has an Evaluation tab and an About tab. The JavaScript entrypoint is `301-client-evaluation.js`.
- `302-client-identify` (under `30-client-sdk/`) demonstrates `identify()` (switch user without reload; JavaScript **:8320**, React Web **:8321**, Vue **:8322**).
- `303-synced-segments` (under `30-client-sdk/`) demonstrates a boolean flag targeted by a synced/big-style segment (inner-circle badge; JavaScript **:8330**, React Web **:8331**, Vue **:8332**).
- `304-synced-segments-twilio` (under `30-client-sdk/`) demonstrates the same badge with membership from **Twilio Segment** Analytics.js + LaunchDarkly Audiences sync (JavaScript **:8340**, React Web **:8341**, Vue **:8342**).
- `305-client-bootstrap` (under `30-client-sdk/`) demonstrates bootstrapping client-side flag values so the grid paints before `ready` (JavaScript **:8350**, React Web **:8351**, Vue **:8352**).
- `306-client-track-events` (under `30-client-sdk/`) demonstrates client SDK `track()` for `login_completed` and `grid_move` (JavaScript **:8360**, React Web **:8361**, Vue **:8362**).
- `307-client-evaluation-details` is a stub. The browser shows `variationDetail()` next to `variation()`. Client offline mode does not own this number.
- `308-client-secure-mode` is a stub. The server signs the context hash used by the browser SDK.
- `309-client-context-cache` is a stub. The UI calls out the SDK local-storage cache. It is not `305-client-bootstrap`.
- `40-dont-do-this` groups **anti-pattern** examples (loud do-not-ship). Children are **401** and **402**.
- `401-no-sdk-singleton` (under `40-dont-do-this/`) will demonstrate a new server SDK client per evaluation instead of one process-wide client.
- `402-local-if-no-sdk` (under `40-dont-do-this/`) will demonstrate a local `if` / hardcoded boolean instead of `variation()` — flipping the dashboard flag does nothing.
- `50-mobile` groups **mobile** client-side SDK examples (mobile key, not `LD_SDK_KEY` and not `LD_CLIENT_SIDE_ID`). Children start at **501**. There is no HTTP portal. Agent Management is out of scope.
- `501-reference` (under `50-mobile/`) is the 2×2 tap navigator baseline. It does **not** include LaunchDarkly. Android (`android/`) and iOS (`ios/`) ship first; `react-native/` comes later.
- `502-mobile-evaluation` (under `50-mobile/`) adds the Android / iOS mobile SDKs (`LD_MOBILE_KEY`), dedicated flag keys, variation, and flag listeners. Do not reuse 31’s browser flag keys.
- `503-mobile-experiment` (under `50-mobile/`) runs one boolean control/treatment experiment across Android and iOS. `platform` and `app-version` are context attributes for result analysis, never application-side assignment logic. The optional synthetic simulator uses a server SDK key only on the host.
- `504-platform-rollout` (under `50-mobile/`) turns one boolean release on for `platform=android`, then a REST script adds `ios` to that clause. Counts come from `mobile_platform_rollout_move`, not from an experiment.
- `505-automatic-environment-attributes` is a stub. The 2×2 navigator lists environment attributes the mobile SDK attached.
- `506-mobile-multi-environment` is a stub. Two mobile keys, two environments, and the screen names which one served the flag.
- `60-observability` groups **server-side observability** examples. Children are **601**, **602**, **603**, **605**, and **606**. **604** stays free; Python ships first.
- `601-reference` (under `60-observability/`) moves the 00 web navigator state into Python APIs without LaunchDarkly (**:8610**).
- `602-server-traces` adds the Python `ObservabilityPlugin` and manual spans for successful login (`grid.login` with username) and successful moves (`grid.move`) (**:8620**). It evaluates no flags. It does not send errors, logs, or custom metrics.
- `603-server-errors` is a stub. One deliberate error shows up as an Observability error and a log line. **604** stays free.
- `605-server-metrics` is a stub. One custom metric. It does not replace the spans in `602`.
- `606-observability-alerts` is a stub. One constant-threshold Observability alert on the 605 move counter. Error count and span duration use the same alert type later. **:8660** when built.
- `70-model-demos` groups model apps (image check, text origin, guess the animal, and a Terraform code-generator comparison). The series owns global **70**. Children are `01`, `02`, `03`, … inside the folder and may pass ten. `701-image-processing`, `702-text-origin`, and `703-guess-the-animal` are stub READMEs. `704-terraform-codegen` is the Python web app on **:8740**: two local models, one Terraform file, `terraform validate`, no apply. These apps may use an AI Config, a judge, or a tool. They are not the equity briefing and not the grid.
- `80-release-autopilot` groups Release Autopilot examples. They run against a private GitHub repo that the reader owns, not against this repo. `801-hello-app` is a Python web app, a settings-page patch, and `scripts/prove-setup.sh`. `802`–`807` are stub READMEs. The series shares one virtual environment at `80-release-autopilot/.venv`.
- `99-use-cases` holds focused LaunchDarkly patterns built on the reference app (e.g. A-B-C-D tests, segment targeting, progressive/guarded rollouts, adaptive triggers, SDK fallbacks, and a migration-flags stub).
- `19-terraform-sentinel` (under `99-use-cases/`) is Sentinel policy for Terraform-managed flags (`temporary`, `sunset` custom property). Pass and fail fixtures only — no grid app and no SDK.
- `20-multi-arm-bandit` (under `99-use-cases/`) is a stub. A multi-armed bandit on the grid navigator: a metric shifts traffic toward the winning variation. `01-abcd-test` keeps a fixed split. `503-mobile-experiment` stays in `50-mobile`.
- `21-tenant-datacenters` (under `99-use-cases/`) is a Python web lab on **:8080**. Five datacenters hold 502 generated tenants. Each presence evaluates `tenant-border-palette` and `tenant-box-fill`. Version starts at 0.
- `22-api-progressive-rollout` (under `99-use-cases/`) starts a progressive environment release with the beta API. Flag `api-progressive-grid-highlight`, five steps from 10% to 100%. Web: Python **:8780**, Node **:8781**, Java **:8782**, .NET **:8783**. Consoles re-evaluate that flag in Python, Node, Java, Go, Rust, and C++. Example 14 keeps the UI rollout.
- `23-api-guarded-rollout` (under `99-use-cases/`) starts a guarded environment release with the same beta API. Flag `api-guarded-grid-highlight`, stages 10% and 20% for 2 minutes, then 30% and 50% for 1 minute. Metrics are example 15's latency, error rate, and movement. The latency slider is the violation. Web: Python **:8784**, Node **:8785**, Java **:8786**, .NET **:8787**. Consoles re-evaluate that flag in Python, Node, Java, Go, Rust, and C++.
- `24-multitenant-datacenter` (under `99-use-cases/`) is a Python presentation on **:8788**. Six datacenters named after AWS regions run shared replicas named for the region (`usw1-1`, `use1-1`), and `us-east-1` also runs `use1-3`. A stand-in set of named customers is ENZO, ACME, BIGCO, DREX, HUDSON, RHEIN, and KOPI. Large customers have one replica. ENZO in us-west-1 keeps two. Each replica has S, M, and L rows. A rolling deployment walks one datacenter at a time, 1 second between replicas. The customer panel waits for both the roll and the flag. Flag controls are stubs. `eu-central-1` and `eu-west-1` keep data sharing and marketing off.
- `25-prerequisite-tree` (under `99-use-cases/`) is a stub. Six prerequisite flags: one grandparent, two parents, and three children (one under the first parent, two under the second). The drawer tree is what changes when a flag toggles. It extends `105-prerequisite-flags`, which stops at one parent and two children.
- `26-agent-adaptive-trigger` (under `99-use-cases/`) is a stub. It imitates `16-adaptive-triggers` for Agent Management: a metric sends the briefing back to a safer model. The README lists candidate metrics and the open question of whether the trigger sits on a flag or on the config.
- `27-archive-flag` (under `99-use-cases/`) is a stub. A temporary flag makes the selected cell blink. Archiving the flag stops the blink, because evaluation falls back to the SDK default. The page steps through setup, run, and archive. It is not a `10-feature-management` number. `101`–`109` are already taken.
- `28-big-segment` (under `99-use-cases/`) is a stub. A server-side big segment stores membership in one DynamoDB table in us-east-1. The SDK reads that store during evaluation. `303-synced-segments` stays the browser version and does not use the table.
- `29-rollout-notifications` (under `99-use-cases/`) is a stub. Follow the short progressive rollout from `22-api-progressive-rollout`. A targeting change emails the follower, and also notifies in Slack when the Slack app is installed. It is not a `10-feature-management` number. Guarded-rollout notifications stay the regression and rollback path in `15` and `23`.
- `30-pii` (under `99-use-cases/`) is a stub. A Python data-entry page on **:8790** builds a searchable context with an opaque key. `region` is public and selects a string variation for `us-east-1`, `us-west-1`, or `eu-central-1`. `email` is a private attribute and still targets a staff-badge flag. The child's name is never placed on the context. Anonymous contexts stay out of this lesson. `101` and `102` keep the private `hostOs` emoji.
- `playgrounds` (under `20-agent-management/`) is an unnumbered stub. It runs the existing 201–206 stock-picker configs in the Agent Management playground. It does not take **210**. `705-offline-evaluations` is the dataset version, on a different product.
- `705-offline-evaluations` (under `70-model-demos/`) is a stub. A short dataset of Terraform briefs runs through two models. Each row passes or fails. Online judges on the equity briefing stay in `204-agent-judges`.
- Be descriptive and concise: prefer `rate-limiter` over `rl`
- Name after the concept being demonstrated, not a language or author

### Language directories (inside an example)

- Use the fixed directory names from the table above
- Web implementations: `python/`, `node/`, `java/`, `dotnet/`
- Browser implementations: `javascript/` (vanilla JS SDK), `react/` (React Web SDK), `vue/` (Vue SDK)
- Mobile implementations: `android/` (Kotlin), `ios/` (Swift), `react-native/` (later)
- Console implementations: `python-console/`, `node-console/`, `java-console/`, `go/`, `cpp/`, `rust/`
- Only create a language folder when that implementation exists
- Do not nest `-console` folders inside their web counterparts — each is a sibling directory at the example root

### Source files

Follow the idiomatic naming style of each language:

| Language | Directory | File naming              | Example              |
|----------|-----------|--------------------------|----------------------|
| Python   | `python/`, `python-console/` | `{example-name}.py` | `00-reference-feature.py` |
| Node.js  | `node/`, `node-console/` | `{example-name}.js` | `00-reference-feature.js` |
| JavaScript | `javascript/` | `{example-name}.js` (static server) + `index.html` | `02-reference-client-code.js` |
| React Web | `react/` | Vite `index.html` + `src/` | `301-client-evaluation/react` |
| Vue       | `vue/`   | Vite `index.html` + `src/` | `301-client-evaluation/vue` |
| Java     | `java/`, `java-console/` | PascalCase (classes) | `WebServer.java` |
| .NET     | `dotnet/` | `{example-name}.csproj` + PascalCase classes | `01-reference-agent.csproj`, `Program.cs`, `AgentCore.cs` |
| C++      | `cpp/`    | `main.cpp` + Makefile | binary `00-reference-feature` |
| Go       | `go/`     | `main.go` | binary `00-reference-feature` |
| Rust     | `rust/`   | `src/main.rs` | binary `00-reference-feature` |
| Android  | `android/` | Gradle `app/` (Kotlin / Compose) | `501-reference` APK / Studio run |
| iOS      | `ios/`    | Xcode app (`*.xcodeproj`) | `501-reference` on Simulator |
| React Native | `react-native/` | *(later)* | — |

The **runnable artifact name** matches the **example directory name** (e.g. `00-reference-feature`, `01-hello-world`). Language READMEs document the exact build and run commands for that folder.

### README files

Every example directory **must** include a top-level `README.md` with:

1. **What this demonstrates** — the concept in one or two paragraphs
2. **Prerequisites** — LaunchDarkly account, provisioning steps, shared env vars
3. **Language implementations** — table linking to each language directory with application type and status
4. **Further reading** — links to LaunchDarkly docs and related examples

Each language subdirectory **must** include its own `README.md` with:

1. **Prerequisites** — language version, tools, dependencies (see [Requirements](#language-and-tooling))
2. **Environment variables** — which `LD_*` variables the implementation needs
3. **Build** — exact commands to compile or prepare the application in that folder (see [Building and running](#building-and-running))
4. **Run** — exact command to start the application, citing the executable or script name (e.g. `./00-reference-feature`, `python3 00-reference-feature.py`)
5. **What to expect** — output or behavior description (terminal output for console apps; UI behavior and URL for web apps)

Each `rest/` and `terraform/` folder **must** include a `README.md` with:

1. **Prerequisites** — tools (`curl`, Terraform, etc.)
2. **Environment variables** — required `LD_*` variables for that approach
3. **How to run** — exact commands to create or update LaunchDarkly resources
4. **What to expect** — resources created and how to verify them

## Example Structure

A minimal example with one web implementation:

```
01-hello-world/
├── README.md                 # Concept overview
├── rest/                     # Provisioning via REST API
│   └── README.md
├── terraform/                # Provisioning via Terraform
│   └── README.md
└── python/                   # Web application
    ├── README.md
    └── 00-reference-feature.py
```

A fuller example with web, console, and native implementations:

```
01-hello-world/
├── README.md
├── rest/
│   └── README.md
├── terraform/
│   ├── README.md
│   └── main.tf
├── python/                   # Web application
│   ├── README.md
│   └── 00-reference-feature.py
├── python-console/           # Console alternative
│   ├── README.md
│   └── 00-reference-feature.py
├── node/
│   ├── README.md
│   ├── package.json
│   └── 00-reference-feature.js
└── rust/                     # Console application
    ├── README.md
    ├── Cargo.toml
    └── src/main.rs
```

Larger examples may add tests, config files, or sub-packages as appropriate for the language, but keep the scope small and focused.

### About tab

Every application includes an **About** page. It describes the one idea, the steps a person takes, and one official LaunchDarkly docs link.

The usual place is a tab in the drawer that shows the application-related details:

- The header reads **LaunchDarkly · lab**.
- Underline tabs sit directly under that header. One tab is the working surface. **About** is the other.
- The grid, or the example's main view, stays visible while the tabs change.
- The working tab already shows the context that was sent and the result that came back. About does not add a second context window.

Console examples, and any example that has no drawer yet, put that same explanation in the example README.

### Dependency files

Repository-wide and per-language dependency conventions:

| Scope | File | Purpose |
|-------|------|---------|
| Repository root | `requirements.txt` | **All** Python dependencies for every example |
| Repository root | `.python-version` | Python version pin for [pyenv](https://github.com/pyenv/pyenv) (3.12+) |
| Repository root | `.venv/` | Shared Python virtual environment (create locally; not committed) |
| Repository root | `.nvmrc` | Node.js version pin for [nvm](https://github.com/nvm-sh/nvm) |
| Node.js | `node/`, `node-console/` → `package.json` | Per-folder Node metadata and scripts |
| JavaScript | `javascript/` → `package.json` | Optional static file server; the app is `index.html` + client JS |
| React Web | `react/` → `package.json` | Vite app; `@launchdarkly/react-sdk`; lab API in `vite.config.js` |
| Vue       | `vue/` → `package.json` | Vite app; `launchdarkly-vue-client-sdk`; lab API in `vite.config.js` |
| Android  | `android/` → Gradle Wrapper | `./gradlew`; Jetpack Compose; later `launchdarkly-android-client-sdk` |
| iOS      | `ios/` → Xcode project | SwiftUI; later Swift Package `ios-client-sdk` |
| React Native | `react-native/` | Reserved; add after native twins exist |
| Java | `java/`, `java-console/` → `pom.xml` | Maven build; use `./mvnw` (Maven Wrapper) |
| Java | `mvnw`, `.mvn/wrapper/` | Maven Wrapper — preferred over a system `mvn` install |
| .NET | `dotnet/` → `{example-name}.csproj` | Per-folder .NET project file; use `dotnet restore` / `dotnet build` |
| C++ | `cpp/` → `Makefile` | Must provide `all` and `clean` targets |
| Go | `go/` → `go.mod` | Go modules |
| Rust | `rust/` → `Cargo.toml` | Cargo; binary name matches example directory |

Do not commit lock files (`package-lock.json`, `Cargo.lock`, etc.) unless an implementation specifically requires reproducible builds.

## Building and running

Every implementation **builds locally** inside its language folder. The root [README.md](README.md) describes one-time setup; each language README lists the exact **build** and **run** commands for that folder.

### Artifact naming

The runnable artifact uses the **example directory name**:

| Example folder | Python script | Node script | C++ / Go binary | Rust binary | Java JAR | .NET project |
|----------------|---------------|-------------|-----------------|-------------|----------|--------------|
| `00-reference-feature` | `00-reference-feature.py` | `00-reference-feature.js` | `./00-reference-feature` | `./target/release/00-reference-feature` | `target/00-reference-feature.jar` | `00-reference-feature.csproj` |
| `01-hello-world` | `01-hello-world.py` | `01-hello-world.js` | `./01-hello-world` | `./target/release/01-hello-world` | `target/01-hello-world.jar` | `01-hello-world.csproj` |

Java **console** folders may use a `-console` JAR suffix when the web twin already owns `{example}.jar` (e.g. `01-reference-agent/java-console` → `target/01-reference-agent-console.jar`). Language READMEs document the exact name.

### Python

- **Version:** Python **3.12+** required. Use [pyenv](https://github.com/pyenv/pyenv) when the system interpreter is older.
- **Version pin:** [`.python-version`](.python-version) at the repository root (read by pyenv).
- **Dependencies:** single [requirements.txt](requirements.txt) at the repository root.
- **Virtual environment:** one shared `.venv/` at the repository root.

```bash
# Once, from the repository root
pyenv install 3.12              # if needed
python --version                # expect 3.12.x
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

- **Build:** no separate compile step (interpreted).
- **Run:** from the language folder, with pyenv and the virtual environment active:

```bash
python 00-reference-feature.py
```

Language READMEs cite the exact script name.

### Node.js

- **Version management:** use [nvm](https://github.com/nvm-sh/nvm). The repository root [`.nvmrc`](.nvmrc) pins the Node major version (20 LTS). From the repository root:

```bash
nvm install
nvm use
```

Run `nvm use` in each new shell before building or running Node examples.

- **Dependencies:** `package.json` in each `node/` or `node-console/` folder.
- **Build:** install dependencies when the folder declares them:

```bash
npm install
```

- **Run:**

```bash
node 00-reference-feature.js
# or
npm start
```

### JavaScript (browser)

Used by [02-reference-client-code](02-reference-client-code/). Same Node version pin as above. The runnable artifact is a static file server; **grid behavior is in the page**.

- **Dependencies:** optional `package.json` in `javascript/` (no SDK packages for 02).
- **Run:** from the language folder:

```bash
node 02-reference-client-code.js
```

Default URL: [http://127.0.0.1:8020/](http://127.0.0.1:8020/). `PORT` overrides the listen port.

### React Web (browser)

Used by [301-client-evaluation](30-client-sdk/301-client-evaluation/react/),
[302-client-identify](30-client-sdk/302-client-identify/react/),
[303-synced-segments](30-client-sdk/303-synced-segments/react/), and
[304-synced-segments-twilio](30-client-sdk/304-synced-segments-twilio/react/). Same Node version pin. The app is a Vite + React SPA; **flag evaluation is in the page** via the [React Web SDK](https://launchdarkly.com/docs/sdk/client-side/react/react-web).

- **Dependencies:** `package.json` in `react/` (`@launchdarkly/react-sdk`).
- **Run:** from the language folder:

```bash
npm start
```

Default URL for 301: [http://127.0.0.1:8311/](http://127.0.0.1:8311/). `PORT` overrides the Vite port. Do not put `LD_SDK_KEY` in the page; the Vite process proxies lab Controls.

### Vue (browser)

Used by [301-client-evaluation](30-client-sdk/301-client-evaluation/vue/),
[302-client-identify](30-client-sdk/302-client-identify/vue/),
[303-synced-segments](30-client-sdk/303-synced-segments/vue/), and
[304-synced-segments-twilio](30-client-sdk/304-synced-segments-twilio/vue/). Same Node version pin. The app is a Vite + Vue SPA; **flag evaluation is in the page** via the [Vue SDK](https://launchdarkly.com/docs/sdk/client-side/vue).

- **Dependencies:** `package.json` in `vue/` (`launchdarkly-vue-client-sdk`).
- **Run:** from the language folder:

```bash
npm start
```

Default URL for 301: [http://127.0.0.1:8312/](http://127.0.0.1:8312/). `PORT` overrides the Vite port. Do not put `LD_SDK_KEY` in the page; the Vite process proxies lab Controls.

### Java

- **Build tool:** Maven only. Every Java folder includes the **Maven Wrapper** (`./mvnw`).
- **Build:** from the Java language folder:

```bash
./mvnw clean install
```

- **Run:** JAR name matches the example directory:

```bash
java -jar target/00-reference-feature.jar
```

Prefer `./mvnw` over a system-wide `mvn` install for consistency.

### .NET

- **Build tool:** `dotnet` CLI only (SDK **10+**, TFM **net10.0**). Put the SDK on `PATH` when needed (macOS often `/usr/local/share/dotnet`).
- **Build:** from the `dotnet/` language folder:

```bash
export PATH="/usr/local/share/dotnet:$PATH"   # if dotnet is not already on PATH
dotnet restore
dotnet build
```

- **Run:**

```bash
dotnet run
```

Project file name matches the example directory (e.g. `01-reference-agent.csproj`).

- **Agent Management gotcha:** examples under `20-agent-management/` use [`LaunchDarkly.ServerSdk.Ai`](https://launchdarkly.com/docs/sdk/ai/dotnet) (**pre-1.0**). The baseline `01-reference-agent/dotnet` has **no** LaunchDarkly packages.

### C++

- **Build:** every `cpp/` folder includes a **Makefile** with `all` and `clean` targets:

```bash
make clean
make all
```

- **Run:** binary name matches the example directory:

```bash
./00-reference-feature
```

### Go

- **Build:** from the `go/` folder (binary name matches the example directory):

```bash
go mod tidy
go build -o 00-reference-feature .
```

- **Run:**

```bash
./00-reference-feature
```

- **Version:** baseline is **Go 1.22+**. Agent Management consoles under `20-agent-management/*/go/` often pin **`go 1.24`** in `go.mod` — follow that folder's README.
- **AI SDK gotcha:** Agent Management examples import the separate module [`github.com/launchdarkly/go-server-sdk-ai`](https://launchdarkly.com/docs/sdk/ai/go) (`ldai.CompletionConfig`), **not** the older `ldai` subpackage bundled inside `go-server-sdk/v7`. `TrackMetricsOf` is a **package function**, not a tracker method — see each `go/README.md` under 21–23.

### Rust

- **Build:** from the `rust/` folder:

```bash
cargo build --release
```

- **Run:**

```bash
./target/release/00-reference-feature
```

The Cargo `[bin]` name matches the example directory.

### Android

Used by [50-mobile](50-mobile/). **Grid behavior is on the device.** 501 has no SDK.
502 uses `LD_MOBILE_KEY` (never `LD_SDK_KEY`).

- **Build:** from the `android/` folder (Gradle Wrapper; no system Gradle required):

```bash
./gradlew assembleDebug
```

- **Run:** Android Studio → Open the `android/` folder → Run on an emulator or device. Language READMEs cite the application id.

### iOS

Used by [50-mobile](50-mobile/). macOS + Xcode required.

- **Build / run:** open the `.xcodeproj` in the `ios/` folder and run on Simulator. Language READMEs cite the scheme name.

### Documentation split

| Document | Build/run content |
|----------|-------------------|
| [README.md](README.md) | One-time setup (venv, toolchains), general expectations |
| [project.md](project.md) | Canonical build conventions (this section) |
| Example `README.md` | Overview and links to language folders |
| Language `README.md` | **Build** and **Run** commands specific to that folder, including executable names |

## Adding a New Example

1. Create a top-level directory with the next available number and a kebab-case name (e.g., `01-hello-world/`).
2. Add a `README.md` describing the concept the example demonstrates.
3. Add `rest/` and/or `terraform/` folders with provisioning for the LaunchDarkly resources the example needs (see [Requirements](#provisioning-launchdarkly-resources)).
4. Create language subdirectories (`python/`, `rust/`, `python-console/`, etc.) for each implementation.
5. Write the code — keep it minimal and well-commented where the concept is non-obvious.
6. Add a `README.md` inside each language folder with run instructions and required `LD_*` environment variables.
7. Add dependency files only if needed.
8. Verify each implementation runs from a clean environment after provisioning.

## Adding a Language to an Existing Example

1. Navigate to the example directory (e.g., `01-hello-world/`).
2. Create the language subdirectory (e.g., `rust/` or `python-console/`).
3. Implement the same concept, matching the behavior of existing implementations. Use the web directory for browser-based apps and the `-console` suffix for terminal-based apps in Python, Node.js, and Java.
4. Add a `README.md` with run instructions.
5. Update the example's top-level `README.md` to reference the new language.

## Code Style

- Match the idiomatic style of each language (PEP 8 for Python, `gofmt` for Go, `rustfmt` for Rust, etc.).
- Prefer clarity over cleverness — these are learning examples.
- Keep examples short: aim for a single concept per example.
- Where possible, include essential comments that describe what the code is doing.
- Implementations of the same example should produce equivalent behavior across languages.

### LaunchDarkly references in code

When code calls LaunchDarkly APIs, SDKs, or evaluates feature flags directly:

1. Add a comment with a **detailed explanation** of what the code is doing and why it matters in this example.
2. Name the **LaunchDarkly capability or feature** involved (for example, "Boolean flag evaluation", "SDK initialization", "REST API — create feature flag").
3. Include a **documentation URL** to the relevant LaunchDarkly docs page.

Example:

```python
# LaunchDarkly capability: Boolean flag evaluation (server-side SDK)
# Evaluates the "new-checkout" flag for the current user context before
# rendering the checkout flow. Returns the configured default when the SDK
# is offline. See: https://launchdarkly.com/docs/sdk/features/evaluating
enabled = client.variation("new-checkout", context, False)
```

## Requirements

Each example documents its own prerequisites in language READMEs. The sections below define the shared baseline for all examples in this repository.

### Language and tooling

Install only what you need for the language and provisioning approach you are working with.

| Language / tool | Minimum version | Notes |
|-----------------|-----------------|-------|
| Python          | 3.12+           | [pyenv](https://github.com/pyenv/pyenv) and `.python-version`; pip in `.venv` |
| Node.js         | 20 LTS+         | [nvm](https://github.com/nvm-sh/nvm) and `.nvmrc` at repository root; also Vite React Web and Vue examples |
| Java            | 21+             | Maven Wrapper (`./mvnw`) in each Java folder |
| .NET            | SDK 10+         | `dotnet` CLI (`dotnet restore` / `dotnet build`) in each `dotnet/` folder |
| C++             | C++20           | Make and a C++20-capable compiler |
| Go              | 1.22+           | go modules; Agent Management `go/` ports may require **1.24** (see `go.mod`) |
| Rust            | 1.75+           | 2021 edition |
| Android         | API 26+ / JDK 17+ | Android Studio; Gradle Wrapper in each `android/` folder |
| iOS             | Xcode 15+       | macOS; SwiftUI app in each `ios/` folder |
| Terraform       | 1.5+            | Required for `terraform/` provisioning examples |
| curl            | any recent      | Required for `rest/` provisioning examples |

Document the exact version used when testing in each language README.

### LaunchDarkly account

You need an active LaunchDarkly account with a project and at least one environment. Create API access tokens and SDK keys from the LaunchDarkly UI. See the [LaunchDarkly docs](https://launchdarkly.com/docs/home) for account setup, SDK credentials, and API access tokens.

Do not commit secrets. Set values locally via environment variables or a local `.env` file that is gitignored.

### Environment variables

All examples use the `LD_*` prefix. Set these before running an example or its provisioning scripts.

#### Core (all examples)

| Variable | Required | Description |
|----------|----------|-------------|
| `LD_API_HOST` | No | LaunchDarkly API base URL. Defaults to `https://app.launchdarkly.com`. Set this for regional instances (for example, the EU instance). |
| `LD_PROJECT_KEY` | Yes | Project key that owns the resources used by the example. |
| `LD_ENVIRONMENT_KEY` | Yes | Environment key within the project (for example, `production`, `test`). |

#### SDK examples

Server-side SDKs authenticate with an SDK key. Client-side and mobile SDKs use different credential types. See [SDK credentials](https://launchdarkly.com/docs/home/account/environment/keys) in the LaunchDarkly docs.

| Variable | Required | Description |
|----------|----------|-------------|
| `LD_SDK_KEY` | For server-side SDKs | Server-side SDK key for the target environment. |
| `LD_CLIENT_SIDE_ID` | For client-side SDKs | Client-side ID for the target environment. |
| `LD_MOBILE_KEY` | For mobile SDKs | Mobile key for the target environment. |

Use only the credential type required by the example.

#### REST API provisioning (`rest/`)

REST examples authenticate with an API access token, not an SDK key. See [Using the LaunchDarkly REST API](https://launchdarkly.com/docs/guides/api/rest-api).

| Variable | Required | Description |
|----------|----------|-------------|
| `LD_API_ACCESS_TOKEN` | Yes | Personal or service token with permissions to create and read the resources in the example. Passed as the `Authorization` header value. |
| `LD_API_VERSION` | No | Value for the `LD-API-Version` request header (for example, `20240415`). Omit to use the version bound to the access token. |

#### Terraform provisioning (`terraform/`)

Terraform examples use the [LaunchDarkly Terraform provider](https://registry.terraform.io/providers/launchdarkly/launchdarkly/latest). Map repository variables to the provider as shown in each example's `terraform/` README.

| Variable | Required | Description |
|----------|----------|-------------|
| `LD_ACCESS_TOKEN` | Yes | API access token for the Terraform provider. Maps to the provider's `access_token` argument (the provider also accepts the native `LAUNCHDARKLY_ACCESS_TOKEN` name; prefer `LD_ACCESS_TOKEN` in this repository for consistency). |
| `LD_API_HOST` | No | Same as above. Maps to the provider's `api_host` argument when not using the default host. |

`LD_PROJECT_KEY` and `LD_ENVIRONMENT_KEY` from the core table are also used in Terraform resource definitions.

Example local setup:

```bash
export LD_API_HOST="https://app.launchdarkly.com"
export LD_PROJECT_KEY="default"
export LD_ENVIRONMENT_KEY="test"
export LD_SDK_KEY="sdk-..."
export LD_CLIENT_SIDE_ID="..."         # client-side SDKs only (31+)
export LD_API_ACCESS_TOKEN="api-..."   # rest/ examples
export LD_ACCESS_TOKEN="api-..."       # terraform/ examples
```

### Provisioning LaunchDarkly resources

Each example includes the LaunchDarkly resources it needs. Provisioning lives in two optional folders at the example root:

| Folder | Purpose |
|--------|---------|
| `rest/` | Create or configure resources via the [LaunchDarkly REST API](https://launchdarkly.com/docs/guides/api). Typically curl scripts or small language-specific callers. |
| `terraform/` | Create or configure resources via the [LaunchDarkly Terraform provider](https://registry.terraform.io/providers/launchdarkly/launchdarkly/latest). |

Conventions:

- Include a `README.md` in each provisioning folder with prerequisites, required environment variables, and exact commands.
- Keep provisioning minimal — only the flags, segments, environments, or other resources the example requires.
- Run provisioning before the language implementations when the example depends on pre-existing LaunchDarkly state.
- REST examples use `LD_API_ACCESS_TOKEN` and send requests to `$LD_API_HOST/api/v2/...`.
- Terraform examples read `LD_ACCESS_TOKEN` (and optionally `LD_API_HOST`) from the environment; reference `LD_PROJECT_KEY` and `LD_ENVIRONMENT_KEY` in resource blocks or variables.
- Idempotency matters: scripts and Terraform configs should be safe to re-run where possible.

When adding a new example, include `rest/` and/or `terraform/` provisioning if the example cannot run against a blank project without setup.

## Checklists

### Adding a new example

1. Create `NN-<kebab-case-name>/` with the next available number
2. Add top-level `README.md` describing the concept
3. Add `rest/` and/or `terraform/` if LaunchDarkly resources must be provisioned first
4. Create language subdirectories for each implementation
5. Write minimal, well-commented code
6. Add a `README.md` in each language and provisioning folder
7. Add dependency files only where needed
8. Verify each implementation runs from a clean environment after provisioning

### Adding a language to an existing example

1. Navigate to the example directory
2. Create the language subdirectory (e.g. `rust/` or `python-console/`)
3. Implement the same concept with equivalent behavior
4. Use web directories for browser apps; use `-console` for terminal apps in Python, Node.js, and Java
5. Add a language `README.md` with prerequisites, env vars, run steps, and expected behavior
6. Update the example's top-level `README.md` to link the new implementation

## What Does Not Belong Here

- Production application code
- Shared libraries used across examples (keep examples self-contained)
- Large frameworks or boilerplate-heavy setups
- Secrets, credentials, or environment-specific configuration
- Generated build artifacts or vendor directories

## Git Conventions

- Commit messages: imperative mood, concise summary (e.g., `add 01-hello-world example`)
- One example per commit when possible, to keep history reviewable
- Do not commit IDE-specific files beyond the shared `.vscode/settings.json`
