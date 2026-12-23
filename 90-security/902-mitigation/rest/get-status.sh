#!/usr/bin/env bash
# Show what each 902-mitigation flag serves by default. Read only.
# https://launchdarkly.com/docs/api/feature-flags/get-feature-flag
set -euo pipefail
# shellcheck source=common.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"

for key in "$OPERATIONS_KEY" "${SERVICE_KEYS[@]}" "$LIMIT_KEY"; do
  flag_json "$key" | jq -r --arg env "$LD_ENVIRONMENT_KEY" '
    .variations as $v | .environments[$env] as $e
    | "\(.key): \(if $e.on then "on" else "OFF" end), default \(
        if $e.fallthrough.rollout
        then [$e.fallthrough.rollout.variations[] | "\($v[.variation].value) \(.weight / 1000)%"] | join(" / ")
        else $v[$e.fallthrough.variation].value end
      ), off \($v[$e.offVariation].value), rules \($e.rules // [] | length)"'
done
