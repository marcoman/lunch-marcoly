#!/usr/bin/env bash
# 801-hello-app: prove your private repo is ready for Release Autopilot.
#
# Run from inside a clone of YOUR private repo:
#   prove-setup.sh preflight   check gh/git, private repo, clean tree, and where to look in LaunchDarkly
#   prove-setup.sh baseline    copy the app into 801-hello-app/ and push it to the default branch
#   prove-setup.sh change      branch, apply the settings-page patch, push, and open a non-draft PR
#   prove-setup.sh verify      read the LaunchDarkly check and bot comment on that PR
#   prove-setup.sh flag status|on|off
#                              read or change the flag that the app's code uses (REST API)
#   prove-setup.sh reset [--yes] [--delete-flag]
#                              put your repo back to the state before baseline, so you can start over
#
# Environment variables (see the README for what each one is for):
#   LD_PROJECT_KEY      your LaunchDarkly project key (preflight, flag, reset)
#   LD_ENVIRONMENT_KEY  environment for flag on/off/status. Default: test. Use the same environment as LD_SDK_KEY
#   LD_ACCESS_TOKEN     API access token for flag and reset --delete-flag. Falls back to LD_API_ACCESS_TOKEN
#   LD_SDK_KEY          server-side SDK key. Read by the app you run, not by this script
#   NO_COLOR            set it to any value to turn off bold and color in the output
#
# Release Autopilot runs only in private repos, and it reads a PR when the PR
# opens, reopens, or is marked ready. A push to an open PR does not start a new run.
#
# Docs: https://launchdarkly.com/docs/home/release-autopilot/setup
# Docs: https://launchdarkly.com/docs/home/release-autopilot/faq

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SAMPLE="${HERE}/app"
# Later examples reuse this script. 802-classification/scripts/classify.sh sets the LAB_*
# variables below to open a different change on its own branch. Without them, this is 801.
PATCH="${LAB_PATCH:-${HERE}/patches/settings-page.patch}"
# The folder in your repo and the branch carry the lab's example number (801),
# so you can match what you see in GitHub to this folder in lunch-marcoly.
DEST="801-hello-app"
BRANCH="${LAB_BRANCH:-801-settings-page}"
PR_TITLE="${LAB_PR_TITLE:-Add a settings page}"
PR_BODY="${LAB_PR_BODY:-801-hello-app proof PR. Adds a settings page that saves choices to a file. Release Autopilot should analyze this change when the PR opens.}"
# The flag key is not fixed. resolve_flag_key reads it from the app's code, which is the
# key the approved plan named.
FLAG_KEY=""

# Repository guidance for Release Autopilot. It goes in a .launchdarkly directory at your
# repo root and tells Release Autopilot to read the SDK key from LD_SDK_KEY.
GUIDANCE_SRC="${HERE}/guidance/801-hello-app.md"
GUIDANCE_DEST=".launchdarkly/801-hello-app.md"

# One virtual environment shared by every example in the 80 series, at the 80 folder root.
VENV="$(cd "${HERE}/.." && pwd)/.venv"

# Terminal emphasis. Bold and color codes appear only when the output goes to a terminal,
# and NO_COLOR turns them off (https://no-color.org). Piped output stays plain text.
if [[ -t 1 && -z "${NO_COLOR:-}" ]]; then
  B=$'\033[1m'; Y=$'\033[1;33m'; G=$'\033[1;32m'; I=$'\033[92m'; N=$'\033[0m'
else
  B=""; Y=""; G=""; I=""; N=""
fi
# field LABEL TEXT: a bold, padded label, then the text. The GitHub status lines use it.
field() { printf '%s%-11s%s %s\n' "$B" "$1" "$N" "$2"; }
# hl TEXT: a phrase the reader must type or paste, in bold yellow.
hl() { printf '%s%s%s' "$Y" "$1" "$N"; }
# inst LINE: a numbered instruction, in light green, for light text on a dark background.
inst() { printf '%s%s%s\n' "$I" "$1" "$N"; }
# cmd TEXT: a paste-command inside an inst line. Yellow, then back to the instruction color.
cmd() { printf '%s%s%s' "$Y" "$1" "$I"; }

