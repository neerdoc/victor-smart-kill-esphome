#!/usr/bin/env bash
# Run a tool with the right Python: tools/run.sh chunked_reader.py PORT OUT.bin
set -euo pipefail
. "$(dirname "$0")/env.sh"
[ $# -ge 1 ] || die "usage: tools/run.sh SCRIPT.py [args]"
find_python
script=$ROOT/tools/$1
shift
exec "$PYTHON" "$script" "$@"
