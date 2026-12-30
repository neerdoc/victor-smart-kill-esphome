# 🪤 Local-Kill

**Local, cloud-free ESPHome firmware for the Victor® Smart-Kill™ electronic mouse trap.**

Victor's cloud is shutting down, which bricks the "smart" half of a perfectly good
trap. Local-Kill replaces that cloud with your own Home Assistant — no account, no
servers, no internet. Catch detection, the kill cycle, battery monitoring, and
reporting all run on the trap's own ESP8266 and talk only to your LAN.

> Built as a right-to-repair project for hardware I own, to keep a working device
> out of the landfill. Not affiliated with or endorsed by Woodstream / Victor. The
> stock firmware is **not** redistributed here — this is independent firmware that
> reimplements the behavior from the hardware up.

> ✅ **Status: it works — first confirmed field kill.** The full chain — hardware wake
> on a catch, the HV kill cycle, post-shock kill confirmation, battery reporting and the
> deep-sleep heartbeat — has caught and killed a mouse in the field, not just on the bench.
>
> Still **pre-1.0 by choice.** The newest change — a short post-wake *bridge watch* that
> re-checks the plates (so a mouse that isn't shorting them at the exact wake instant still
> gets caught) — landed *after* that kill and hasn't been field-proven yet; the confirmed
> kill was on the previous build. A **1.0** tag will follow once the bridge-watch catches
> one in the field. Until then, treat it as working-but-tuning and calibrate to your own hardware.

📓 **Changelog:** notable changes are tracked in [CHANGELOG.md](CHANGELOG.md).

---

## What it does

- 🔌 **100% local** — native Home Assistant API (encrypted), no cloud, no DNS tricks.
- 🐭 **Catch detection** — hardware wake the instant the plates are bridged.
- ⚡ **Kill cycle** — the stock high-voltage shot (20 s mouse, 120 s rat) on **every** catch (always live).
- 🔋 **Battery monitoring** — gated divider read, sampled once per wake to sip power.
- 😴 **Deep sleep** — reports to HA roughly once a day, like the stock trap. The
  ESP8266 can't single-sleep beyond ~3.5 h, so it chains short ~2 h chunks (counted
  in RTC memory) and only brings up WiFi on the 12th (~24 h). Catches and the button
  wake it instantly in between via the hardware reset line.
- 🧹 **"Needs cleaning" flag + re-fire lockout** — a confirmed kill latches this flag,
  which **disarms the trap** so it won't re-zap the corpse (or inflate the count) on
  later wakes. It stays latched until you service the trap (see **Servicing** below).
- 💡 **At-a-glance LEDs** — green *breathes* while connecting, then goes *solid* once
  linked to HA; blue lights in AP/setup mode (not connected); red marks a catch that
  needs cleaning.
- 🔴 **Optional walk-by indicator** — slow red blink on an uncleaned kill, for when
  you'd rather glance at the trap than open the app.
- 🔢 **Multi-trap friendly** — the MAC is appended to the device name, so one config
  flashes to any number of traps without collisions.

## Hardware

Victor Smart-Kill, **Woodstream WEMT 2.0 REV4** board (ESP8266EX, 512 KB flash — AT25SF041).
Other revisions may differ — check your pin map before flashing.

| GPIO | Function |
|------|----------|
| 12 | Catch sense (active-low) |
| 0  | Battery-divider enable (drive low to sample; **high at boot**) |
| 13 + 2 | HV transformer drive (PWM, 230.6 Hz) |
| 14 | Green LED — breathing status (PWM) |
| 15 | Red LED — catch / needs cleaning |
| 5  | Blue LED — Wi-Fi icon, lit in AP/setup mode |
| A0 | Battery voltage (via GPIO0-gated divider) |
| 1 / 3 | Used by the board — **keep UART logging off** |

## Back up the stock firmware first

**Do this before you flash anything.** Reading the trap's entire flash to a file gives
you a one-command path back to a bone-stock trap if you change your mind or something
goes sideways — which is the whole point of feeling safe trying this.

Wire the **J1 header** exactly as in the [Flashing](#flashing) table below (3.3 V serial,
GPIO0 to GND at power-up for download mode), then dump the full chip:

