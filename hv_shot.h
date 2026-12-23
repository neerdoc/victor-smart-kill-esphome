#pragma once
// The high-voltage shot as the stock Victor firmware drives it (read from a stock
// dump, not measured). Both trap types use the same waveform; only the duration
// differs.
#include <Arduino.h>

#include "esphome/core/application.h"

// Stock battery percentage: (raw ADC counts - 755) * 0.39, plus a per-trap offset.
// raw is the ADC reading as 0..1. Without a reading, assume full (shortest pulse).
inline int stock_battery_percent(float raw, int offset) {
  if (!(raw > 0)) return 100;
  const int pct = static_cast<int>((raw * 1024.0f - 755.0f) * 0.39f) + offset;
  return pct < 0 ? 0 : (pct > 100 ? 100 : pct);
}

// Blocks for about `seconds`. With enabled = false (dry run) it only waits.
inline void hv_shot(uint8_t pin_a, uint8_t pin_b, int seconds, int battery_pct, bool enabled) {
  if (!enabled) {
    for (int i = 0; i < seconds * 10; i++) {
      delay(100);
      esphome::App.feed_wdt();
    }
    return;
  }
  // a fuller battery gets a shorter pulse; the period stays the same
  const uint32_t on_us = 1500 - 6 * battery_pct;
  const uint32_t off_us = 800 + 6 * battery_pct;

  for (int i = 0; i < 20; i++) {  // soft start on pin B alone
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
