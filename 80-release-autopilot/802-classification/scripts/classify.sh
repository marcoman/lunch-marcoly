#!/usr/bin/env bash
# 802-classification: open one of four pull requests on the 801 baseline app, and read what
# Release Autopilot decided. It stops at the verdict. Nothing here approves or creates a flag.
#
# Run from inside a clone of YOUR private repo, after the 801 `preflight` and `baseline` steps:
#   classify.sh list                 the four variants and what to expect from each
#   classify.sh posture default|low-overhead
#                                    set the release posture in the repo guidance, on the default branch
#   classify.sh open <variant>       branch, apply that variant's patch, push, and open a non-draft PR
#   classify.sh verify <variant>     read the checks and Release Autopilot's comment, and name the outcome
#   classify.sh verdicts             one line per 802 pull request: its outcome
#
# Variants: refactor | greeting | greeting-low-overhead | greeting-flagged
#
# Release Autopilot reads a PR when it opens, reopens, or is marked ready. A push to an open
# PR does not start a new analysis. It reads guidance when it analyzes, so the posture must be
# set BEFORE you open the PR you want it to apply to. `open` checks that for you.
#
# This is a thin wrapper. The git and gh work is 801-hello-app/scripts/prove-setup.sh, which
# takes the branch, patch, and title from LAB_* variables.
#
# LaunchDarkly: Release Autopilot (feature flag recommendations on pull requests, steered by
# repo guidance files). Docs: https://launchdarkly.com/docs/home/release-autopilot/faq

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"   # 802-classification/
SERIES="$(cd "${HERE}/.." && pwd)"
PROVE="${SERIES}/801-hello-app/scripts/prove-setup.sh"
GUIDANCE_DEFAULT="${SERIES}/801-hello-app/guidance/801-hello-app.md"
GUIDANCE_LOW="${HERE}/guidance/801-hello-app-low-overhead.md"
GUIDANCE_DEST=".launchdarkly/801-hello-app.md"
APP="801-hello-app"

if [[ -t 1 && -z "${NO_COLOR:-}" ]]; then B=$'\033[1m'; N=$'\033[0m'; else B=""; N=""; fi

die() { echo "error: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "$1 is required"; }

VARIANTS="refactor greeting greeting-low-overhead greeting-flagged"

# One variant's facts. Sets BRANCH, PATCH, TITLE, BODY, POSTURE, EXPECT.
# EXPECT is what Release Autopilot usually says. Classification is not deterministic.
variant_info() {
  case "$1" in
    refactor)
      BRANCH="802-refactor"; PATCH="refactor"; POSTURE="default"
      TITLE="Move the nav builder out of page()"
      BODY="802-classification, variant A. A pure refactor: the nav links move into a helper. No behavior changes."
      EXPECT="not-suited, with high confidence. Nothing in production would notice." ;;
    greeting)
      BRANCH="802-greeting"; PATCH="greeting"; POSTURE="default"
      TITLE="Greet the user by time of day"
      BODY="802-classification, variant B1. A small visible change to the Hello page, under the default (conservative) guidance."
      EXPECT="usually no flag, with lower confidence. A small visible change is borderline." ;;
    greeting-low-overhead)
      BRANCH="802-greeting-low-overhead"; PATCH="greeting"; POSTURE="low-overhead"
      TITLE="Greet the user by time of day"
      BODY="802-classification, variant B2. The same diff as B1, opened after the guidance set a low-overhead posture."
      EXPECT="suggested. The only difference from B1 is the guidance." ;;
    greeting-flagged)
      BRANCH="802-greeting-flagged"; PATCH="greeting-flagged"; POSTURE="default"
      TITLE="Greet the user by time of day, behind a flag"
      BODY="802-classification, variant C. The same greeting, already wrapped in a flag check in the diff."
      EXPECT="already-flagged. The diff already checks a flag." ;;
    *) die "unknown variant '$1'. Use one of: ${VARIANTS}" ;;
  esac
}

# The posture currently in the working tree's guidance file: low-overhead or default.
current_posture() {
  if [[ -f "$GUIDANCE_DEST" ]] && grep -qi "release posture" "$GUIDANCE_DEST"; then echo "low-overhead"; else echo "default"; fi
}

default_branch() { gh repo view --json defaultBranchRef -q .defaultBranchRef.name; }

# Start from a clean, current default branch, which is where every variant branches from.
on_default_branch() {
  [[ -z "$(git status --porcelain)" ]] || die "working tree is not clean. Commit or stash first"
  local branch
  branch="$(default_branch)"
  git switch "$branch" >/dev/null 2>&1 || die "could not switch to ${branch}"
  git pull --ff-only origin "$branch" >/dev/null || die "could not fast-forward ${branch}"
}