```bash
# sanity check: the adapter should see the chip and print its flash size + MAC
esptool.py --port COM3 flash_id

# dump the whole 512 KB flash (0x80000) to a file — adjust the port to yours
esptool.py --port COM3 --baud 115200 read_flash 0x0 0x80000 victor-stock-backup.bin
```

Use `/dev/ttyUSB0` (Linux) or `/dev/tty.usbserial-*` (macOS) in place of `COM3`.
Dumping the whole `0x0`–`0x80000` range (not just the app) captures the bootloader and
the device's calibration/credentials, so the restore is truly complete.

**Restoring stock** is the reverse — write that same file back to `0x0`:

```bash
esptool.py --port COM3 --baud 115200 write_flash 0x0 victor-stock-backup.bin
```

A few notes:
- **Keep your backup private.** It's the stock image for *your* device and can contain its
  Wi-Fi/cloud credentials — it's for restoring your own trap, not for sharing or re-posting.
- **Check the dump before you trust it.** A 512 KB file that's all `0xFF` or all `0x00` means
  the read failed (bad wiring or not in download mode) — redo it before overwriting anything.
- Same wiring and download-mode steps apply to both the read and the write.

## Flashing

### Wiring the J1 header

![J1 flashing header pinout](images/j1-flashing-pinout.png)

J1 is the 2×3 header in the middle of the board, with a white dot beside its top-right pin.
Use a **3.3 V** USB-serial adapter (never 5 V):

| J1 pin | Connect to |
|--------|------------|
| Top-left — GPIO0 | GND while powering up (download mode) |
| Top-middle — 3V3 | Adapter 3.3 V |
| Top-right (white dot) — TX | Adapter RX |
| Bottom-middle — GND | Adapter GND |
| Bottom-right — RX | Adapter TX |
| Bottom-left | Not used |

### Steps

1. Create `secrets.yaml` next to the config:
   ```yaml
   wifi_ssid: "your-ssid"
   wifi_password: "your-wifi-password"
   ap_password: "fallback-hotspot-password"
   api_key: "<32-byte base64>"      # e.g. `openssl rand -base64 32`
   ```
2. First flash over USB-serial (the board speaks UART download; GPIO0 low at reset):
   ```bash
   python3 trap.py setup              # once
   python3 trap.py program --mouse    # or --rat
   ```
3. Add it in Home Assistant → **Settings → Devices & Services → ESPHome**. It appears
   as `local-kill-<mac>`; enter the `api_key` when prompted.
4. If Wi-Fi ever fails, the trap raises a `local-kill-setup` hotspot for reconfiguration.

> **Flash size:** this board uses a 512 KB flash (AT25SF041). That's too small for
> OTA (which needs room to stage a second image), so `board: esp01` is set and
> **updates are flashed over USB-serial**, not OTA.

> **Logs:** the board uses GPIO1/3 for its own hardware, so serial logging is
> disabled. View logs over the network via the ESPHome API instead.

> **Always live:** HV fires on every confirmed catch — there is no arm/disarm. Treat
> the trap as hot the instant it's powered: bridging the plates (a finger, a tool, a
> stray wire) will trigger the high-voltage shot. Keep it **unpowered** while assembling or
> handling, and only power it once it's placed.

### Build and flash scripts

`trap.py` builds, and flashes in small verified chunks, which copes with flaky serial
links:

```bash
python3 trap.py setup                     # once: creates .venv and installs ESPHome
python3 trap.py build --mouse             # build the trap firmware
python3 trap.py program --mouse --test    # build and flash the wiring test
python3 trap.py program --mouse           # build and flash the trap firmware
python3 trap.py program --mouse --dry-run # same firmware with the high voltage off
python3 trap.py program --mouse --freezer # dry run, reports every 15 minutes
python3 trap.py logs --mouse              # log over Wi-Fi (--device IP if not found)
```

**Dry run** is for testing catch detection, the lockout and reporting by shorting the
plates with a wire. A trap flashed this way **will not kill**. Home Assistant shows its
**Mode** as `TEST` instead of `LIVE`; flash `--mouse` again before putting it back in
service.

**Wiring test.** `--mouse --test` checks the LEDs, plates and buttons without Wi-Fi or high
voltage. Disconnect the adapter's TX/RX before testing.

