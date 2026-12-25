#!/usr/bin/env python3
"""Dump an ESP flash in small chunks over a lossy serial link. Read-only.

- Each chunk is read, then checked against the chip's own MD5 (verify-flash).
- Verified chunks are kept in <output>.parts/, so a re-run resumes.
- A lost link asks you to power-cycle the PSU, then reconnects.
- The assembled image is verified against the whole flash at the end.

Usage:
  python3 chunked_reader.py PORT OUTPUT.bin [--chip esp8266] [--baud 115200]
                            [--chunk-kb 16] [--size-kb N]

Setup: GPIO0 jumper on (download mode), plates clear, PSU on.
The dump can contain Wi-Fi/cloud credentials - keep it private.
"""
import argparse
import hashlib
import os
import re
import subprocess
import sys

CALL_TIMEOUT = 90        # s, one chunk read/verify incl. connect
PROBE_TIMEOUT = 20       # s, quick "is the stub alive?" check
RECONNECT_TIMEOUT = 180  # s, waiting for you to power-cycle
SOFT_RETRIES = 3         # failures before re-checking the link

ap = argparse.ArgumentParser(description=__doc__,
                             formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("port")
ap.add_argument("output")
ap.add_argument("--chip", default="esp8266")
ap.add_argument("--baud", default="115200")
ap.add_argument("--chunk-kb", type=int, default=16)
ap.add_argument("--size-kb", type=int, help="flash size (default: auto-detect)")
args = ap.parse_args()

chunk = args.chunk_kb * 1024
if chunk <= 0 or chunk % 4096:
    ap.error("--chunk-kb must be a multiple of 4")
if os.path.exists(args.output):
    sys.exit(f"{args.output} already exists - not overwriting a dump.")


def esptool(*cmd, attempts="1"):
    return [sys.executable, "-m", "esptool", "--chip", args.chip, "--port", args.port,
            "--before", "no-reset", "--after", "no-reset",
            "--connect-attempts", attempts, "--baud", args.baud, *cmd]


def run(cmd, timeout):
    """Return (ok, full_output)."""
    try:
        r = subprocess.run(cmd, timeout=timeout, capture_output=True, text=True)
        return r.returncode == 0, r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        return False, f"timeout after {timeout}s"


def last_line(out):
    lines = out.strip().splitlines()
    return lines[-1] if lines else ""


def connect():
    """Return flash-id output, asking for a power-cycle if the chip is silent."""
    for _ in range(6):   # a garbled stub upload just needs another go
        ok, out = run(esptool("flash-id"), PROBE_TIMEOUT)
        if ok:
            return out
    while True:
        print("\n" + "=" * 60)
        print(">>> No link (%s)." % last_line(out))
        print(">>> POWER-CYCLE THE PSU NOW (GPIO0 jumper on). Waiting for sync...")
        print("=" * 60 + "\a", flush=True)
        run(esptool("flash-id", attempts="0"), RECONNECT_TIMEOUT)
        ok, out = run(esptool("flash-id"), PROBE_TIMEOUT)
        if ok:
            print(">>> Reconnected.\n")
            return out


def matches(off, path):
    return run(esptool("verify-flash", f"0x{off:x}", path), CALL_TIMEOUT)[0]


info = connect()
if args.size_kb:
    size = args.size_kb * 1024
else:
    m = re.search(r"Detected flash size:\s*(\d+)\s*([KM])B", info)
    if not m:
        sys.exit("Could not detect the flash size - pass --size-kb.\n" + info)
    size = int(m[1]) * (1024 if m[2] == "K" else 1024 * 1024)

parts_dir = args.output + ".parts"
os.makedirs(parts_dir, exist_ok=True)
offsets = range(0, size, chunk)
print(f"Reading {size // 1024} KB in {len(offsets)} chunks of "
      f"{args.chunk_kb} KB @ {args.baud} baud")

parts = []
for i, off in enumerate(offsets):
    length = min(chunk, size - off)
    path = os.path.join(parts_dir, f"chunk_{off:06x}.bin")
    parts.append(path)
    tag = f"[{i + 1}/{len(offsets)}] 0x{off:06x}"

    # a kept chunk is re-checked, so parts left from another trap get re-read
    if os.path.exists(path) and os.path.getsize(path) == length and matches(off, path):
        print(f"{tag} already dumped, skipping")
        continue

    attempt = 0
    while True:
        attempt += 1
        print(f"{tag} attempt {attempt} ... ", end="", flush=True)
        ok, out = run(esptool("read-flash", f"0x{off:x}", f"0x{length:x}", path),
                      CALL_TIMEOUT)
        if ok and os.path.getsize(path) == length and matches(off, path):
            print("ok (read + verified)")
            break
        print("FAILED: " + ("verify mismatch" if ok else last_line(out)))
        if os.path.exists(path):
            os.remove(path)
        if attempt % SOFT_RETRIES == 0:
            connect()

image = b""
for path in parts:
    with open(path, "rb") as f:
        image += f.read()
tmp = args.output + ".tmp"
with open(tmp, "wb") as f:
    f.write(image)

print("\nFinal full-image verify ...")
for _ in range(SOFT_RETRIES):
    if matches(0, tmp):
        break
    connect()
else:
    sys.exit(f"Full verify failed. Image left in {tmp}; re-run to re-check chunks.")

os.replace(tmp, args.output)
print(f"VERIFIED: {args.output} ({len(image)} bytes)")
print("sha256 " + hashlib.sha256(image).hexdigest())
if image.count(0xFF) == len(image) or image.count(0) == len(image):
    print("WARNING: the image is blank (all 0xFF or 0x00) - check that this is right.")
