# 801-hello-app

One idea: a private repo is ready for Release Autopilot when a pull request in it gets a LaunchDarkly check and a plan. Then, when you approve, Release Autopilot wraps the new code in a feature flag.

This is the first example in the 80 series. You copy a small Python web app into your own private repo, push it, then open a pull request that adds a Settings page. Release Autopilot reads that pull request and decides whether the page should sit behind a flag.

The names carry the example number. The folder in your repo is `801-hello-app/`, and the PR branch is `801-settings-page`. Match them on GitHub to this folder in `lunch-marcoly`.

The flag key is not fixed by this README. Release Autopilot names it in the plan, and the gate it adds uses that key. Your run may get a different name. One run got `settings-page`, and an earlier lab run got `enable-settings-page`. The script reads the key from `801-hello-app/server.py` in your repo, so `flag` and `reset --delete-flag` always act on the flag the code uses.

Docs: [Setting up Release Autopilot](https://launchdarkly.com/docs/home/release-autopilot/setup) · [Release Autopilot FAQ](https://launchdarkly.com/docs/home/release-autopilot/faq)

## Before you start

- A **private** GitHub repo that you own. Release Autopilot skips public repos.
- The LaunchDarkly GitHub App installed on the account that owns that repo.
- Your repo mapped to a LaunchDarkly project, with auto-flagging on. Leave auto-releasing off. It needs a default flag release plan first, which a later example covers.
- Your GitHub account connected to LaunchDarkly.
- `git`, `gh` (signed in with `gh auth login`), Python 3, and `curl`.

### Environment variables

Set these in the shell where you run the script and the app. Never write the token or the SDK key into a file or commit it.

| Variable | Used by | What it is |
|---|---|---|
| `LD_PROJECT_KEY` | the script | Your LaunchDarkly project key |
| `LD_ENVIRONMENT_KEY` | `flag` | The environment the flag lives in. Default: `test`. It must be the same environment as your `LD_SDK_KEY` |
| `LD_ACCESS_TOKEN` | `flag`, `reset --delete-flag` | A LaunchDarkly API access token with write access to the project. This is not the SDK key. The script also accepts `LD_API_ACCESS_TOKEN`, the name the REST examples in other folders use. See [Using the LaunchDarkly REST API](https://launchdarkly.com/docs/guides/api/rest-api) |
| `LD_SDK_KEY` | the app | The server-side SDK key for that environment. Not the client-side ID or the mobile key |

```bash
export LD_PROJECT_KEY="your-project-key"
```

`LD_ENVIRONMENT_KEY` is shared with other examples in this lab. If an earlier example left it set to `production`, the `flag` command uses `production`. It prints the environment every time, so check that line before it changes anything.

## The app

A small Python 3 web server. The baseline has no dependencies, so you can run it right after `baseline`:

```bash
python3 801-hello-app/server.py
```

Open http://127.0.0.1:18010 and log in as `demo` / `demo`. The login is fake on purpose. This is a teaching app, not an example of real authentication.

The page has a drawer on the right with three tabs. **About** says what this example is for. **Steps** lists the eight steps with one sentence each, and points to this README for the commands. **Code** shows what changed in `server.py` since the baseline, one commit at a time, read from git. It starts empty. After you merge the Settings change and pull, the Settings page appears as a short diff. After you merge LaunchDarkly's commit, the flag gate appears as a second one, labeled as a LaunchDarkly commit. It needs `git` and an app that runs from your private repo clone. Run from the `lunch-marcoly` folder, it says there is nothing to show.

A toggle in the header switches the color theme: **Auto** follows your operating system, **Light** and **Dark** override it. The choice is saved in your browser. The styles are one hand-written file, `app/static/app.css`.

The drawer's left edge is a splitter. Drag it to make the drawer wider or narrower. Tab to it and use the left and right arrow keys, or double-click it to go back to the default width. The width is saved in your browser. Long diff lines wrap at the drawer edge.

## Steps

Run the script from inside a clone of your private repo. Set `LAB` to the path of this folder in your `lunch-marcoly` checkout. Use `export LAB=...` with no spaces around the `=`. Without the `=`, zsh runs `LAB` as a command and fails with `command not found: LAB`.

In a terminal, the script bolds its labels (`PR:`, `check:`, `status:`) and highlights the commands you paste into GitHub, such as `@launchdarkly approve flag`. Set `NO_COLOR=1` to turn that off. Piped output stays plain text.

Optional: to watch these steps happen, start the [monitor](../monitor/) in a second terminal, from the same clone. It shows the pull request, the checks, the plan, and the flag as a timeline, with this app in a frame beside it. It only reads.

```bash
git clone git@github.com:YOUR_OWNER/YOUR_REPO.git
cd YOUR_REPO
export LAB=~/code/lunch-marcoly/80-release-autopilot/801-hello-app
```

**1. Preflight.** Checks gh, git, that the repo is private, and that the tree is clean. Prints the LaunchDarkly page to confirm.

```bash
bash "$LAB/scripts/prove-setup.sh" preflight
```

**2. Baseline.** Copies the app into `801-hello-app/` in your repo and pushes it to the default branch. No PR yet. It also adds one small file, `.launchdarkly/801-hello-app.md`. Release Autopilot reads that file as repository guidance, and it says to read the SDK key from `LD_SDK_KEY`. Without it, the code Release Autopilot writes later could use a different variable name than this README.

```bash
bash "$LAB/scripts/prove-setup.sh" baseline
```

Optional check, with no network access: `cd 801-hello-app && python3 -m unittest test_server` runs a smoke test on the app. It starts the app on a free port, checks login, the hello and logout pages, the static files, and the Code tab, then stops.

**3. Change.** Creates the branch `801-settings-page`, applies the patch, pushes it, and opens a non-draft PR. The patch adds the Settings page and `requirements.txt`.

```bash
bash "$LAB/scripts/prove-setup.sh" change
```

**4. Verify.** Reads the LaunchDarkly check and any LaunchDarkly comment on the PR. Run it again until the check completes.

```bash
bash "$LAB/scripts/prove-setup.sh" verify
```

## What happens after you open the PR

You do nothing during this part. Here is what is going on, so the waiting makes sense.

1. GitHub tells the LaunchDarkly GitHub App that a pull request opened.
2. The app adds a LaunchDarkly check to the PR. Run `verify` and you see `status: in_progress`. LaunchDarkly is reading your change.
3. Release Autopilot decides whether the change deserves a feature flag, then posts a comment with its answer. This can take up to about 10 minutes.
4. The check moves to `status: completed` with `conclusion: success`. Run `verify` again to see it.

`completed` and `success` together mean the analysis ran. That is the proof this example is after. It does not mean a flag was recommended.

A push to an open PR does not start a new analysis. To run it again, comment `@launchdarkly replan` on the PR.

## Approve the flag

Approve creates the flag a plan recommended. When the comment says LaunchDarkly suggests no changes, there is nothing to approve, and `verify` stops without the merge and install steps. To ask for a flag anyway, comment `@launchdarkly replan` with a reason. That starts a new analysis.

If the plan recommends a flag, comment on the PR:

```
@launchdarkly approve flag
```

![A PR comment with "@launchdarkly approve flag", and the gate commit below it](images/approve-flag-comment.png)

LaunchDarkly then does three things:

1. Creates the boolean flag the plan names. It starts **off**. The gate in the commit uses that key, and `flag` reads it from `801-hello-app/server.py`.
2. Pushes one commit to `801-settings-page` that gates the Settings link and both `/settings` handlers behind the flag. The commit is authored by LaunchDarkly and co-authored by you.
3. Leaves a comment saying no release is configured. Auto-releasing is off, so nothing is released. Do not reply `@launchdarkly approve release` for this example.

![LaunchDarkly's bot comment: flag created, key settings-page, no release configured](images/flag-created-comment.png)

The flag is off, so the merged app looks the same as before, except the Settings link is hidden.

Check the code in that commit. It should read the SDK key from `LD_SDK_KEY`, because of the guidance file from `baseline`. Release Autopilot also names the guidance it used in the reasons of its plan. If the code uses a different variable name, change that one line on the branch before you merge. To steer it up front instead, comment `@launchdarkly refine use the environment variable LD_SDK_KEY for the SDK key` before you approve.

## Merge and pick up the change

1. Click **Merge pull request** on GitHub. Do not use **Squash and merge**. The PR holds two commits: yours and LaunchDarkly's. A merge commit keeps them separate, so the Code tab shows two changes. A squash folds them into one, and the tab shows a single combined change.

   ![The GitHub PR box with all checks passed and the Merge pull request button](images/merge-pull-request.png)

   After the merge, GitHub confirms it and offers to delete the branch:

   ![GitHub: pull request successfully merged and closed](images/merged-pull-request.png)

2. In your clone, switch to `main` and pull. This brings in the merged code, including the gated page.

   ```bash
   git switch main
   git pull
   ```

3. Install the dependencies into the virtual environment for the 80 series. It lives in `80-release-autopilot/.venv` in your `lunch-marcoly` checkout, so every example in the series shares one. It sits outside your private repo, so it never shows up in `git status`. The SDK is listed in `801-hello-app/requirements.txt`.

   ```bash
   export VENV="$LAB/../.venv"
   python3 -m venv "$VENV"
   "$VENV/bin/pip" install -r 801-hello-app/requirements.txt
   ```

   Run this from your private repo clone. Later examples add their own requirements to the same venv. If two of them ever need conflicting versions, give that example its own venv.

4. Run the app with the venv's Python. You don't need to activate it.

   ```bash
   "$VENV/bin/python" 801-hello-app/server.py
   ```

   Log in. The Settings link is hidden, because no SDK key is set and the flag is off. That is expected.

## Turn the flag on

The Settings page appears when the app can reach LaunchDarkly and the flag is on in the same environment as your `LD_SDK_KEY`. That match is the usual reason the link doesn't appear.

1. Export the **server-side** SDK key and the matching environment key in the shell where you run the app and the script:

   ```bash
   export LD_SDK_KEY=...             # server-side key for the environment you chose
   export LD_ENVIRONMENT_KEY=test    # the same environment
   ```

2. Turn the flag **on**. Use the script, or switch it on in the LaunchDarkly UI for that environment:

   ```bash
   export LD_ACCESS_TOKEN=...        # API access token, not the SDK key
   bash "$LAB/scripts/prove-setup.sh" flag status
   bash "$LAB/scripts/prove-setup.sh" flag on
   ```

   The flag in LaunchDarkly, off in production, with the key the code uses:

   ![The LaunchDarkly flag list: Settings page, key settings-page, Off in Production](images/flag-in-launchdarkly.png)

   `flag status` only reads. `flag on` and `flag off` change the flag in the one environment the script prints on its first line. Run both from your private repo clone, because the script reads the flag key from `801-hello-app/server.py` there. The first line of output shows that key, so check it matches the flag you see in LaunchDarkly.

3. Restart the app and log in again. `VENV` is the variable from the install step. Set it again if you opened a new shell:

   ```bash
   export VENV="$LAB/../.venv"
   "$VENV/bin/python" 801-hello-app/server.py
   ```

The Settings link appears. After this first start, the app picks up flag changes by itself. Choose right- or left-handed and Star Wars or Star Trek, then save. The choices go to `801-hello-app/data/settings.json`, which is git-ignored.

To hide the page again, run `flag off`. You don't need to reload or restart: see the next section. The script reaches LaunchDarkly through the REST API with your access token. It doesn't touch your SDK key.

### What the app prints

The gate that Release Autopilot writes fails quietly. With no SDK, no SDK key, or the wrong environment, the flag just reads as off. So the app calls `ld_debug.install()` at startup (see `app/ld_debug.py`), and it logs what happens in the terminal where you run it. Here is a healthy run:

```text
11:29:17 lab      python: /path/to/.venv/bin/python
11:29:17 lab      LD_SDK_KEY: set
11:29:17 lab      SDK: launchdarkly-server-sdk 9.21.1
11:29:18 lab      client: initialized, it has flag data from LaunchDarkly
11:29:18 lab      data source: valid
11:29:18 lab      flag settings-page for demo: off (first evaluation, reason: FALLTHROUGH)
11:31:02 lab      flag settings-page for demo changed: off -> on
```

- The first three lines print as the app starts. The `client:` and `data source:` lines appear when the app first uses the SDK, usually the first page you load after you log in.
- The `flag` line appears once for each flag and user, with the reason the SDK gives. It doesn't repeat on every page load.
- The `changed` line appears when the flag's value changes in LaunchDarkly, even if nobody loads a page. It uses the SDK's flag change listener. Turn the flag on or off, and you should see the line within seconds.
- The key is never printed. The line says only `set` or `not set`.

Before the gate exists, the baseline doesn't use the SDK. The `SDK: not installed` line is normal then.

| You see | It means |
|---|---|
| `LD_SDK_KEY: not set` | The shell that started the app doesn't have the key. Export it, then restart the app |
| `SDK: not installed in this Python` | You started the app with a Python that lacks the SDK. Start it with the venv's Python |
| `client: NOT initialized` | The SDK couldn't get flag data from LaunchDarkly. Read the `data source:` line below it |
| `data source: ... HTTP 401 ... rejected the SDK key` | The key is wrong, or it isn't the server-side key |
| `reason: ERROR FLAG_NOT_FOUND` | The flag key isn't in the environment of your SDK key. Check the key against the code, and the environment against the flag |
| `reason: OFF` | The flag is off in the environment of your SDK key |
| `reason: ERROR CLIENT_NOT_READY` | The SDK hasn't connected yet, so the app got the default (off) |
| `data source: interrupted` | The SDK lost its connection. It keeps the last flag values and reconnects |

The SDK's own messages, from the standard `ldclient` logger, show up in the same output. Docs: [SDK logging](https://launchdarkly.com/docs/sdk/features/logging) · [Flag change listeners](https://launchdarkly.com/docs/sdk/features/flag-changes) · [Monitoring SDK status](https://launchdarkly.com/docs/sdk/features/monitoring) · [Evaluation reasons](https://launchdarkly.com/docs/sdk/features/evaluation-reasons)

### What the header and footer tell you

The header follows the flag. Once the app has started with the SDK key, you can run `flag on` and `flag off` as often as you like, with no reload and no restart. Every 3 seconds the page asks the server for the same page and compares the header links (`app/static/live.js`). It doesn't know which flag, or how the gate is written. It reads only what the server sends. When the Settings link appears, it pulses green in a larger bold pill and a rising pair of notes plays. When it disappears, a struck-through red copy pulses and a falling pair plays. If the page you are on is no longer available, such as `/settings` after the flag goes off, the page reloads to wherever the server sends you. The body of the page is never replaced, so a half-filled form stays as it is.

These are the same pulse and the same two notes as the flag changes in `99-use-cases/21-tenant-datacenters` and `24-multitenant-datacenter`. A browser keeps a page silent until you click it once. The About tab has a Volume slider and a Mute box, and the choice is kept in your browser. Inside the monitor, the monitor plays the sound and the app stays quiet, so you hear each change once. The background requests are not printed in the terminal, so the `ld_debug` lines stay easy to read.

The header names the app the way the 10 and 20 series do: `801-hello-app[python]`.

The footer says which version of the code this server is running:

```text
Running main @ 3f2a1c9 Merge pull request #5 from you/801-settings-page, started 13:46.
```

Python loads the code once, when the server starts. A `git pull` or `git switch` changes the files on disk, but the running app stays as it was. The footer shows the branch and commit the server started from, and it reads the checkout again on each page load. If they differ, a second line appears:

```text
The checkout is now at main @ 3f2a1c9 Merge pull request #5 ... Restart the app to run it.
```

The short hash is the same one the [monitor's](../monitor/) timeline shows for each commit, so you can match what is running to what happened on GitHub. `(local edits)` after a commit means tracked files have changes that are not committed. The footer reads git with three read-only commands (`log`, `rev-parse`, `status`) and does nothing if the folder is not a git checkout. Restarting also clears the login, because sessions live in memory, so you log in again after every restart.

### If the Settings link doesn't appear

Read the log lines above first. If they don't explain it, check these in order, from your private repo clone:

| Check | Command | What you should see |
|---|---|---|
| The Python that runs the app has the SDK | `"$VENV/bin/python" -c "import ldclient"` | No error. A plain `python3` often doesn't have the SDK, so start the app with the venv's Python |
| The shell that runs the app has the SDK key | `test -n "$LD_SDK_KEY" && echo set` | `set`. Export it in the same shell, then restart the app |
| The SDK key and the flag share an environment | Compare the environment of your SDK key with the one the flag is on in | Same environment. The flag list shows one column per environment |
| The flag is on | `bash "$LAB/scripts/prove-setup.sh" flag status` | The key from `server.py`, and `on` in `LD_ENVIRONMENT_KEY` |
| One app is on the port | `lsof -nP -iTCP:18010 -sTCP:LISTEN` | One process, started from your private repo. An older copy on `:18010` keeps answering, and the new one fails with "address already in use" |

Once the SDK connects, flag changes reach the running app within seconds. You restart only after you change the SDK key or the environment.

## What the result means

| You see | It means |
|---|---|
| `in_progress` | LaunchDarkly is still analyzing. Wait and run `verify` again |
| `completed` / `success` and a plan that recommends a flag | Setup works. The proof is complete. Approve the flag when you're ready |
| `completed` / `success` and "LaunchDarkly suggests no changes" | Setup works, and Release Autopilot chose not to recommend a flag. By default it favors no flag for small, low-risk changes. To ask for one, comment `@launchdarkly replan` with your reason |
| Check title "Connect your GitHub account to LaunchDarkly" | Your GitHub account isn't connected to LaunchDarkly. Connect it from the check, then comment `@launchdarkly plan` |
| Check title "Reconnect your GitHub account" | The connection expired or was revoked. Connect again |
| Check title "This repository isn't set up for Release Autopilot yet" | The repo isn't mapped to a LaunchDarkly project. Map it on the Automations page |
| Check title "Release Autopilot is turned off for this repository" | Auto-flagging and auto-releasing are both off for the repo. Turn auto-flagging on |
| Check title "Ask a LaunchDarkly admin for Vega access" | Your role in the project cannot run Release Autopilot. A LaunchDarkly admin can grant it |
| Check title "Ask a LaunchDarkly Owner or Admin to enable generative AI" | Generative AI features are off for the account. An Owner or Admin can turn them on |
| No LaunchDarkly check after 10 minutes | Confirm the PR is not a draft, the repo is private, and the GitHub App can see the repo |

The check titles come from the Release Autopilot setup docs. They appear as the check "LaunchDarkly / Account connection" on the PR. Release Autopilot also leaves a comment in most of these cases.

## What this does not prove

- It does not check the project mapping. The script prints the Automations page for you to confirm.
- It does not check your GitHub connection. The "Account connection" check on the PR does.
- A flag recommendation is not guaranteed. The classifier judges each change on its merits.

## Start over

To run the example again, use the `reset` command. It puts your repo back to the state before `baseline`:

```bash
bash "$LAB/scripts/prove-setup.sh" reset
```

It lists what it will do, then asks you to type `yes`. It does the following:

- Closes any open PR from `801-settings-page`, and deletes that branch on GitHub and in your clone.
- Removes `801-hello-app/` and `.launchdarkly/801-hello-app.md` from your default branch, in **one new commit**. It doesn't rewrite history.
- Deletes the leftover local files in `801-hello-app/`, such as the saved settings and Python caches. A plain `git rm` leaves those behind, and `baseline` refuses to run while that folder exists.

Run it from your private repo clone, with a clean working tree. It works from any branch, including the PR branch.

**The flag.** By default `reset` doesn't touch LaunchDarkly. If you approved the flag, it still exists. Starting over is cleaner if you delete it:

```bash
bash "$LAB/scripts/prove-setup.sh" reset --delete-flag
```

This **deletes** the flag that the app's code uses, and it cannot be undone. The script reads that key from `801-hello-app/server.py` before it removes anything, and it stops if the code has no key. Run it on the branch that has the gate, or on the default branch after the merge. If there is no gate in the code, it stops without changing anything.

A leftover flag with a different name is not deleted, because the code no longer uses it. Remove it in the LaunchDarkly UI. Otherwise a fresh run may reuse it, and the run no longer matches this README.

Add `--yes` to skip the prompt, for example in a script. Your venv stays where it is. To remove it, run `rm -rf "$LAB/../.venv"`.

## Diagnostics (optional)

These checks are not part of the workflow above. Use them to show the app works on its own, without GitHub or LaunchDarkly, or to find out why something seems off. Neither one changes your repo or your LaunchDarkly project.

### Smoke test

From your private repo clone, after `baseline`:

```bash
cd 801-hello-app
python3 -m unittest test_server
```

You should see `Ran 35 tests` and `OK`. The test starts the app on a free port, checks the pages, the static files, the theme script, that background polls are not logged, the header-link comparison in `live.js` (it needs `node` and skips without it), and the Code tab's data, then stops. The Code tab tests build throwaway git repos in a temp folder, so they need `git`. Without git, they skip.

Four more tests run the debug logging against the real SDK and a fake LaunchDarkly stream on localhost. They check the startup lines, a flag change, a missing flag, and a rejected key. Without the SDK in that Python, they skip, and you see `OK (skipped=4)`. Nothing reaches the real LaunchDarkly.

You can run the same command from the lab checkout, in `80-release-autopilot/801-hello-app/app`. There the Code tab reports no baseline, and the test still passes.

### Patched copy, without a PR

This applies the settings patch to a scratch copy of the baseline, runs it, and shows the Settings page and the Code tab. It skips the LaunchDarkly gate, so the Settings link is always visible here.

```bash
rm -rf /tmp/801-patched
mkdir -p /tmp/801-patched/801-hello-app
cp -R ~/code/lunch-marcoly/80-release-autopilot/801-hello-app/app/. /tmp/801-patched/801-hello-app/
cd /tmp/801-patched
git init -q
git add -A
git commit -qm "801-hello-app: login, hello, and logout baseline"
git apply ~/code/lunch-marcoly/80-release-autopilot/801-hello-app/patches/settings-page.patch
git add -A
git commit -qm "Add a settings page"
cd 801-hello-app
python3 server.py
```

Open http://127.0.0.1:18010 and log in as `demo` / `demo`. When you're done, press Ctrl+C and run `rm -rf /tmp/801-patched`. If `git commit` says "Please tell me who you are", set your name and email once with `git config --global user.name` and `git config --global user.email`.

## Files

- `app/` is the web app that gets copied into your repo as `801-hello-app/`. It holds `server.py` (the app), `deltas.py` (reads git for the Code tab), `ld_debug.py` (logs what the LaunchDarkly SDK and the flag do), `gitinfo.py` (the footer: which commit is running), `static/` (the stylesheet, the theme toggle, the drawer, `live.js` for the header links, and `cue.js` for the sounds), and `test_server.py` (the smoke test).
- `patches/settings-page.patch` adds the Settings page and `requirements.txt` on the branch.
- `guidance/801-hello-app.md` is copied into your repo as `.launchdarkly/801-hello-app.md`. It is the repository guidance that names `LD_SDK_KEY`.
- `images/` holds the screenshots in the steps above: the merge button, the approve comment, LaunchDarkly's flag comment, the flag in the LaunchDarkly UI, and the merged PR.
- `scripts/flag_key.py` finds the flag key your repo's `server.py` passes to `variation()`. The key can be a string in the call, a module constant, or a parameter that callers fill in. The script uses it for `flag` and `reset --delete-flag`.
- `scripts/prove-setup.sh` runs the steps and prints next steps: `preflight`, `baseline`, `change`, `verify`, `flag status|on|off`, and `reset`. The first four need only `gh` and `git`. `flag` and `reset --delete-flag` call the LaunchDarkly REST API with your access token. The script never approves a flag.