die() { echo "error: $*" >&2; exit 1; }

need() { command -v "$1" >/dev/null 2>&1 || die "$1 is required"; }

# The flag key is whatever the approved plan named, and the app's code uses it. Read it from
# the variation() call in 801-hello-app/server.py in your repo, so the toggle matches the code
# that runs. Run this from your private repo clone.
resolve_flag_key() {
  need python3
  local file="${DEST}/server.py" keys count
  [[ -f "$file" ]] || die "no ${file} here. Run this from your private repo clone, on a branch or commit that has the gate"
  keys="$(python3 "${HERE}/scripts/flag_key.py" "$file")" || die "could not read ${file}"
  count="$(printf '%s' "$keys" | grep -c . || true)"
  case "$count" in
    0) die "found no flag key in ${file}: no variation() call, or its key is built at run time. Has the gate been merged and pulled?" ;;
    1) FLAG_KEY="$keys" ;;
    *) die "more than one flag key in ${file}: $(printf '%s' "$keys" | tr '\n' ' '). This script handles one flag" ;;
  esac
}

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
  inst "  1. Automations: $(automations_url)"
  inst "     Confirm ${name_with_owner} is mapped to your project and auto-flagging is on."
  inst "     Leave auto-releasing off for now. It needs a default flag release plan first (a later example)."
  inst "  2. Your GitHub identity is connected (Authorize GitHub on the GitHub App integration)."
  echo "Then run: prove-setup.sh baseline"
}

cmd_baseline() {
  need gh; need git
  [[ ! -e "$DEST" && ! -e "$GUIDANCE_DEST" ]] || die "${DEST}/ or ${GUIDANCE_DEST} already exists. Run prove-setup.sh reset first, or run change"
  local default_branch
  default_branch="$(repo_info | cut -f3)"
  [[ "$(git rev-parse --abbrev-ref HEAD)" == "$default_branch" ]] || die "switch to ${default_branch} first"

  # Copy the sample app into a subdirectory so it does not touch your files.
  cp -R "$SAMPLE" "$DEST"
  # Release Autopilot reads this guidance. It names LD_SDK_KEY as the SDK key variable,
  # so the code Release Autopilot writes later matches the docs.
  mkdir -p "$(dirname "$GUIDANCE_DEST")"
  cp "$GUIDANCE_SRC" "$GUIDANCE_DEST"
  git add "$DEST" "$GUIDANCE_DEST"
  # app/deltas.py finds this commit by its exact subject. Everything after it shows in the
  # app's Code tab. If you change the subject, change BASELINE_SUBJECT in deltas.py too.
  git commit -m "801-hello-app: login, hello, and logout baseline"
  git push origin "HEAD:${default_branch}"
  echo "ok: baseline pushed to ${default_branch}."
  echo "Try the app (optional): python3 ${DEST}/server.py, then open http://127.0.0.1:18010 and log in as demo / demo"
  echo "Check the baseline (optional, no network): cd ${DEST} && python3 -m unittest test_server"
  echo "Next: prove-setup.sh change"
}

cmd_change() {
  need gh; need git
  [[ -f "${DEST}/server.py" ]] || die "no baseline. Run prove-setup.sh baseline first"
  local default_branch
  default_branch="$(repo_info | cut -f3)"
  git diff --quiet && git diff --cached --quiet || die "working tree is not clean"
  git rev-parse --verify --quiet "$BRANCH" >/dev/null && die "branch ${BRANCH} exists. Delete it, or push it and open the PR by hand"

  git switch -c "$BRANCH"
  # In 801 the patch adds a /settings page to ${DEST}/server.py: a new screen that writes data to a
  # file. Release Autopilot treats new user-facing paths and data writes as reasons to recommend a flag.
  git apply "$PATCH" || die "patch did not apply. Is the baseline unchanged?"
  git add "$DEST"
  git commit -m "${PR_TITLE}"
  git push -u origin "$BRANCH"

  # Open a non-draft PR. Release Autopilot skips drafts unless someone comments @launchdarkly plan.
  local url
  url="$(gh pr create --base "$default_branch" --head "$BRANCH" \
    --title "$PR_TITLE" \
    --body "$PR_BODY")"
  echo "ok: opened ${url}"
  echo
  echo "${B}What happens next:${N}"
  if grep -q "requirements.txt" "$PATCH"; then
    inst "  0. This PR also adds requirements.txt, which lists the LaunchDarkly SDK. You install it later, after the flag exists."
  fi
  inst "  1. GitHub tells the LaunchDarkly GitHub App that a PR opened."
  inst "  2. The app adds a LaunchDarkly check to the PR. It starts as in_progress."
  inst "  3. Release Autopilot reads your diff, then posts a comment with its plan."
  inst "  4. The check moves to completed/success. The whole run can take up to about 10 minutes."
  echo "${B}Run:${N} ${LAB_VERIFY_HINT:-prove-setup.sh verify}   (repeat it until the check completes)"
}

