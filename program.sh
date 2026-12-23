#!/usr/bin/env bash
# Build and flash a firmware: ./program.sh --mouse | --rat [--test | --dry-run] [port]
# Setup: GPIO0 jumper on (download mode), plates clear, PSU on.
set -euo pipefail
. "$(dirname "$0")/tools/env.sh"
target=${1:-}
[ $# -eq 0 ] || shift
mode=
case "${1:-}" in --test|--dry-run) mode=$1; shift ;; esac
[ $# -le 1 ] || die "too many arguments"
case "${1:-}" in -*) die "unknown option: $1" ;; esac
select_target "$target" $mode
PORT=${1:-${PORT:-}}
if [ -z "$PORT" ]; then
  shopt -s nullglob
  ports=(/dev/cu.usbserial* /dev/ttyUSB*)
  [ ${#ports[@]} -eq 1 ] || die "found ${#ports[@]} serial adapters - give the port or set PORT in .env"
  PORT=${ports[0]}
fi
find_python
"$ROOT/build.sh" "$target" $mode   # never flash a stale build
if [ "$mode" = --dry-run ]; then echo "*** DRY RUN: high voltage is OFF. This trap will not kill. ***"; fi
exec "$PYTHON" "$ROOT/tools/chunked_flash.py" "$PORT" "$IMAGE" "$BAUD"
