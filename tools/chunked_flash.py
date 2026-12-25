#!/usr/bin/env python3
"""Write an ESP8266 image in small chunks over a lossy serial link.

- Never moves to the next chunk until the current one is written AND verified.
- Tells corrupted packets (stub alive -> just retry) apart from a dead stub
  (chip reset -> asks you to power-cycle the PSU, then reconnects).
- Skips chunks whose flash content already matches, so a re-run resumes.
- Every esptool call has a timeout; nothing hangs silently.

Usage:
  python3 chunked_flash.py /dev/cu.usbserial-XXXX firmware.bin [baud] [chunk_kb]

Setup: GPIO0 jumper on (download mode), plates clear, PSU on.
"""
import os
import subprocess
import sys
import tempfile
import time

port = sys.argv[1]
image = sys.argv[2]
baud = sys.argv[3] if len(sys.argv) > 3 else "115200"
chunk = int(sys.argv[4]) * 1024 if len(sys.argv) > 4 else 16 * 1024
assert chunk % 4096 == 0, "chunk size must be a multiple of 4 KB (flash sector)"

WRITE_TIMEOUT = 90       # s, one chunk write incl. connect
PROBE_TIMEOUT = 20       # s, quick "is the stub alive?" check
RECONNECT_TIMEOUT = 180  # s, waiting for you to power-cycle
SOFT_RETRIES = 3         # corrupted-packet retries before re-checking the link


def esptool(*args, attempts="1"):
    return [sys.executable, "-m", "esptool", "--chip", "esp8266", "--port", port,
            "--before", "no-reset", "--after", "no-reset",
            "--connect-attempts", attempts, "--baud", baud, *args]


def run(cmd, timeout, stream=False):
    """Return (ok, last_line). stream=True shows esptool output live."""
    try:
        if stream:
            r = subprocess.run(cmd, timeout=timeout)
            return r.returncode == 0, ""
        r = subprocess.run(cmd, timeout=timeout, capture_output=True, text=True)
        lines = (r.stdout + r.stderr).strip().splitlines()
        return r.returncode == 0, (lines[-1] if lines else "")
    except subprocess.TimeoutExpired:
        return False, f"timeout after {timeout}s"


def is_soft_error(msg):
    """Packet corrupted but stub still answering -> retry immediately."""
    m = msg.lower()
    return ("checksum" in m or "data length" in m or "bad data" in m
            or "invalid head" in m or "invalid packet" in m)


def quick_probe():
    """Probe the link. A checksum error during stub upload means the ROM is
    alive and only that upload got garbled, so retry silently a few times."""
    msg = ""
    for _ in range(6):
        ok, msg = run(esptool("flash-id"), PROBE_TIMEOUT)
        if ok:
            return True, msg
        if not is_soft_error(msg):
            return False, msg
    return False, msg


def ensure_alive():
    """Make sure a flasher stub is running; ask for a power-cycle only if the
    chip really stopped answering."""
    ok, msg = quick_probe()
    if ok:
        return
    while True:
        print("\n" + "=" * 60)
        print(">>> Link lost (%s)." % msg)
        print(">>> POWER-CYCLE THE PSU NOW (GPIO0 jumper on). Waiting for sync...")
        print("=" * 60 + "\a", flush=True)
        ok, _ = run(esptool("flash-id", attempts="0"), RECONNECT_TIMEOUT, stream=True)
        if ok:
            print(">>> Reconnected, stub running.\n")
            return
        # stub upload can itself hit a checksum error: ROM is alive, retry quietly
        ok, msg = quick_probe()
        if ok:
            print(">>> Reconnected, stub running.\n")
            return


def chunk_matches(off, path):
    ok, _ = run(esptool("verify-flash", f"0x{off:x}", path), WRITE_TIMEOUT)
    return ok


data = open(image, "rb").read()
n = (len(data) + chunk - 1) // chunk
print(f"{image}: {len(data)} bytes -> {n} chunks of {chunk // 1024} KB @ {baud} baud")
tmpdir = tempfile.mkdtemp(prefix="chunks_")

ensure_alive()
t0 = time.time()

for i in range(n):
    off = i * chunk
    part = data[off:off + chunk]
    path = os.path.join(tmpdir, f"chunk_{off:06x}.bin")
    with open(path, "wb") as f:
        f.write(part)
    tag = f"[{i + 1}/{n}] 0x{off:06x}"

    if chunk_matches(off, path):
        print(f"{tag} already correct, skipping")
        continue

    attempt = soft = 0
    while True:
        attempt += 1
        print(f"{tag} attempt {attempt} ... ", end="", flush=True)
        ok, msg = run(esptool("write-flash", f"0x{off:x}", path), WRITE_TIMEOUT)
        if ok:
            print("ok (written + hash verified)")
            break
        print("FAILED: " + msg)
        if is_soft_error(msg) and soft < SOFT_RETRIES:
            soft += 1          # stub alive, packet garbled: retry straight away
            continue
        soft = 0
        ensure_alive()         # dead stub / hang / repeated errors: check link

print(f"\nAll {n} chunks written in {time.time() - t0:.0f}s. Final full-image verify ...")
while True:
    ok, msg = run(esptool("verify-flash", "0x0", image), WRITE_TIMEOUT)
    if ok:
        print("VERIFIED.\n\nDone: remove the GPIO0 jumper, keep the plates clear, power-cycle.")
        break
    print("verify failed: " + msg)
    if not is_soft_error(msg) and "verif" in msg.lower():
        sys.exit("Flash content differs from image - re-run the script; it rewrites only bad chunks.")
    ensure_alive()