cmd_verify() {
  need gh
  local pr number sha name_with_owner checks comments
  pr="$(gh pr view "$BRANCH" --json number,url,isDraft,headRefOid -q '[.number,.url,(.isDraft|tostring),.headRefOid] | @tsv')" \
    || die "no PR for ${BRANCH}. Run prove-setup.sh change first"
  number="$(echo "$pr" | cut -f1)"
  sha="$(echo "$pr" | cut -f4)"
  name_with_owner="$(repo_info | cut -f1)"
  field "PR:" "$(echo "$pr" | cut -f2)  (draft: $(echo "$pr" | cut -f3))"

  # GitHub check runs report two fields: status (queued, in_progress, completed)
  # and, once completed, conclusion (success, neutral, failure, ...).
  # The "none" placeholders keep tab-separated fields from collapsing when read.
  checks="$(gh api "repos/${name_with_owner}/commits/${sha}/check-runs" \
    --jq '.check_runs[] | select(.name | test("LaunchDarkly")) | [.name, .status, (.conclusion // "none"), (.output.title // "none")] | @tsv')"

  local analysis_done="no"
  if [[ -z "$checks" ]]; then
    field "check:" "none yet"
    field "meaning:" "GitHub has not heard from the LaunchDarkly app. This can take a minute or two."
    echo "  next: wait, then run verify again. If it stays empty for 10 minutes, see the README table."
  else
    local cname cstatus cconclusion ctitle
    while IFS=$'\t' read -r cname cstatus cconclusion ctitle; do
      field "check:" "$cname"
      field "status:" "$cstatus"
      field "conclusion:" "$cconclusion"
      field "title:" "$ctitle"
      case "$cstatus" in
        queued|in_progress)
          field "meaning:" "LaunchDarkly is analyzing the PR. Normal for up to about 10 minutes. Run verify again." ;;
        completed)
          case "$cconclusion" in
            success)
              # Only the Analysis check means the PR was analyzed. "Account connection"
              # succeeding just means GitHub reaches the LaunchDarkly app.
              if [[ "$cname" == *Analysis* ]]; then
                analysis_done="yes"
                field "meaning:" "${G}the analysis finished. Your setup works. Read the comment below for the result.${N}"
              else
                field "meaning:" "the GitHub connection works. Analysis is a separate check; wait for it to finish."
              fi ;;
            *)
              field "meaning:" "the check finished without success. Read the title above and the README table." ;;
          esac ;;
        *)
          field "meaning:" "unexpected status. Open the PR on GitHub and read the check details." ;;
      esac
      echo
    done <<< "$checks"
  fi

  # Pick the comments by who wrote them, not by what they say. The plan names the product
  # only in lowercase links (app.launchdarkly.com), and your own "@launchdarkly approve flag"
  # reply would match a text search. The bot's login is launchdarkly[bot].
  # "none" means the plan recommended no flag. "flag" means it recommended one. "pending" means
  # the comment is not here yet, or its wording is one we have not classified.
  local plan="pending"
  comments="$(gh api "repos/${name_with_owner}/issues/${number}/comments" \
    --jq '.[] | select(.user.login | test("^launchdarkly"; "i")) | .body' | head -c 600 || true)"
  if [[ -n "$comments" ]]; then
    echo "${B}--- LaunchDarkly comment (first 600 chars) ---${N}"
    echo "$comments"
    echo "${B}----------------------------------------------${N}"
    if echo "$comments" | grep -qi "suggests no changes"; then
      plan="none"
      field "meaning:" "Release Autopilot analyzed the change and chose not to recommend a flag."
      echo "  This is a valid result and proves setup. Release Autopilot favors no flag for small,"
      echo "  low-risk changes."
      echo "  $(hl '@launchdarkly approve flag') does not apply. Approve creates the flag a plan recommended,"
      echo "  and this plan recommended none, so there is nothing to approve."
      echo "  To ask for a flag anyway, comment on the PR with your reason. That starts a new analysis:"
      echo "    $(hl '@launchdarkly replan this change needs its own flag')"
    elif echo "$comments" | grep -qi "Feature flag recommended"; then
      plan="flag"
      field "meaning:" "Release Autopilot recommends a flag. Approve is the human step that creates it."
    fi
  elif [[ "$analysis_done" == "yes" ]]; then
    echo "The check succeeded but no LaunchDarkly comment was found. Open the PR on GitHub and look for the plan."
  fi

  echo
  echo "${B}Proof is complete${N} when the ${B}LaunchDarkly / Analysis${N} check shows completed/success."
  case "$plan" in
    none)
      echo "Nothing to approve, and nothing to install. The finished check is the result." ;;
    flag)
      echo "Creating the flag takes a human: comment $(hl '@launchdarkly approve flag')"
      echo "Run that by hand; this script never approves."
      echo
      echo "${B}Next steps, after you approve:${N}"
      inst "  1. Comment $(cmd '@launchdarkly approve flag') on the PR."
      inst "     LaunchDarkly creates the flag named in the plan (off) and pushes one commit that gates the page."
      inst "  2. Click Merge pull request on GitHub. Not Squash and merge. That keeps your commit and LaunchDarkly's"
      inst "     apart, so the app's Code tab shows two changes."
      inst "  3. In your clone: git switch main && git pull   (this brings in the gated code)"
      inst "  4. From your private repo clone, install the SDK into the shared 80-series venv (the venv lives in lunch-marcoly):"
      inst "       python3 -m venv ${VENV} && ${VENV}/bin/pip install -r ${DEST}/requirements.txt"
      inst "  5. Run the app:  ${VENV}/bin/python ${DEST}/server.py"
      inst "  6. To see the page: export LD_SDK_KEY (server-side, for the environment you will toggle), then turn the flag on:"
      inst "       prove-setup.sh flag on     (needs LD_ACCESS_TOKEN and LD_PROJECT_KEY; or use the LaunchDarkly UI)"
      inst "     Restart the app and log in again." ;;
    *)
      echo "If the plan recommends a flag, comment $(hl '@launchdarkly approve flag'). That creates the flag the plan named."
      echo "If the plan says it suggests no changes, there is nothing to approve. Ask with $(hl '@launchdarkly replan') and a reason."
      echo "Run either by hand; this script never approves." ;;
  esac
}

