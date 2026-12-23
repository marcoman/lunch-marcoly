#!/usr/bin/env bash
# Create the segment and eight flags for 902-mitigation, and set the baseline:
# operations enabled, every service on normal. Safe to run again.
# Keywords: feature flags, prerequisites, segments, semantic patch
# https://launchdarkly.com/docs/api/feature-flags/post-feature-flag
# https://launchdarkly.com/docs/home/flags/prereqs
set -euo pipefail
# shellcheck source=common.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"

if ! exists "/projects/${LD_PROJECT_KEY}/environments/${LD_ENVIRONMENT_KEY}"; then
  echo "error: no environment \"${LD_ENVIRONMENT_KEY}\" in project \"${LD_PROJECT_KEY}\"" >&2
  exit 1
fi

# ensure_flag KEY NAME DESCRIPTION VARIATIONS_JSON OFF_INDEX. Variation 0 is the default.
ensure_flag() {
  if exists "/flags/${LD_PROJECT_KEY}/$1"; then
    echo "  $1 exists"
    return
  fi
  api POST "/flags/${LD_PROJECT_KEY}" -H "Content-Type: application/json" \
    -d "$(jq -n --arg key "$1" --arg name "$2" --arg text "$3" --argjson variations "$4" --argjson off "$5" '{
      key: $key, name: $name, description: $text, temporary: false,
      tags: ["resiliencebank", "902-mitigation"],
      variations: $variations,
      defaults: {onVariation: 0, offVariation: $off}
    }')" >/dev/null
  echo "  $1 created"
}

# baseline KEY OFF_INDEX [EXTRA_INSTRUCTIONS_JSON]
baseline() {
  local steps
  steps="$(flag_json "$1" | jq --argjson off "$2" --argjson extra "${3:-[]}" '[
    {kind: "turnFlagOn"},
    {kind: "updateOffVariation", variationId: .variations[$off]._id},
    {kind: "updateFallthroughVariationOrRollout", variationId: .variations[0]._id}
  ] + $extra')"
  patch_flag "$1" "$steps"
}

echo "Segment"
segment_path="/segments/${LD_PROJECT_KEY}/${LD_ENVIRONMENT_KEY}"
if ! exists "${segment_path}/${SEGMENT_KEY}"; then
  api POST "$segment_path" -H "Content-Type: application/json" \
    -d "$(jq -n --arg key "$SEGMENT_KEY" '{
      key: $key, name: "Large customers",
      description: "Large and VIP customers of ResilienceBank (902-mitigation).",
      tags: ["resiliencebank", "902-mitigation"]
    }')" >/dev/null
fi
if [[ "$(api GET "${segment_path}/${SEGMENT_KEY}" | jq '.rules // [] | length')" == "0" ]]; then
  api PATCH "${segment_path}/${SEGMENT_KEY}" -H "$SEMANTIC_PATCH" \
    -d "$(jq -n --arg env "$LD_ENVIRONMENT_KEY" '{
      environmentKey: $env, comment: "902-mitigation: match by tier",
      instructions: [{kind: "addRule", clauses: [{
        contextKind: "customer", attribute: "tier", op: "in", values: ["large", "vip"], negate: false
      }]}]
    }')" >/dev/null
fi
echo "  ${SEGMENT_KEY} ready"

echo "Flags"
ensure_flag "$OPERATIONS_KEY" "Bank operations enabled" \
  "Prerequisite of every ResilienceBank service flag. Turn it OFF for an emergency stop." \
  '[{"value": true, "name": "Enabled"}, {"value": false, "name": "Emergency stop"}]' 1
baseline "$OPERATIONS_KEY" 1
enabled_id="$(flag_json "$OPERATIONS_KEY" | jq -r '.variations[0]._id')"

for key in "${SERVICE_KEYS[@]}"; do
  service="$(tr '[:lower:]' '[:upper:]' <<<"${key%%-*}")"
  ensure_flag "$key" "${service} service mode" \
    "How the ${service} service operates. The off variation must stay emergency: an unmet prerequisite serves it." \
    '[{"value": "normal", "name": "Normal"}, {"value": "degraded", "name": "Degraded"}, {"value": "emergency", "name": "Emergency"}]' 2
  prerequisite="$(flag_json "$key" | jq --arg env "$LD_ENVIRONMENT_KEY" --arg parent "$OPERATIONS_KEY" --arg id "$enabled_id" '
    (if any(.environments[$env].prerequisites[]?; .key == $parent)
      then "updatePrerequisite" else "addPrerequisite" end) as $kind
    | [{kind: $kind, key: $parent, variationId: $id}]')"
  baseline "$key" 2 "$prerequisite"
done

ensure_flag "$LIMIT_KEY" "Transfer approval limit" \
  "While XFER is degraded, transfers at or above this amount wait for approval." \
  '[{"value": 1000, "name": "Standard"}, {"value": 500, "name": "Tightened"}]' 1
rule="$(flag_json "$LIMIT_KEY" | jq --arg env "$LD_ENVIRONMENT_KEY" --arg segment "$SEGMENT_KEY" '
  if any(.environments[$env].rules[]?.clauses[]?; .op == "segmentMatch" and (.values | index($segment)))
  then []
  else [{kind: "addRule", description: "Large customers", variationId: .variations[1]._id,
         clauses: [{contextKind: "", attribute: "", op: "segmentMatch", values: [$segment], negate: false}]}]
  end')"
baseline "$LIMIT_KEY" 1 "$rule"

echo "Done. Operations are enabled and every service serves normal."
