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

// Blocks for about `seconds`. With enabled = false (dry run) it only waits.
inline void hv_shot(uint8_t pin_a, uint8_t pin_b, int seconds, uint32_t on_us, bool soft_start, bool enabled) {
  if (!enabled) {
    for (int i = 0; i < seconds * 10; i++) {
      delay(100);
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
    esphome::App.feed_wdt();
  }
}