# --- LaunchDarkly REST API helpers (used by flag and reset) -------------------------------
# LaunchDarkly: feature flag REST API. https://launchdarkly.com/docs/api/feature-flags
# Authenticate with an API access token (not the SDK key): https://launchdarkly.com/docs/guides/api/rest-api

# Require the token and project key, and settle the environment. The token is never printed.
ld_require_env() {
  need curl; need python3
  LD_TOKEN="${LD_ACCESS_TOKEN:-${LD_API_ACCESS_TOKEN:-}}"
  [[ -n "$LD_TOKEN" ]] || die "set LD_ACCESS_TOKEN to a LaunchDarkly API access token (or LD_API_ACCESS_TOKEN)"
  : "${LD_PROJECT_KEY:?set LD_PROJECT_KEY to your LaunchDarkly project key}"
  LD_ENV="${LD_ENVIRONMENT_KEY:-test}"
}

# ld_call METHOD PATH [BODY [CONTENT_TYPE]]. Sets LD_CODE (HTTP status) and LD_OUT (response file).
ld_call() {
  local method="$1" path="$2" body="${3:-}" ctype="${4:-application/json}"
  local url="${LD_API_HOST:-https://app.launchdarkly.com}/api/v2${path}"
  LD_OUT="$(mktemp)"
  local args=(-sS -o "$LD_OUT" -w '%{http_code}' -X "$method" -H "Authorization: ${LD_TOKEN}")
  if [[ -n "$body" ]]; then
    args+=(-H "Content-Type: ${ctype}" --data "$body")
  fi
  LD_CODE="$(curl "${args[@]}" "$url")" || die "could not reach ${url}"
}

