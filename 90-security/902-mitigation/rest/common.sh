#!/usr/bin/env bash
# Shared LaunchDarkly REST helpers for 902-mitigation. Needs curl and jq.
# https://launchdarkly.com/docs/guides/api/rest-api
set -euo pipefail

: "${LD_API_HOST:=https://app.launchdarkly.com}"
: "${LD_API_VERSION:=20240415}"

for name in LD_API_ACCESS_TOKEN LD_PROJECT_KEY LD_ENVIRONMENT_KEY; do
  if [[ -z "${!name:-}" ]]; then
    echo "error: ${name} is required" >&2
    exit 1
  fi
done

OPERATIONS_KEY="bank-operations-enabled"
LIMIT_KEY="transfer-approval-limit"
SEGMENT_KEY="large-customers"
SERVICE_KEYS=(auth-service-mode xfer-service-mode acct-service-mode
  rpt-service-mode ai-service-mode log-service-mode)
SEMANTIC_PATCH="Content-Type: application/json; domain-model=launchdarkly.semanticpatch"

# api METHOD PATH [curl args...]: prints the body, or fails with the API's message.
api() {
  local method="$1" path="$2" out code
  shift 2
  out="$(curl -sS -w $'\n%{http_code}' -X "$method" "${LD_API_HOST}/api/v2${path}" \
    -H "Authorization: ${LD_API_ACCESS_TOKEN}" \
    -H "LD-API-Version: ${LD_API_VERSION}" "$@")" || return 1
  code="${out##*$'\n'}"
  if [[ "$code" -ge 400 ]]; then
    echo "LaunchDarkly API error ${code} on ${method} ${path}: ${out%$'\n'*}" >&2
    return 1
  fi
  printf '%s\n' "${out%$'\n'*}"
}

# exists PATH: true on 200, false on 404, and stops the script on anything else.
exists() {
  local code
  code="$(curl -sS -o /dev/null -w '%{http_code}' "${LD_API_HOST}/api/v2$1" \
    -H "Authorization: ${LD_API_ACCESS_TOKEN}" \
    -H "LD-API-Version: ${LD_API_VERSION}")"
  case "$code" in
    200) return 0 ;;
    404) return 1 ;;
    *) echo "error: LaunchDarkly API returned ${code} for $1" >&2; exit 1 ;;
  esac
}

# patch_flag KEY INSTRUCTIONS_JSON
patch_flag() {
  api PATCH "/flags/${LD_PROJECT_KEY}/$1" -H "$SEMANTIC_PATCH" \
    -d "$(jq -n --arg env "$LD_ENVIRONMENT_KEY" --argjson steps "$2" \
      '{environmentKey: $env, comment: "902-mitigation: baseline", instructions: $steps}')" >/dev/null
}

flag_json() {
  api GET "/flags/${LD_PROJECT_KEY}/$1?env=${LD_ENVIRONMENT_KEY}"
}
