#!/usr/bin/env python3
"""Build, flash and back up the traps. Works on macOS, Linux and Windows.

  python3 trap.py setup                  once: create .venv and install ESPHome
  python3 trap.py build   TRAP [MODE]    build a firmware
  python3 trap.py program TRAP [MODE]    build and flash it
  python3 trap.py logs    TRAP           show the trap's log over Wi-Fi
  python3 trap.py backup  OUT.bin        dump the flash (keep it private)
  python3 trap.py flash   IMAGE.bin      write an image, e.g. a stock backup
  python3 trap.py sync-test              check the serial link

TRAP is --mouse or --rat. MODE is --test (wiring test), --dry-run (high
voltage off) or --freezer (dry run that reports every 15 minutes); without it
you get the live firmware. Serial commands take
--port, otherwise PORT from .env, otherwise the only USB serial adapter found.
On Windows type "py" instead of "python3".
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
VENV_PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
PYTHONS = (3, 12), (3, 16)          # what ESPHome supports: from, up to but not


def run(*cmd, env=None):
    sys.stdout.flush()
    code = subprocess.run([str(c) for c in cmd], env=env).returncode
    if code:
        sys.exit(code)


def settings():
    """PORT and BAUD from .env; real environment variables win."""
    values = {}
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.strip().startswith("#"):
                values[key.strip()] = value.split(" #")[0].strip().strip("\"'")
    values.update({k: os.environ[k] for k in ("PORT", "BAUD") if k in os.environ})
    return values


def setup():
    if not PYTHONS[0] <= sys.version_info[:2] < PYTHONS[1]:
        sys.exit("ESPHome needs Python 3.12 to 3.15; this is %d.%d. Run setup with another one."
                 % sys.version_info[:2])
    if not VENV_PYTHON.exists():
        run(sys.executable, "-m", "venv", VENV)
    run(VENV_PYTHON, "-m", "pip", "install", "-r", ROOT / "requirements.txt")
    print("Done. trap.py now uses .venv by itself; there is nothing to activate.")


def target(trap, mode):
    """Return (config, built image, extra esphome arguments, environment)."""
    env, extra = dict(os.environ), []
    name = "local-kill" if trap == "mouse" else "local-kill-rat"
    config = ROOT / ("victor-trap-esphome.yaml" if trap == "mouse" else "rat-trap.yaml")
    data = ROOT / ".esphome"
    if mode == "test":
        name = trap + "-test"
        config = ROOT / "tests" / (name + ".yaml")
        data = ROOT / "tests" / ".esphome"
    elif mode in ("dry-run", "freezer"):
        # own data dir, so these images never replace the live one
        data = ROOT / (".esphome-" + mode.replace("-", ""))
        env["ESPHOME_DATA_DIR"] = str(data)
        extra = ["-s", "hv_enabled", "0"]
        if mode == "freezer":
            extra += ["-s", "chunk_sleep", "15min", "-s", "report_cycles", "1"]
    image = data / "build" / name / ".pioenvs" / name / "firmware.factory.bin"
    return config, image, extra, env


def esphome(command, trap, mode, *more):
    config, image, extra, env = target(trap, mode)
    run(sys.executable, "-m", "esphome", *extra, command, config, *more, env=env)
    return image


def find_port(port):
    port = port or settings().get("PORT")
    if port:
        return port
    from serial.tools import list_ports
    # USB adapters only; on macOS list the call-out (cu.) devices
    ports = [p.device for p in list_ports.comports() if p.vid is not None]
    if len(ports) != 1:
        sys.exit("Found %d USB serial adapters%s - give --port or set PORT in .env"
                 % (len(ports), ": " + ", ".join(ports) if ports else ""))
    return ports[0]


def tool(script, *args):
    run(sys.executable, ROOT / "tools" / script, *args)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True, metavar="command")
    sub.add_parser("setup")
    for command in ("build", "program", "logs"):
        p = sub.add_parser(command)
        trap = p.add_mutually_exclusive_group(required=True)
        trap.add_argument("--mouse", dest="trap", action="store_const", const="mouse")
        trap.add_argument("--rat", dest="trap", action="store_const", const="rat")
        if command == "logs":
            p.add_argument("--device", help="IP address, if the name is not found")
        else:
            mode = p.add_mutually_exclusive_group()
            mode.add_argument("--test", dest="mode", action="store_const", const="test")
            mode.add_argument("--dry-run", dest="mode", action="store_const", const="dry-run")
            mode.add_argument("--freezer", dest="mode", action="store_const", const="freezer")
        if command == "program":
            p.add_argument("--port")
    for command, file_help in (("backup", "output file, outside the repo"),
                               ("flash", "image to write"), ("sync-test", None)):
        p = sub.add_parser(command)
        if file_help:
            p.add_argument("file", help=file_help)
        p.add_argument("--port")
    args = ap.parse_args()

    if args.command == "setup":
        return setup()
    if not VENV_PYTHON.exists():
        sys.exit("No .venv yet - run: %s trap.py setup" % ("py" if os.name == "nt" else "python3"))
    if Path(sys.prefix).resolve() != VENV.resolve():
        return run(VENV_PYTHON, __file__, *sys.argv[1:])      # start again inside .venv

    baud = settings().get("BAUD", "115200")
    if args.command == "build":
        print("Firmware:", esphome("compile", args.trap, args.mode))
    elif args.command == "logs":
        esphome("logs", args.trap, None, *(["--device", args.device] if args.device else []))
    elif args.command == "program":
        port = find_port(args.port)
        image = esphome("compile", args.trap, args.mode)     # never flash a stale build
        if args.mode in ("dry-run", "freezer"):
            print("*** DRY RUN: high voltage is OFF. This trap will not kill. ***")
        tool("chunked_flash.py", port, image, baud)
    elif args.command == "flash":
        tool("chunked_flash.py", find_port(args.port), args.file, baud)
    elif args.command == "backup":
        tool("chunked_reader.py", find_port(args.port), args.file, "--baud", baud)
    else:
        tool("esp_sync_test.py", find_port(args.port))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
