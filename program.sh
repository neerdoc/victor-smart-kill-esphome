#!/usr/bin/env bash
# Build and flash a firmware: ./program.sh --test | --mouse | --rat [port]
# Setup: GPIO0 jumper on (download mode), plates clear, PSU on.
set -euo pipefail
. "$(dirname "$0")/tools/env.sh"
select_target "${1:-}"
PORT=${2:-${PORT:-}}
if [ -z "$PORT" ]; then
  shopt -s nullglob
  ports=(/dev/cu.usbserial* /dev/ttyUSB*)
  [ ${#ports[@]} -eq 1 ] || die "found ${#ports[@]} serial adapters - give the port or set PORT in .env"
  PORT=${ports[0]}
fi
find_python
"$(dirname "$0")/build.sh" "$1"      # never flash a stale build
exec "$PYTHON" "$ROOT/tools/chunked_flash.py" "$PORT" "$IMAGE" "$BAUD"
