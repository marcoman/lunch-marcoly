# monitor

A read-only companion for the 80 series. It watches your private GitHub repo and your LaunchDarkly project, and draws what Release Autopilot is doing: a timeline of events, the current state of the pull request, the checks, the plan, and the flag, and the pull request's commits as short diffs. The 801 app sits beside it in a frame, so the cause and the effect share one screen.

**Status: version 1, built. It covers 801.** It is not an example and it has no number.

Keywords: **Release Autopilot** · **pull request checks** · **auto-flagging** · **feature flags** · **flag status** · **audit log** · **timeline**

Docs: [Release Autopilot](https://launchdarkly.com/docs/home/release-autopilot)

## The idea

Release Autopilot works in GitHub and LaunchDarkly, away from your app. You comment on a pull request, a check runs, a flag appears, and the app changes later. The monitor puts the cause (a PR, a comment, a check) next to the effect (a flag, a toggle). It only reads. The scripts and you do the acting. It never approves, merges, or toggles.

## What you see

The page has the lab header with the app's name (`release-autopilot-monitor[python]`, written like the 10 and 20 series), the 801 app on the left, and a drawer on the right with four tabs.

| Tab | What it shows |
|---|---|
| **Timeline** | A **Next** line that says what is happening or what you should do. Chips for the three places it reads from (GitHub, LaunchDarkly, the app). Four cards: the pull request, the LaunchDarkly checks, the plan, and the flag. Then the rail of events, newest first |
| **Changes** | The pull request's own commits, as short diffs of `server.py`, read from GitHub. They appear before the merge, which is when LaunchDarkly's flag commit lands. After you merge and pull, the app's Code tab shows the same changes from git |
| **About** | The one idea, in plain words, with one docs link |
| **Steps** | The six things you do to use the page |

On the rail, the dot's color says who acted: grey for GitHub, blue for LaunchDarkly, amber for you.

Events on the rail: the pull request opened and merged or closed; each commit; each `LaunchDarkly /` check, with its result; LaunchDarkly's comments (the plan, flag created, or "suggests no changes"); your `@launchdarkly` comments; and the flag's audit log entries, such as created and turned on.

**Changes pulse.** After the first render, a status pill that changes grows, goes bold, and fades back over a couple of seconds: the PR state, a check result, the plan, the flag, and the three source chips. Green means up (on, success, merged, a plan or flag appearing), red means down (off, failed, closed, a source going silent), and amber means a change that is neither. A rising pair of notes plays for up and a falling pair for down. When several things change in one poll, you hear one sound, and bad news wins. These are the same pulse and notes as `99-use-cases/21-tenant-datacenters` and `24-multitenant-datacenter`. A browser keeps a page silent until you click it once, and the About tab has a Volume slider and a Mute box. The app in the frame stays quiet.

The theme toggle in the header sets Auto, Light, or Dark for both the monitor and the framed app. The app is on another port, so the monitor sends it the choice, and the app hides its own toggle while it is framed.

## What it needs

- `gh`, signed in with `gh auth login`, and a clone of your private repo to run it from, so `gh` finds the repo.
- Python 3. It uses only the standard library, so there is nothing to install and no virtual environment to activate.
- The 801 app running on `:18010`, if you want it in the frame. Without it, the frame says so, and the rest of the page still works.
- For the flag card and the flag events, these variables in the shell where you start the monitor:

| Variable | What it is |
|---|---|
| `LD_ACCESS_TOKEN` | A LaunchDarkly API access token with read access. `LD_API_ACCESS_TOKEN` also works. It stays on your machine and never goes to the browser |
| `LD_PROJECT_KEY` | Your LaunchDarkly project key |
| `LD_ENVIRONMENT_KEY` | The environment to read the flag in. Default: `test`. Use the same one as your `LD_SDK_KEY` |

Without the LaunchDarkly variables, the monitor still shows everything from GitHub, and the LaunchDarkly chip names the variables it is missing.

## Run it

In your private repo clone:

```bash
export LD_PROJECT_KEY="your-project-key"
export LD_ENVIRONMENT_KEY="test"      # the environment of your SDK key
export LD_ACCESS_TOKEN=...            # API access token, not the SDK key
python3 ~/code/lunch-marcoly/80-release-autopilot/monitor/python/server.py
```

Open http://127.0.0.1:18000. The terminal prints the repo, the branch, and whether the LaunchDarkly card is on. It never prints the token.

Other settings are optional:

| Variable | Default | What it does |
|---|---|---|
| `MONITOR_REPO` | the repo of the folder you ran it in | `OWNER/REPO`, if you run it from somewhere else |
| `MONITOR_BRANCH` | `801-settings-page` | The branch of the pull request to watch |
| `MONITOR_APP_URL` | `http://127.0.0.1:18010` | The app to frame |
| `MONITOR_POLL_SECONDS` | `10` | How often it asks GitHub and LaunchDarkly. The minimum is 3 |

Add `?app=off` to the address to hide the frame and use the monitor beside a separate window.

## How it reads

| Source | What it reads | How |
|---|---|---|
| GitHub | The newest pull request from the branch, its commits, the check runs on each commit, the comments, and each commit's diff | `gh api`, read-only |
| The code on GitHub | The flag key, from `server.py` at the pull request's latest commit. It works before the merge and after the branch is deleted | `gh api`, then the same reader that `prove-setup.sh` uses |
| LaunchDarkly | The flag in your environment, and its audit log since the pull request opened | REST: [get feature flag](https://launchdarkly.com/docs/api/feature-flags/get-feature-flag) and [audit log entries](https://launchdarkly.com/docs/api/audit-log/get-audit-log-entries) |
| The app | Whether anything answers at its address | One request each time it refreshes |

There are no webhooks, because the monitor runs locally. It asks for news every few seconds, only while a page is open, and every open page shares one read. One refresh makes about six GitHub calls. At the default of 10 seconds, that is about 36 a minute, well under GitHub's limit of 5,000 an hour for a signed-in user.

The flag key comes from the code, so the monitor follows the flag that the app uses. Before the code has a gate, the plan's "Feature flag recommended" line names it. A check counts as a LaunchDarkly check when its name contains `LaunchDarkly`, the same rule as `prove-setup.sh verify`.

## What it does not do

- It follows one pull request, the newest from the branch that was opened after the latest baseline commit on your default branch (the commit `prove-setup.sh baseline` makes). A reset leaves the pull requests from earlier runs on GitHub under the same branch name, and the monitor skips them, so a fresh run starts with "no pull request yet". A pull request you close during a run still shows, as closed. If your repo has no baseline commit, nothing is skipped.
- It does not change anything. There is no approve, merge, or toggle control.
- It reads three kinds of Release Autopilot comment: the plan ("Feature flag recommended"), "Flag created", and "suggests no changes". Any other wording shows as "LaunchDarkly commented".
- It does not show the app's debug log. That prints in the terminal where the app runs.
- The drawer has no splitter in this version.

## If something looks wrong

The chips and the red line under them say why. Hover a chip for the same text.

| You see | It means |
|---|---|
| GitHub chip red, `gh: ...` | `gh` is missing or not signed in, or it cannot see the repo. Run `gh auth login`, and start the monitor from your repo clone |
| GitHub chip red, "Run the monitor from your repo clone" | `gh` could not tell which repo this is. Change to your clone, or set `MONITOR_REPO` |
| LaunchDarkly chip red, "Not set up. Set ..." | The named variables are not exported in this shell |
| LaunchDarkly chip red, "rejected the token (401)" | The token is wrong or expired, or it is the SDK key. Use an API access token |
| LaunchDarkly chip red, "could not reach LaunchDarkly" | No network, or `LD_API_HOST` points somewhere else |
| App chip red, "Nothing answers at ..." | Start the 801 app on `:18010`, or set `MONITOR_APP_URL` |
| Flag card says "unknown" | The monitor could not read LaunchDarkly. See the LaunchDarkly chip |
| Flag card says "not created" | The key is known, but LaunchDarkly has no flag with it in this project. Approve the flag on the pull request |
| Flag card says "No flag key yet" | Neither the plan nor `server.py` names a flag yet |
| The rail is empty | No pull request exists for the branch yet. Run `prove-setup.sh change` |

## Tests

```bash
cd monitor/python
python3 -m unittest test_monitor
```

You should see `Ran 37 tests` and `OK`. GitHub and LaunchDarkly are replaced by fakes that return the same shapes the real ones do, so the tests need no token, no repo, and no network. They cover the timeline logic for each phase of a run, the readers, the server (the file allowlist, read-only methods, and that the token never appears in the state), and the poll interval.

## Files

- `python/server.py` is the server, and the one place where the sources and the timeline come together.
- `python/sources.py` reads GitHub through `gh` and LaunchDarkly through REST.
- `python/timeline.py` turns what they said into the Next line, the cards, and the rail. It does no input or output.
- `python/static/` holds the page (`index.html`), the drawer (`drawer.html`), the script (`monitor.js`), and the styles (`monitor.css`).
- The stylesheet, the theme toggle, and the sound cues (`app.css`, `theme.js`, `cue.js`) are the 801 app's own files, in `801-hello-app/app/static/`. The monitor serves them, so the two pages look the same and the theme choice has one source.
- `python/test_monitor.py` is the test.

## Implementation

| Language | Directory | Status |
|----------|-----------|--------|
| Python (standard library) | `python/` | Version 1, port **:18000** |

Later examples add a panel each: release phases (804), the guarded-rollout stage (805), and the cleanup pull request (806). Version 1 covers 801 only.