| Action | LEDs |
|---|---|
| Nothing | 3 s each: blue once, green twice, red three times per second |
| Power on | all solid for 3 s |
| Reset or wake from sleep, plates clear | all flash fast for 3 s |
| 30 s without input | deep sleep, all off |
| Plates bridged | red solid |
| Input on GPIO3 changes | green solid |
| Wi-Fi button held (GPIO4) | blue solid |
| Input on GPIO1 changes | blue and green solid |

### Correcting the pin mapping

Boards differ, so run the wiring test on **each trap** before flashing the firmware.
All pins are set in `boards/mouse-wemt2-rev4.yaml`, as GPIO numbers:

| Setting | Default | Check in the wiring test |
|---|---|---|
| `pin_led_blue` | 5 | blinks in the first 3 s are blue |
| `pin_led_green` | 14 | blinks in the next 3 s are green |
| `pin_led_red` | 15 | blinks in the last 3 s are red |
| `pin_button_wifi` | 4 | holding the Wi-Fi button gives solid blue |
| `pin_plates` | 12 | bridging the plates, cage switch on, gives solid red |
| `pin_hv_a`, `pin_hv_b` | 13, 2 | **not checked**: the test keeps them off |
| `pin_batt_enable` | 0 | **not checked** |

**LEDs:** the test lights `pin_led_blue`, then `pin_led_green`, then `pin_led_red`,
so the order you should see is blue, green, red. Give each colour the pin of the turn
it lit in. For example, if you see blue, red, green, swap `pin_led_green` and
`pin_led_red`.

**Wi-Fi button:** with the current settings blue shows the button, so check the LEDs
first. If holding it lights green (GPIO3) or blue and green (GPIO1), set
`pin_button_wifi` to that pin. If nothing changes, it is on a pin the test does not watch.

After a change, run `python3 trap.py program --mouse --test` again, then flash the
firmware. If
your traps differ from each other, set the file for the trap you are about to flash.

**Plates:** if bridging them does not give solid red, do not use the firmware on that
trap until you have found the right pin.

**High voltage:** the wiring test cannot find these pins. Do not guess them; confirm
them on the board before flashing a trap with a different layout.

`--mouse` builds `victor-trap-esphome.yaml` and `--rat` builds `rat-trap.yaml`; both use the
shared `trap-common.yaml` plus a board file.

To back up a stock firmware, restore it, or check the serial link (keep dumps outside
the repo, since they can contain credentials):

```bash
python3 trap.py backup ../stock.bin
python3 trap.py flash ../stock.bin
python3 trap.py sync-test
```

**Python.** You need Python 3.12 to 3.15. `setup` installs everything into `.venv` in
this folder, and `trap.py` uses it by itself, so there is nothing to activate.

| System | Notes |
|--------|-------|
| macOS | `python3` from python.org or Homebrew. Tested. |
| Linux | Building tested (Python 3.12), flashing not. Debian/Ubuntu may need `sudo apt install python3-venv`. Serial access needs the `dialout` group (`sudo usermod -aG dialout $USER`, then log in again). |
| Windows | Type `py` instead of `python3`. Install your adapter's driver; the port is `COM3` or similar. Not tested. |

**Settings.** The serial port is found when there is one USB adapter. Otherwise give
`--port`, or copy `.env.example` to `.env` and set `PORT` (and `BAUD` if needed).

---

## Servicing (after a catch)

A confirmed kill (plates still bridged after the shock) sets **Needs cleaning** and
**latches the trap off** — it will *not* fire again on anything, so the dead mouse
isn't re-zapped every wake and the kill count stays honest. This is deliberate and
mirrors the stock trap's "needs cleaned" behavior.

Re-arming is a **physical action at the trap** (an HA button is no good here — the trap
is asleep almost all the time and only reachable for a few seconds a day). After you've
emptied the trap so the plates are clear, do either:

- Hold the trap's **Wi-Fi button**, or
- **Power-cycle** it (pop a battery and back in).

Hold the button for about a second; a quick tap can be missed. Either one, with the
plates clear, clears the lockout and re-arms. If the plates are
still bridged (body not removed) it won't clear — so you can't accidentally re-arm onto
a corpse. Until you service it, the trap stays disarmed. (The flag lives in flash, so it
survives deep sleep and battery changes.)

### Cold weather

