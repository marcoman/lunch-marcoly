#!/usr/bin/env bash
# 801-start-here: prove your private repo is ready for Release Autopilot.
#
# Run from inside a clone of YOUR private repo:
#   prove-setup.sh preflight   check gh/git, private repo, clean tree, and where to look in LaunchDarkly
#   prove-setup.sh baseline    copy hello/ into the repo and push it to the default branch
#   prove-setup.sh change      branch, apply the time-of-day patch, push, and open a non-draft PR
#   prove-setup.sh verify      read the LaunchDarkly check and bot comment on that PR
#
# Release Autopilot runs only in private repos, and it reads a PR when the PR
# opens, reopens, or is marked ready. A push to an open PR does not start a new run.
#
# Docs: https://launchdarkly.com/docs/home/release-autopilot/setup
# Docs: https://launchdarkly.com/docs/home/release-autopilot/faq

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SAMPLE="${HERE}/sample/hello"
PATCH="${HERE}/patches/greeting-time-of-day.patch"
DEST="hello"
BRANCH="autopilot-proof-greeting"
PR_TITLE="Add time-of-day greeting"

die() { echo "error: $*" >&2; exit 1; }

need() { command -v "$1" >/dev/null 2>&1 || die "$1 is required"; }

# LaunchDarkly: the Automations page for your project. Set LD_PROJECT_KEY yourself;
# the key is never hardcoded here, so this file can stay public.
automations_url() {
  local origin="${LD_APP_ORIGIN:-https://app.launchdarkly.com}"
  : "${LD_PROJECT_KEY:?set LD_PROJECT_KEY to your LaunchDarkly project key}"
  echo "${origin}/projects/${LD_PROJECT_KEY}/settings/automations"
}

# Read the repo's owner/name and default branch from gh, so nothing is hardcoded.
repo_info() {
  gh repo view --json nameWithOwner,isPrivate,defaultBranchRef \
    -q '[.nameWithOwner, (.isPrivate|tostring), .defaultBranchRef.name] | @tsv'
}

cmd_preflight() {
  need gh; need git
  gh auth status >/dev/null 2>&1 || die "run: gh auth login"
  git rev-parse --is-inside-work-tree >/dev/null 2>&1 || die "run this inside your repo clone"

  local info name_with_owner is_private default_branch
  info="$(repo_info)" || die "gh cannot see this repo. Check the origin remote and gh login"
  name_with_owner="$(echo "$info" | cut -f1)"
  is_private="$(echo "$info" | cut -f2)"
  default_branch="$(echo "$info" | cut -f3)"

  [[ "$is_private" == "true" ]] || die "${name_with_owner} is public. Release Autopilot does not run in public repos"
  [[ -z "$(git status --porcelain)" ]] || die "working tree is not clean. Commit or stash first"

  echo "ok: ${name_with_owner} is private, default branch ${default_branch}, tree clean"
  echo "next, in LaunchDarkly (signed in as the member who will open PRs):"
  echo "  1. Automations: $(automations_url)"
  echo "     Confirm ${name_with_owner} is mapped to your project, auto-flagging on, auto-releasing off."
  echo "  2. Your GitHub identity is connected (Authorize GitHub on the GitHub App integration)."
  echo "Then run: prove-setup.sh baseline"
}

cmd_baseline() {
  need gh; need git
  [[ ! -e "$DEST" ]] || die "${DEST}/ already exists. Remove it first, or run change"
  local default_branch
  default_branch="$(repo_info | cut -f3)"
  [[ "$(git rev-parse --abbrev-ref HEAD)" == "$default_branch" ]] || die "switch to ${default_branch} first"

  # Copy the hello-world sample into a subdirectory so it does not touch your files.
  cp -R "$SAMPLE" "$DEST"
  git add "$DEST"
  git commit -m "801-start-here: hello-world baseline"
  git push origin "HEAD:${default_branch}"
  echo "ok: baseline pushed to ${default_branch}. Next: prove-setup.sh change"
}

cmd_change() {
  need gh; need git
  [[ -f "${DEST}/greeting.py" ]] || die "no baseline. Run prove-setup.sh baseline first"
  local default_branch
  default_branch="$(repo_info | cut -f3)"
  git diff --quiet && git diff --cached --quiet || die "working tree is not clean"
  git rev-parse --verify --quiet "$BRANCH" >/dev/null && die "branch ${BRANCH} exists. Delete it, or push it and open the PR by hand"

  git switch -c "$BRANCH"
  # The patch changes ${DEST}/greeting.py to a time-of-day greeting.
  git apply "$PATCH" || die "patch did not apply. Is the baseline unchanged?"
  git add "$DEST"
  git commit -m "${PR_TITLE}"
  git push -u origin "$BRANCH"

  # Open a non-draft PR. Release Autopilot skips drafts unless someone comments @launchdarkly plan.
  local url
  url="$(gh pr create --base "$default_branch" --head "$BRANCH" \
    --title "$PR_TITLE" \
    --body "801-start-here proof PR. Release Autopilot should analyze this change when the PR opens.")"
  echo "ok: opened ${url}"
  echo "Wait up to about 10 minutes, then run: prove-setup.sh verify"
}

cmd_verify() {
  need gh
  local pr number sha name_with_owner checks comments
  pr="$(gh pr view "$BRANCH" --json number,url,isDraft,headRefOid -q '[.number,.url,(.isDraft|tostring),.headRefOid] | @tsv')" \
    || die "no PR for ${BRANCH}. Run prove-setup.sh change first"
  number="$(echo "$pr" | cut -f1)"
  sha="$(echo "$pr" | cut -f4)"
  name_with_owner="$(repo_info | cut -f1)"
  echo "PR: $(echo "$pr" | cut -f2)  (draft: $(echo "$pr" | cut -f3))"

  checks="$(gh api "repos/${name_with_owner}/commits/${sha}/check-runs" \
    --jq '.check_runs[] | select(.name | test("LaunchDarkly")) | "\(.name): \(.status) \(.conclusion // "")"')"
  if [[ -z "$checks" ]]; then
    echo "No LaunchDarkly check yet. Wait a few minutes and run verify again."
  else
    echo "$checks"
  fi

  comments="$(gh api "repos/${name_with_owner}/issues/${number}/comments" \
    --jq '.[] | select(.body | test("LaunchDarkly")) | .body' | head -c 600 || true)"
  if [[ -n "$comments" ]]; then
    echo "--- LaunchDarkly comment (first 600 chars) ---"
    echo "$comments"
  fi

  echo
  echo "Proof is complete when the check and a plan comment appear."
  echo "Auto-flagging creates a flag only after someone comments on the PR: @launchdarkly approve flag"
  echo "Run that by hand; this script never approves."
}

case "${1:-}" in
  preflight) cmd_preflight ;;
  baseline)  cmd_baseline ;;
  change)    cmd_change ;;
  verify)    cmd_verify ;;
  *) die "usage: prove-setup.sh preflight|baseline|change|verify" ;;
esac
