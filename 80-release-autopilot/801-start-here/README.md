# 801-start-here

One idea: a private repo is ready for Release Autopilot when a pull request in it gets a LaunchDarkly check and a plan.

This folder is the first step of the 80 series. It has no app to run. You copy a small hello-world project into your own private repo, push it, change one behavior on a branch, and open a pull request. Then you check that Release Autopilot reads it.

Docs: [Setting up Release Autopilot](https://launchdarkly.com/docs/home/release-autopilot/setup) · [Release Autopilot FAQ](https://launchdarkly.com/docs/home/release-autopilot/faq)

## Before you start

- A **private** GitHub repo that you own. Release Autopilot skips public repos.
- The LaunchDarkly GitHub App installed on the account or org that owns that repo.
- Your repo mapped to a LaunchDarkly project, with auto-flagging on and auto-releasing off.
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
export LAB=~/code/lunch-marcoly/80-release-autopilot/801-start-here
```

Use `export LAB=...` with no spaces around the `=`. Without the `=`, zsh runs `LAB` as a command and fails with `command not found: LAB`. Change the path if your lab checkout lives somewhere else.

**1. Preflight.** Checks gh, git, that the repo is private, and that the tree is clean. Prints the LaunchDarkly page to confirm.

```bash
bash "$LAB/scripts/prove-setup.sh" preflight
```

**2. Baseline.** Copies `hello/` into your repo and pushes it to the default branch. No PR yet.

```bash
bash "$LAB/scripts/prove-setup.sh" baseline
```

**3. Change.** Creates a branch, applies the patch that adds a time-of-day greeting, pushes it, and opens a non-draft PR.

```bash
bash "$LAB/scripts/prove-setup.sh" change
```

**4. Verify.** Reads the LaunchDarkly check and any LaunchDarkly comment on the PR. Wait about 10 minutes first.

```bash
bash "$LAB/scripts/prove-setup.sh" verify
```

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
| A LaunchDarkly check and a plan that recommends a flag | Setup works. The proof is complete |
| A plan that says "suggests no changes" | Setup works, and the classifier chose no flag. The change was too small or not user-visible. This is not a setup failure |
| The check says "Connect your GitHub account" | Your GitHub account isn't connected to LaunchDarkly. Connect it and comment `@launchdarkly plan` |
| The check says "not set up for Release Autopilot" | The repo isn't mapped to a project. Map it on the Automations page |
| No check after 10 minutes | Confirm the PR is not a draft, the repo is private, and the GitHub App can see it |

## What this does not prove

- It does not check the project mapping. The script prints the Automations page for you to confirm.
- It does not check your GitHub connection. The "Account connection" check on the PR does.
- A flag recommendation is not guaranteed. The classifier judges each change on its merits.

## Files

- `sample/hello/` is the hello-world project that gets copied into your repo.
- `patches/greeting-time-of-day.patch` makes the visible change on the branch.
- `scripts/prove-setup.sh` runs the four steps. It needs no LaunchDarkly credentials, only `gh` and `git`.
