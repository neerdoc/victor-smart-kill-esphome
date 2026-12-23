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

# Sets CONFIG (the yaml) and IMAGE (the built firmware) for a target flag.
# A second argument --dry-run (mouse only) builds with the high voltage off.
select_target() {
  case "${1:-}" in
    --test)  CONFIG=tests/led-test.yaml;       BUILD=tests/.esphome/build/led-test ;;
    --mouse) CONFIG=victor-trap-esphome.yaml;  BUILD=.esphome/build/local-kill ;;
    --rat)   die "there is no rat trap firmware yet" ;;
    *)       die "usage: $(basename "$0") --test | --mouse [--dry-run] | --rat" ;;
  esac
  ESPHOME_ARGS=()
  case "${2:-}" in
    "") ;;
    --dry-run)
      [ "$1" = --mouse ] || die "--dry-run only applies to --mouse"
      ESPHOME_ARGS=(-s hv_duty 0)
      # own data dir, so a dry-run image never replaces the live one
      export ESPHOME_DATA_DIR=$ROOT/.esphome-dryrun
      BUILD=.esphome-dryrun/build/local-kill ;;
    *) die "unknown option: $2" ;;
  esac
  CONFIG=$ROOT/$CONFIG
  IMAGE=$ROOT/$BUILD/.pioenvs/$(basename "$BUILD")/firmware.factory.bin
}