Cold batteries may not be able to hold the load of the high voltage, so the board resets
mid-shot. To cope with this, Wi-Fi stays off during a shot, and after a reset the shot
carries on while the plates are still bridged, until the full high-voltage time has been
delivered: 20 s for a mouse trap, 120 s for a rat trap. It gives up after 60 bursts (rat:
300, `shot_attempts` in the board file). Either way a body on the plates counts as a kill.
If it gave up, **HV brownout** stays at Problem: check that the animal is dead, then change
or charge the batteries. If the plates are clear after a reset, it counts as an escape.

Tested with a mouse trap on NiMH cells in a freezer at -18 °C: **this is too cold**. All 60
bursts were cut off after 0.13 s, 7.8 of the 20 s in total, so do not rely on the trap
there. Milder cold, such as +5 °C, has not been tested; we expect it to do much better.

## Configuration knobs

In `substitutions:` at the top of `trap-common.yaml`:

| Key | Default | Meaning |
|-----|---------|---------|
| `node_name` | `local-kill` | Base device name (MAC suffix added automatically) |
| `hv_enabled` | `1` | `0` = dry run, no high voltage |
| `chunk_sleep` | `2h` | One deep-sleep chunk (keep under the ESP8266 ~3.5 h limit) |
| `report_cycles` | `12` | WiFi report every N chunks (12 × 2h ≈ 24 h) |
| `retry_sleep` | `10min` | Sleep if HA didn't connect on a report wake |
| `api_timeout` | `60s` | How long to wait for HA before retrying |
| `hv_settle` | `100ms` | Rail-settle delay after boot before the HV fire |
| `catch_window_ms` | `5000` | How long (ms) to watch the plates after a wake and fire the instant they bridge |

**Battery calibration** differs between boards, so set **Battery calibration factor**
for each trap in Home Assistant (default 6.44, `batt_factor_default`). Measure the pack
with a multimeter, then: new factor = current factor × measured volts ÷ *Battery voltage*.

**Battery type** sets the voltage range behind *Battery %*:

| Type | Cells | 100 % | 0 % |
|---|---|---|---|
| Alkaline (default) | 4 × 1.5 V | 6.0 V | 4.6 V |
| NiMH | 4 × 1.2 V | 4.8 V | 4.6 V |

NiMH voltage stays nearly flat for most of the charge, so treat its percentage as rough.

The shot itself (`hv_shot.h`) follows the waveform read out of the stock firmware,
except that the pulse width follows the calibrated battery voltage, so the battery
calibration factor matters and the battery type does not. `shot_seconds`,
`shot_v_low` and `shot_v_high` are set in the board file.

Wi-Fi is off until a shot has finished, so the radio does not load the batteries during
it; Home Assistant hears of a catch afterwards. *Shot duration* shows how long it took.

## Home Assistant entities

- **Battery voltage**, **Battery %**, **Kill total**
- **Escape total** (shots where the plates were clear afterwards)
- **Shot bursts completed**, **Shot bursts cut off** (diagnostic — the last shot's bursts)
- **Shot burst lengths** (diagnostic — HV milliseconds of every burst of the last shot, such as
  `1-3: 44 0 10000`; a long list arrives in several parts, all kept in the sensor's history)
- **Shot HV time**, **Last cut-off burst ran**, **Shot reset reason** (diagnostic — how long the
  high voltage ran, to about 22 ms, and what the chip reported after a reset)
- **Plates bridged** (binary), **Needs cleaning** (binary, Problem), **Status** (binary, connectivity)
- **Status LED** (green light — breathes while connecting, solid once linked to HA)
- **Wake reason** (diagnostic text — Scheduled / Catch / Button / Power on)
- **Mode** (diagnostic text — LIVE, or TEST when built with the high voltage off)
- **Stay awake**, **Walk-by red indicator** (switches)
- **Reset counters** (button — zeroes Kill total and Escape total; only while the trap is awake)
- **HV test 3s** (button — caution: energizes the plates)

## ⚠️ Safety

This trap generates **high voltage** to kill rodents, and this firmware is **always
live** — any confirmed catch energizes the plates, there is no arm/disarm. Keep it
**unpowered** until it's fully assembled and placed, keep fingers clear, and don't
bench-fire it near anything conductive. The HV test button energizes the plates on
demand too. You are responsible for operating your own hardware safely.

## License

MIT for the config and docs in this repo. Victor® and Smart-Kill™ are trademarks of
Woodstream Corporation; this project is independent and unaffiliated.
