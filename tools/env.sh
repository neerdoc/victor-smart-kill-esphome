# Shared setup for the shell scripts. Source it, don't run it.
# Optional settings in .env (see .env.example): PYTHON, PORT, BAUD
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
if [ -f "$ROOT/.env" ]; then . "$ROOT/.env"; fi
BAUD=${BAUD:-115200}

die() { echo "error: $*" >&2; exit 1; }

# Python that has esptool and pyserial: by default the one esptool itself uses.
find_python() {
  if [ -z "${PYTHON:-}" ]; then
    local tool
    tool=$(command -v esptool) || die "esptool not found - install it or set PYTHON in .env"
    PYTHON=$(sed -n '1s/^#! *//p' "$tool")
    case "$PYTHON" in *python*) ;; *) PYTHON=python3 ;; esac
    PYTHON=${PYTHON#/usr/bin/env }
  fi
  "$PYTHON" -c 'import esptool, serial' 2>/dev/null ||
    die "$PYTHON lacks esptool or pyserial - set PYTHON in .env"
}

# Sets CONFIG (the yaml) and IMAGE (the built firmware): TRAP [MODE]
#   trap: --mouse | --rat
#   mode: none (live firmware), --test (wiring test), --dry-run (high voltage off)
select_target() {
  local usage="usage: $(basename "$0") --mouse | --rat [--test | --dry-run]"
  local trap node
  case "${1:-}" in
    --mouse) trap=mouse node=local-kill ;;
    --rat)   trap=rat node=local-kill-rat ;;
    *)       die "$usage" ;;
  esac
  ESPHOME_ARGS=()
  CONFIG=victor-trap-esphome.yaml
  [ $trap = rat ] && CONFIG=rat-trap.yaml
  BUILD=.esphome/build/$node
  case "${2:-}" in
    "") ;;
    --test)
      CONFIG=tests/$trap-test.yaml
      BUILD=tests/.esphome/build/$trap-test ;;
    --dry-run)
      ESPHOME_ARGS=(-s hv_enabled 0)
      # own data dir, so a dry-run image never replaces the live one
      export ESPHOME_DATA_DIR=$ROOT/.esphome-dryrun
      BUILD=.esphome-dryrun/build/$node ;;
    *) die "unknown option: $2" ;;
  esac
  CONFIG=$ROOT/$CONFIG
  IMAGE=$ROOT/$BUILD/.pioenvs/$(basename "$BUILD")/firmware.factory.bin
}
