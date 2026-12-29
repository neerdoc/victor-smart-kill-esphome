#pragma once
// The high-voltage shot as the stock Victor firmware drives it (read from a stock
// dump, not measured). Both trap types use the same waveform; only the duration
// differs.
#include <Arduino.h>

#include "esphome/core/application.h"

// On-time of the main pulse: 1500 us at v_low or less, 900 us at v_high or more,
// linear in between. Without a reading, assume full (shortest pulse).
inline uint32_t shot_on_us(float volts, float v_low, float v_high) {
  if (!(volts > 0)) return 900;
  float level = (volts - v_low) / (v_high - v_low);
  level = level < 0 ? 0 : (level > 1 ? 1 : level);
  return static_cast<uint32_t>(1500 - 600 * level);
}

// Progress of the running burst, to see how far it got if the board resets. It is kept
// in the unused flash sector after the firmware: a word can be written there quickly,
// without an erase, and it survives a loss of power.
inline uint32_t shot_log_addr() { return (ESP.getSketchSize() + 0xFFF) & ~0xFFFu; }

inline void shot_log_erase() {
  if (shot_log_addr() < 0x7B000) ESP.flashEraseSector(shot_log_addr() / 0x1000);  // settings follow
}

inline void shot_log_write(int slot, uint32_t ms) {
  if (shot_log_addr() < 0x7B000 && slot < 1024) ESP.flashWrite(shot_log_addr() + 4 * slot, &ms, 4);
}

// HV milliseconds reached by the logged burst, or -1 if nothing is logged.
inline int shot_log_read() {
  int last = -1;
  for (int slot = 0; slot < 1024; slot++) {
    uint32_t ms;
    if (!ESP.flashRead(shot_log_addr() + 4 * slot, &ms, 4) || ms > 11000) break;  // erased or torn
    last = ms;
  }
  return last;
}

// How long each burst of the last shot ran, one word per burst in the next sector.
inline uint32_t shot_list_addr() { return shot_log_addr() + 0x1000; }

inline void shot_list_erase() {
  if (shot_list_addr() < 0x7B000) ESP.flashEraseSector(shot_list_addr() / 0x1000);
}

inline void shot_list_write(int burst, uint32_t ms) {
  if (shot_list_addr() < 0x7B000 && burst >= 0 && burst < 1024) ESP.flashWrite(shot_list_addr() + 4 * burst, &ms, 4);
}

// The next part of the list, such as "1-3: 44 0 10000", short enough for a Home
// Assistant state (255 characters). Advances `next`; `count` is the number of bursts.
inline std::string shot_list_part(int &next, int count) {
  const int first = next;
  std::string values;
  while (next < count) {
    uint32_t ms;
    if (!ESP.flashRead(shot_list_addr() + 4 * next, &ms, 4) || ms > 11000) ms = 0;  // cut before the first entry
    const std::string value = " " + std::to_string(ms);
    if (values.size() + value.size() > 240) break;  // leaves room for the numbers in front
    values += value;
    next++;
  }
  return std::to_string(first + 1) + "-" + std::to_string(next) + ":" + values;
}

// Blocks for about `seconds`. With enabled = false (dry run) it only waits.
// record = log the HV time delivered as it goes (the log must be erased first). It is
// counted in cycles, 230 = 1000 ms, so a burst of `seconds` ends at seconds * 1000.
inline void hv_shot(uint8_t pin_a, uint8_t pin_b, int seconds, uint32_t on_us, bool soft_start, bool enabled,
                    bool record = false) {
  if (record) shot_log_write(0, 0);
  if (!enabled) {
    for (int i = 0; i < seconds * 10; i++) {
      delay(100);
      if (record) shot_log_write(i + 1, (i + 1) * 100);
      esphome::App.feed_wdt();
    }
    return;
  }
  const uint32_t off_us = 2300 - on_us;  // the period stays the same

  for (int i = 0; soft_start && i < 20; i++) {  // pin B alone, at the start of a shot
    digitalWrite(pin_b, HIGH);
    delay(1);
    digitalWrite(pin_b, LOW);
    delay(1);
  }
  for (int i = 0; i < seconds * 230; i++) {  // 230 cycles of ~4.3 ms = 1 s
    digitalWrite(pin_b, HIGH);
    delay(1);
    digitalWrite(pin_b, LOW);
    delay(1);
    digitalWrite(pin_b, HIGH);
    digitalWrite(pin_a, HIGH);
    delayMicroseconds(on_us);
    digitalWrite(pin_b, LOW);
    digitalWrite(pin_a, LOW);
    delayMicroseconds(off_us);
    if (record && i % 5 == 4) shot_log_write(i / 5 + 1, (i + 1) * 1000 / 230);  // every ~22 ms
    esphome::App.feed_wdt();
  }
}