# Turn an unexpected HTTP status into a plain message.
ld_fail() {
  case "$LD_CODE" in
    401) die "LaunchDarkly rejected the token (401). Check LD_ACCESS_TOKEN" ;;
    403) die "the token is not allowed to do this (403). It needs writer access to the project" ;;
    404) die "not found (404): flag ${FLAG_KEY}, project ${LD_PROJECT_KEY}, or environment ${LD_ENV}. The key comes from ${DEST}/server.py. If the flag does not exist yet, approve it on the PR first" ;;
    *)   die "LaunchDarkly returned ${LD_CODE}: $(head -c 300 "$LD_OUT")" ;;
  esac
}

# Print "on" or "off" for the flag in the chosen environment.
ld_flag_state() {
  ld_call GET "/flags/${LD_PROJECT_KEY}/${FLAG_KEY}?env=${LD_ENV}"
  [[ "$LD_CODE" == "200" ]] || ld_fail
  python3 - "$LD_OUT" "$LD_ENV" <<'PY' || die "environment ${LD_ENV} not found on flag ${FLAG_KEY}. Check LD_ENVIRONMENT_KEY"
import json, sys
try:
    data = json.load(open(sys.argv[1]))
    print("on" if data["environments"][sys.argv[2]]["on"] else "off")
except (KeyError, ValueError):
    sys.exit(1)
PY
}

cmd_flag() {
  local action="${1:-}"
  case "$action" in
    status|on|off) ;;
    *) die "usage: prove-setup.sh flag status|on|off" ;;
  esac
  resolve_flag_key
  ld_require_env

  # The flag and the SDK key must be in the same environment. LD_ENVIRONMENT_KEY is shared with
  # other labs, so a value left in your shell can point this at the wrong environment. Say which one.
  echo "project: ${LD_PROJECT_KEY}   environment: ${LD_ENV}   flag: ${FLAG_KEY} (from ${DEST}/server.py)"

  if [[ "$action" != "status" ]]; then
    # LaunchDarkly: semantic patch turns a flag on or off in one environment.
    # https://launchdarkly.com/docs/api/feature-flags/patch-feature-flag
    local kind="turnFlagOn"
    [[ "$action" == "off" ]] && kind="turnFlagOff"
    ld_call PATCH "/flags/${LD_PROJECT_KEY}/${FLAG_KEY}" \
      "{\"environmentKey\":\"${LD_ENV}\",\"comment\":\"801-hello-app: flag ${action}\",\"instructions\":[{\"kind\":\"${kind}\"}]}" \
      "application/json; domain-model=launchdarkly.semanticpatch"
    [[ "$LD_CODE" == "200" ]] || ld_fail
  fi

  # Read the state in its own statement so a failure stops the script. A failure inside
  # $(...) used as an echo argument would be swallowed.
  local state
  state="$(ld_flag_state)"
  echo "${FLAG_KEY} in ${LD_ENV}: ${state}"
  if [[ "$action" != "status" ]]; then
    echo "The Settings link should appear or go within a few seconds, with no reload. If it does not, check that the app was started with LD_SDK_KEY set to the ${LD_ENV} environment's server-side key."
  fi
}

# Every branch the lab may have made: this example's, plus the 802 variants that classify.sh opens.
lab_branches() {
  {
    echo "$BRANCH"
    git for-each-ref --format='%(refname:short)' 'refs/heads/802-*'
    git ls-remote --heads origin '802-*' | sed 's|.*refs/heads/||'
  } | sort -u
}

