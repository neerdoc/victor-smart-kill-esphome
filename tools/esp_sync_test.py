#!/usr/bin/env python3
"""Minimal ESP8266 ROM sync test, independent of esptool.

Usage:  <python> esp_sync_test.py /dev/cu.usbserial-XXXX [baud]
Put the chip in download mode first (GPIO0 low at power-up, boot mode:(1,x)).
A working link prints response frames starting with 'c0 01 08'.
"""
import sys
import time

import serial

port = sys.argv[1]
if len(sys.argv) > 2:
    bauds = [int(b) for b in sys.argv[2:]]
else:
    # sweep: slow -> fast
    bauds = [9600, 14400, 19200, 28800, 38400, 57600, 74880, 115200]

# SLIP-framed SYNC command: dir=0x00, cmd=0x08, len=36, chk=0,
# payload = 07 07 12 20 + 32 x 0x55
payload = bytes([0x07, 0x07, 0x12, 0x20]) + b"\x55" * 32
packet = bytes([0x00, 0x08]) + len(payload).to_bytes(2, "little") + b"\x00" * 4 + payload
frame = b"\xc0" + packet + b"\xc0"
# frame time at the slowest rate is ~48 ms; give replies time to arrive
WAIT = 0.25

summary = []
for baud in bauds:
    ser = serial.Serial(port, baud, timeout=0.05)
    ser.dtr = False  # adapter DTR/RTS aren't wired, keep them idle anyway
    ser.rts = False
    time.sleep(0.1)
    ser.reset_input_buffer()

    print(f"\n=== {baud} baud ===")
    got = b""
    for attempt in range(1, 7):
        ser.write(frame)
        ser.flush()
        time.sleep(WAIT)
        data = ser.read(512)
        if data:
            got += data
            print(f"attempt {attempt}: {len(data)} bytes: {data.hex(' ')}")
        else:
            print(f"attempt {attempt}: no response")
    ser.close()

    if b"\xc0\x01\x08" in got:
        verdict = "CLEAN SYNC REPLY"
    elif got:
        verdict = "bytes, but garbled"
    else:
        verdict = "silence"
    summary.append((baud, verdict))
    # the ROM locks onto the first baud it detects; a new rate needs a reset
    if verdict != "silence" and baud != bauds[-1]:
        print("(ROM may now be locked to this rate - results for later rates are only valid after a re-boot into download mode)")

print("\nSUMMARY")
for baud, verdict in summary:
    print(f"  {baud:>6}: {verdict}")