# Name the outcome from a plan comment. Only two wordings are known so far: "Feature flag
# recommended" (suggested) and "suggests no changes" (not-suited). The comments for
# already-flagged and reuse-existing are captured in the calibration run, then added here.
outcome_of() {
  local text
  text="$(cat)"
  if [[ -z "$text" ]]; then echo "none yet"
  elif grep -qi "suggests no changes" <<<"$text"; then echo "not-suited (no flag recommended)"
  elif grep -qi "Feature flag recommended" <<<"$text"; then echo "suggested"
  else echo "not recognized yet. Read the comment, and see the README on calibration"; fi
}

# The first Release Autopilot comment on a pull request, by its author: launchdarkly[bot].
plan_comment() {
  gh api "repos/{owner}/{repo}/issues/${1}/comments" \
    --jq '[.[] | select(.user.login | test("^launchdarkly"; "i"))] | first | .body // empty'
}

cmd_list() {
  echo "${B}802-classification variants${N} (the guidance posture must match before you open each one)"
  local v
  for v in $VARIANTS; do
    variant_info "$v"
    printf '\n%s%s%s   branch %s, posture %s\n  expect: %s\n' "$B" "$v" "$N" "$BRANCH" "$POSTURE" "$EXPECT"
  done
  echo
  echo "Order: open refactor, greeting, and greeting-flagged under the default posture. Then run"
  echo "  classify.sh posture low-overhead"
  echo "and open greeting-low-overhead. Classification is not deterministic; see the README if one differs."
}

cmd_posture() {
  need gh; need git
  local want="${1:-}" source
  case "$want" in
    default) source="$GUIDANCE_DEFAULT" ;;
    low-overhead) source="$GUIDANCE_LOW" ;;
    *) die "usage: classify.sh posture default|low-overhead" ;;
  esac
  [[ -d "$APP" ]] || die "no ${APP}/ here. Run this from your private repo clone, after the 801 baseline step"
  on_default_branch
  if [[ "$(current_posture)" == "$want" ]]; then echo "ok: the posture is already ${want}. Nothing to commit"; return; fi
  cp "$source" "$GUIDANCE_DEST"
  git add "$GUIDANCE_DEST"
  git commit -q -m "802-classification: ${want} release posture"
  git push origin "HEAD:$(default_branch)"
  echo "ok: ${want} posture is on $(default_branch)."
  echo "Pull requests opened from now on are analyzed under it. Open ones are not analyzed again."
}

cmd_open() {
  need gh; need git
  local v="${1:-}"; [[ -n "$v" ]] || die "usage: classify.sh open <variant>"
  variant_info "$v"
  [[ -f "${APP}/server.py" ]] || die "no baseline. Run prove-setup.sh baseline first"
  on_default_branch
  if [[ "$(current_posture)" != "$POSTURE" ]]; then
    die "the guidance posture is $(current_posture), and ${v} needs ${POSTURE}. Run: classify.sh posture ${POSTURE}"
  fi
  LAB_BRANCH="$BRANCH" LAB_PATCH="${HERE}/patches/${PATCH}.patch" LAB_PR_TITLE="$TITLE" LAB_PR_BODY="$BODY" \
    LAB_VERIFY_HINT="classify.sh verify ${v}" "$PROVE" change
  echo
  echo "${B}Expect:${N} ${EXPECT}"
  echo "It is a judgment call, so it can differ. That is part of the lesson."
}

cmd_verify() {
  need gh
  local v="${1:-}"; [[ -n "$v" ]] || die "usage: classify.sh verify <variant>"
  variant_info "$v"
  LAB_BRANCH="$BRANCH" "$PROVE" verify || true
  local number
  number="$(gh pr view "$BRANCH" --json number -q .number 2>/dev/null)" || return 0
  echo
  printf '%s%-9s%s %s\n' "$B" "outcome:" "$N" "$(plan_comment "$number" | outcome_of)"
  printf '%s%-9s%s %s\n' "$B" "expected:" "$N" "$EXPECT"
}

cmd_verdicts() {
  need gh
  printf '%s%-28s %-5s %-7s %s%s\n' "$B" "branch" "PR" "state" "outcome" "$N"
  local number branch state
  gh pr list --state all --limit 50 --json number,headRefName,state \
    --jq '.[] | select(.headRefName | startswith("802-")) | [.number, .headRefName, .state] | @tsv' |
    sort -t$'\t' -k1,1n |
    while IFS=$'\t' read -r number branch state; do
      printf '%-28s #%-4s %-7s %s\n' "$branch" "$number" "$state" "$(plan_comment "$number" | outcome_of)"
    done
}

case "${1:-}" in
  list)     cmd_list ;;
  posture)  shift; cmd_posture "$@" ;;
  open)     shift; cmd_open "$@" ;;
  verify)   shift; cmd_verify "$@" ;;
  verdicts) cmd_verdicts ;;
  *) die "usage: classify.sh list | posture default|low-overhead | open <variant> | verify <variant> | verdicts" ;;
esac