# Put the repo back to the state before baseline, so you can start over.
# Safe by default: it adds one commit to the default branch and never rewrites history.
cmd_reset() {
  need gh; need git
  local yes="no" delete_flag="no" arg
  for arg in "$@"; do
    case "$arg" in
      --yes) yes="yes" ;;
      --delete-flag) delete_flag="yes" ;;
      *) die "unknown option ${arg}. Usage: prove-setup.sh reset [--yes] [--delete-flag]" ;;
    esac
  done

  gh auth status >/dev/null 2>&1 || die "run: gh auth login"
  git rev-parse --is-inside-work-tree >/dev/null 2>&1 || die "run this inside your repo clone"
  [[ -z "$(git status --porcelain)" ]] || die "working tree is not clean. Commit or stash first"

  local info name_with_owner default_branch
  info="$(repo_info)" || die "gh cannot see this repo. Check the origin remote and gh login"
  name_with_owner="$(echo "$info" | cut -f1)"
  default_branch="$(echo "$info" | cut -f3)"
  # Read the flag key from the code before anything is removed. Run reset on the branch that has
  # the gate, or on the default branch after the PR is merged.
  if [[ "$delete_flag" == "yes" ]]; then resolve_flag_key; ld_require_env; fi

  echo "This resets ${name_with_owner} to the state before ${DEST}:"
  echo "  - close any open PR from ${BRANCH} (and from any 802- branch), and delete those branches on GitHub and locally"
  echo "  - remove ${DEST}/ and ${GUIDANCE_DEST} from ${default_branch} in one new commit"
  echo "  - delete leftover local files in ${DEST}/ (saved settings, caches)"
  if [[ "$delete_flag" == "yes" ]]; then
    echo "  - DELETE the flag ${FLAG_KEY} (from ${DEST}/server.py) in LaunchDarkly project ${LD_PROJECT_KEY}. This cannot be undone"
  else
    echo "The flag is not touched. Add --delete-flag to delete the flag the app's code uses, or remove it in the LaunchDarkly UI."
  fi

  if [[ "$yes" != "yes" ]]; then
    [[ -t 0 ]] || die "not a terminal. Pass --yes to run without a prompt"
    local answer
    read -r -p "Type yes to continue: " answer
    [[ "$answer" == "yes" ]] || die "cancelled. Nothing was changed"
  fi

  git switch "$default_branch" >/dev/null 2>&1 || true
  [[ "$(git rev-parse --abbrev-ref HEAD)" == "$default_branch" ]] || die "could not switch to ${default_branch}"
  git pull --ff-only origin "$default_branch" || die "could not fast-forward ${default_branch}. Resolve that first, then run reset again"

  local pr branch
  for branch in $(lab_branches); do
    for pr in $(gh pr list --head "$branch" --state open --json number -q '.[].number'); do
      gh pr close "$pr" --comment "Closed by prove-setup.sh reset"
    done
    if git ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1; then
      git push origin --delete "$branch"
    fi
    if git rev-parse --verify --quiet "$branch" >/dev/null; then
      git branch -D "$branch"
    fi
  done

  git rm -r -q --ignore-unmatch -- "$DEST" "$GUIDANCE_DEST"
  if ! git diff --cached --quiet; then
    git commit -q -m "801-hello-app: reset to the initial state"
    git push origin "HEAD:${default_branch}"
  fi
  # git rm leaves untracked and ignored files behind (data/, __pycache__). Remove them so baseline can run again.
  rm -rf -- "$DEST"

  if [[ "$delete_flag" == "yes" ]]; then
    # LaunchDarkly: delete the flag. https://launchdarkly.com/docs/api/feature-flags/delete-feature-flag
    ld_call DELETE "/flags/${LD_PROJECT_KEY}/${FLAG_KEY}"
    case "$LD_CODE" in
      204) echo "deleted flag ${FLAG_KEY}" ;;
      404) echo "flag ${FLAG_KEY} was not found. Nothing to delete" ;;
      *)   ld_fail ;;
    esac
  fi

  echo "ok: ${name_with_owner} is back to the initial state. Run: prove-setup.sh baseline"
}

case "${1:-}" in
  preflight) cmd_preflight ;;
  baseline)  cmd_baseline ;;
  change)    cmd_change ;;
  verify)    cmd_verify ;;
  flag)      shift; cmd_flag "$@" ;;
  reset)     shift; cmd_reset "$@" ;;
  *) die "usage: prove-setup.sh preflight|baseline|change|verify|flag status|on|off|reset [--yes] [--delete-flag]" ;;
esac
