#!/usr/bin/env bash
# Permanently delete the 902-mitigation flags, in EVERY environment of the
# project, and the segment in this one. Requires --yes.
# https://launchdarkly.com/docs/api/feature-flags/delete-feature-flag
set -euo pipefail
# shellcheck source=common.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"

# A prerequisite cannot be deleted while other flags depend on it, so it goes last.
KEYS=("${SERVICE_KEYS[@]}" "$LIMIT_KEY" "$OPERATIONS_KEY")

if [[ "${1:-}" != "--yes" ]]; then
  echo "This permanently deletes from project ${LD_PROJECT_KEY}:" >&2
  printf '  %s\n' "${KEYS[@]}" "segment ${SEGMENT_KEY} (${LD_ENVIRONMENT_KEY})" >&2
  echo "Run again with --yes to continue." >&2
  exit 1
fi

for key in "${KEYS[@]}"; do
  if exists "/flags/${LD_PROJECT_KEY}/${key}"; then
    api DELETE "/flags/${LD_PROJECT_KEY}/${key}" >/dev/null
    echo "deleted ${key}"
  fi
done
segment_path="/segments/${LD_PROJECT_KEY}/${LD_ENVIRONMENT_KEY}/${SEGMENT_KEY}"
if exists "$segment_path"; then
  api DELETE "$segment_path" >/dev/null
  echo "deleted segment ${SEGMENT_KEY}"
fi
