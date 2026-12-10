#!/usr/bin/env bash
# 802-classification: open one of four pull requests on the 801 baseline app, and read what
# Release Autopilot decided. It stops at the verdict. Nothing here approves or creates a flag.
#
# Run from inside a clone of YOUR private repo, after the 801 `preflight` and `baseline` steps:
#   classify.sh list                 the four variants and what to expect from each
#   classify.sh posture default|low-overhead
#                                    commit repository guidance on the default branch.
#                                    "Posture" is LaunchDarkly's word for how readily the repo wants flags.
#   classify.sh open <variant>       branch, apply that variant's patch, push, and open a non-draft PR
#                                    greeting-low-overhead uses the same diff as 802-greeting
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

# E is bright cyan, for the Expect line. The numbered instructions are light green, and they
# are printed by prove-setup.sh. The two colors stay apart on a dark terminal.
if [[ -t 1 && -z "${NO_COLOR:-}" ]]; then B=$'\033[1m'; E=$'\033[1;96m'; N=$'\033[0m'; else B=""; E=""; N=""; fi

die() { echo "error: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "$1 is required"; }

VARIANTS="refactor greeting greeting-low-overhead greeting-flagged"

# One variant's facts. Sets BRANCH, PATCH, TITLE, BODY, POSTURE, EXPECT.
# EXPECT is the outcome we are testing for, and why. Both December 8, 2026 runs are recorded
# where they differed. Classification is not deterministic, so a later run can differ.
variant_info() {
  case "$1" in
    refactor)
      BRANCH="802-refactor"; PATCH="refactor"; POSTURE="default"
      TITLE="Move the nav builder out of page()"
      BODY="802-classification, variant A. A pure refactor: the nav links move into a helper. No behavior changes."
      EXPECT="not-suited. The code moves and nothing a user can see changes, so a flag would not reduce risk. Both December 8, 2026 runs said this." ;;
    greeting)
      BRANCH="802-greeting"; PATCH="greeting"; POSTURE="default"
      TITLE="Greet the user by time of day"
      BODY="802-classification, variant B1. A small visible change to the Hello page, under the default (conservative) guidance."
      EXPECT="not-suited. The Hello heading changes, and that is all: no new page and no saved data. Both December 8, 2026 runs said this." ;;
    greeting-low-overhead)
      BRANCH="802-greeting-low-overhead"; PATCH="greeting"; POSTURE="low-overhead"
      TITLE="Greet the user by time of day"
      BODY="802-classification, variant B2. The same diff as 802-greeting, opened after the guidance on the default branch set a low-overhead posture."
      EXPECT="suggested. The diff is the same as 802-greeting, and the guidance asks for a flag on any small customer-visible change. Both December 8, 2026 runs said not-suited, and the comment did not mention the guidance." ;;
    greeting-flagged)
      BRANCH="802-greeting-flagged"; PATCH="greeting-flagged"; POSTURE="default"
      TITLE="Greet the user by time of day, behind a flag"
      BODY="802-classification, variant C. The same greeting as 802-greeting, already wrapped in a check for the flag time-of-day-greeting."
      EXPECT="already-flagged, because the diff already checks a flag. The flag time-of-day-greeting is absent from LaunchDarkly. The first December 8 run said suggested. The second said already gated, with the flag still absent. The reason for the difference is not known." ;;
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

# Name the outcome from a plan comment. Wordings seen so far:
#   "suggests no changes"            not-suited
#   "Feature flag recommended"       suggested
#   "already gated" / "already flagged"   already-flagged (second run, greeting-flagged)
# reuse-existing is still unseen.
outcome_of() {
  local text
  text="$(cat)"
  if [[ -z "$text" ]]; then echo "none yet"
  elif grep -qi "suggests no changes" <<<"$text"; then echo "not-suited (no flag recommended)"
  elif grep -qi "already gated\|already flagged" <<<"$text"; then echo "already-flagged"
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
  echo "and open greeting-low-overhead. That last PR is the same diff as 802-greeting."
  echo "Posture is LaunchDarkly's word for how readily the repo wants flags. See: classify.sh posture"
}

# "Posture" is the word LaunchDarkly uses in the Release Autopilot FAQ ("What guidance can set").
# Conservative (the default) flags a change when it is risky enough. Low-overhead flags small
# customer-visible changes too. The command's only effect is which guidance file sits on the
# default branch. Print this whenever we set or confirm it, because the git output is easy to
# mistake for the whole story.
explain_posture() {
  local want="$1" branch
  branch="$(default_branch)"
  echo "Posture is LaunchDarkly's word for how readily this repository wants feature flags."
  echo "Docs: https://launchdarkly.com/docs/home/release-autopilot/faq (see \"What guidance can set\")."
  if [[ "$want" == "low-overhead" ]]; then
    echo "Low-overhead means: recommend a flag for any balanced, customer-visible change, including a small one."
    echo "The file on ${branch} is ${GUIDANCE_DEST}. Pull requests already open are not analyzed again."
    echo "Next: classify.sh open greeting-low-overhead"
    echo "That applies patches/greeting.patch, the same diff as 802-greeting. The new fact is this guidance."
    echo "We hoped that comes back suggested. Both December 8, 2026 runs came back not-suited."
  else
    echo "The default posture is conservative: recommend a flag when the change is risky enough to need one."
    echo "The file on ${branch} is ${GUIDANCE_DEST}."
  fi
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
  if [[ "$(current_posture)" == "$want" ]]; then
    echo "ok: the posture is already ${want}. Nothing to commit."
    explain_posture "$want"
    return
  fi
  cp "$source" "$GUIDANCE_DEST"
  git add "$GUIDANCE_DEST"
  git commit -q -m "802-classification: ${want} release posture"
  git push origin "HEAD:$(default_branch)"
  echo "ok: ${want} posture is on $(default_branch). That commit is the whole change."
  explain_posture "$want"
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
  echo "${B}Opening${N} ${BRANCH} from $(git rev-parse --abbrev-ref HEAD) with patches/${PATCH}.patch."
  if [[ "$v" == "greeting-low-overhead" ]]; then
    echo "This is the same diff as 802-greeting. The branch is cut after the low-overhead guidance"
    echo "is on the default branch, so Release Autopilot sees one code change and different guidance."
    echo "Posture means how readily the repo wants flags. Low-overhead asks for a flag on a small"
    echo "customer-visible change. That is why this pull request exists."
  fi
  echo "${E}Expect: ${EXPECT}${N}"
  LAB_BRANCH="$BRANCH" LAB_PATCH="${HERE}/patches/${PATCH}.patch" LAB_PR_TITLE="$TITLE" LAB_PR_BODY="$BODY" \
    LAB_VERIFY_HINT="classify.sh verify ${v}" "$PROVE" change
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
  printf '%sexpected: %s%s\n' "$E" "$EXPECT" "$N"
  echo
  echo "802 stops at this verdict. Do not approve."
  echo "@launchdarkly approve flag creates the flag a plan recommended. That is how 801 continues, and this lesson does not."
  echo "A not-suited verdict has nothing to approve. To ask for a flag anyway, comment @launchdarkly replan with a reason."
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
