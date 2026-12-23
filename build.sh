#!/usr/bin/env bash
# Build a firmware: ./build.sh --test | --mouse [--dry-run] | --rat
set -euo pipefail
. "$(dirname "$0")/tools/env.sh"
select_target "$@"
esphome ${ESPHOME_ARGS[@]+"${ESPHOME_ARGS[@]}"} compile "$CONFIG"
echo "Firmware: $IMAGE"
