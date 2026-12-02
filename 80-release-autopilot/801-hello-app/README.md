# 801-hello-app

One idea: a private repo is ready for Release Autopilot when a pull request in it gets a LaunchDarkly check and a plan.

This folder is the first step of the 80 series. It holds a small web app with a login page, a hello page, and a logout link. You copy the app into your own private repo, push it, then open a pull request that adds a settings page. Release Autopilot reads that pull request and decides whether the new page deserves a feature flag.

The names carry the example number. The folder you get in your repo is `801-hello-app/`, and the branch is `801-settings-page`, so you can match what you see on GitHub to this folder in `lunch-marcoly`. Later examples reuse this app.

## The app

A Python 3 script with no dependencies. After `baseline`, run it from your clone:

```bash
python3 801-hello-app/server.py
```

Open http://127.0.0.1:8801 and log in as `demo` / `demo`. The login is fake on purpose. It is a teaching app, not an example of real authentication.

## The change

The pull request adds a **Settings** page. It asks two questions, right- or left-handed and Star Wars or Star Trek, and a Save button writes the answers to `data/settings.json`. The patch is about 55 lines in `server.py`.

Release Autopilot's docs list the kinds of change that lead it to recommend a flag. This change does two of them:

- It adds a new user-facing path, a screen.
- It writes data.

That makes it a good candidate. A recommendation is still a judgment call, not a guarantee. See "What the result means" below.

Docs: [Setting up Release Autopilot](https://launchdarkly.com/docs/home/release-autopilot/setup) · [Release Autopilot FAQ](https://launchdarkly.com/docs/home/release-autopilot/faq)

## Before you start

- A **private** GitHub repo that you own. Release Autopilot skips public repos.
- The LaunchDarkly GitHub App installed on the account or org that owns that repo.
- Your repo mapped to a LaunchDarkly project, with auto-flagging on. Leave auto-releasing off for this example. It needs a default flag release plan in your project first, and a later example covers that.
- Your GitHub account connected to LaunchDarkly. The PR author must be connected, or Release Autopilot only suggests flags from the code.
- `git`, `gh` (signed in with `gh auth login`), and your project key:

```bash
export LD_PROJECT_KEY="your-project-key"
```

## Steps

Run the script from inside a clone of your private repo. Use the path to this folder in the lab checkout.

```bash
git clone git@github.com:YOUR_OWNER/YOUR_REPO.git
cd YOUR_REPO
export LAB=~/code/lunch-marcoly/80-release-autopilot/801-hello-app
```

Use `export LAB=...` with no spaces around the `=`. Without the `=`, zsh runs `LAB` as a command and fails with `command not found: LAB`. Change the path if your lab checkout lives somewhere else.

**1. Preflight.** Checks gh, git, that the repo is private, and that the tree is clean. Prints the LaunchDarkly page to confirm.

```bash
bash "$LAB/scripts/prove-setup.sh" preflight
```

**2. Baseline.** Copies the app into `801-hello-app/` in your repo and pushes it to the default branch. No PR yet.

```bash
bash "$LAB/scripts/prove-setup.sh" baseline
```

**3. Change.** Creates the branch `801-settings-page`, applies the patch that adds the settings page, pushes it, and opens a non-draft PR.

```bash
bash "$LAB/scripts/prove-setup.sh" change
```

**4. Verify.** Reads the LaunchDarkly check and any LaunchDarkly comment on the PR. Wait about 10 minutes first.

```bash
bash "$LAB/scripts/prove-setup.sh" verify
```

## What happens after you open the PR

You do nothing during this part. Here is what is going on, so the waiting makes sense.

1. GitHub tells the LaunchDarkly GitHub App that a pull request opened.
2. The app adds a LaunchDarkly check to the PR. Run `verify` now and you see `status: in_progress`. That means LaunchDarkly is reading your change.
3. Release Autopilot decides whether the change deserves a feature flag, then posts a comment on the PR with its answer. This can take up to about 10 minutes.
4. The check moves to `status: completed` with `conclusion: success`. Run `verify` again to see it.

`completed` and `success` together mean the analysis ran. That is the proof this example is after. It does not mean a flag was recommended.

A push to an open PR does not start a new analysis. To run it again, comment `@launchdarkly replan` on the PR.

## See it work

1. Open the PR the script printed. Release Autopilot posts a plan there, usually within about 10 minutes.
2. Read the plan. It says whether it recommends a flag, and why.
3. Only if you want the flag created, comment on the PR:

   ```
   @launchdarkly approve flag
   ```

   This creates the flag in LaunchDarkly. The script never approves for you.

## What the result means

| You see | It means |
|---|---|
| `in_progress` | LaunchDarkly is still analyzing. Wait and run `verify` again |
| `completed` / `success` and a plan that recommends a flag | Setup works. The proof is complete |
| `completed` / `success` and a comment that says "LaunchDarkly suggests no changes" | Setup works, and Release Autopilot chose not to recommend a flag. By default it favors no flag for small, low-risk changes. This is not a setup failure. To ask for a flag, comment `@launchdarkly replan` followed by your reason |
| Check title "Connect your GitHub account to LaunchDarkly" | Your GitHub account isn't connected to LaunchDarkly. Connect it from the check, then comment `@launchdarkly plan` |
| Check title "Reconnect your GitHub account" | The connection expired or was revoked. Connect again |
| Check title "This repository isn't set up for Release Autopilot yet" | The repo isn't mapped to a LaunchDarkly project. Map it on the Automations page |
| Check title "Release Autopilot is turned off for this repository" | Auto-flagging and auto-releasing are both off for the repo. Turn auto-flagging on |
| Check title "Ask a LaunchDarkly admin for Vega access" | Your role in the project cannot run Release Autopilot. A LaunchDarkly admin can grant it |
| Check title "Ask a LaunchDarkly Owner or Admin to enable generative AI" | Generative AI features are off for the account. An Owner or Admin can turn them on |
| No LaunchDarkly check after 10 minutes | Confirm the PR is not a draft, the repo is private, and the GitHub App can see the repo |

The check titles are quoted from the Release Autopilot setup docs. They appear on the PR as a check called "LaunchDarkly / Account connection". Release Autopilot also leaves a comment on the PR in most of these cases.

## What this does not prove

- It does not check the project mapping. The script prints the Automations page for you to confirm.
- It does not check your GitHub connection. The "Account connection" check on the PR does.
- A flag recommendation is not guaranteed. The classifier judges each change on its merits.

## Files

- `app/` is the web app that gets copied into your repo as `801-hello-app/`.
- `patches/settings-page.patch` adds the settings page on the branch.
- `scripts/prove-setup.sh` runs the four steps. It needs no LaunchDarkly credentials, only `gh` and `git`.

## Start over

To run the example again, close the PR and remove the baseline. This deletes the branch and adds one commit to your default branch. It does not rewrite history.

```bash
git switch main
gh pr close 801-settings-page --delete-branch --comment "Reset after test"
git pull
git rm -r 801-hello-app
git commit -m "Remove 801 baseline"
git push origin main
```

If `LaunchDarkly suggests no changes` was the result, no flag was created, so there is nothing to clean up in LaunchDarkly. If you approved a flag, archive it in LaunchDarkly.
