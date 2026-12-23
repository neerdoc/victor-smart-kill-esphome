#!/usr/bin/env bash
# Build a firmware: ./build.sh --test | --mouse | --rat
set -euo pipefail
. "$(dirname "$0")/tools/env.sh"
select_target "${1:-}"
esphome compile "$CONFIG"
echo "Firmware: $IMAGE"
