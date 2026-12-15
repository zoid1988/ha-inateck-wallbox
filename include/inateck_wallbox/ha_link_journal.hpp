#pragma once

#include <algorithm>
#include <cstdint>
#include <limits>

namespace inateck_link {

// Diagnostic observations only: no payloads, identifiers, timers, storage or I/O.
struct LinkSample {
  bool wifi_connected{false};
  bool ble_connected{false};
  bool recent_ble_reply{false};
  uint32_t wifi_disconnects{0};
  uint32_t ble_disconnects{0};
  uint32_t free_heap_bytes{0};
  uint32_t largest_block_bytes{0};
};

struct HaGap {
  bool valid{false};
  uint32_t duration_ms{0};
  LinkSample before{};
  LinkSample after{};
  uint32_t minimum_heap_bytes{0};
  uint32_t minimum_block_bytes{0};
  bool wifi_loss_observed{false};
  bool ble_loss_observed{false};
  bool stale_ble_observed{false};
};

class HaLinkJournal {
 public:
  // Sample an actual HA state subscriber, not any authenticated/logging client.
  // Polling interval and callback counters determine what can be observed.
  void observe(uint32_t now, bool ha_subscribed, const LinkSample &sample) {
    const uint32_t delta = sampled_ ? uint32_t(now - previous_tick_) : 0;
    previous_tick_ = now;
    sampled_ = true;
    if (open_)
      current_.duration_ms = add_saturated_(current_.duration_ms, delta);

    if (ha_subscribed) {
      if (open_) {
        accumulate_(sample);
        current_.after = sample;
        current_.valid = true;
        last_ = current_;
        longest_ms_ = std::max(longest_ms_, current_.duration_ms);
        completed_ = add_saturated_(completed_, 1);
        open_ = false;
      }
      established_ = true;
      last_good_ = sample;
      return;
    }
    // A boot without HA is not a disconnect from a previously working session.
    if (!established_)
      return;
    if (!open_) {
      current_ = HaGap{};
      current_.before = last_good_;
      current_.wifi_loss_observed = !last_good_.wifi_connected;
      current_.ble_loss_observed = !last_good_.ble_connected;
      current_.stale_ble_observed = !last_good_.recent_ble_reply;
      current_.minimum_heap_bytes = sample.free_heap_bytes;
      current_.minimum_block_bytes = sample.largest_block_bytes;
      open_ = true;
    }
    accumulate_(sample);
  }

  bool has_connected() const { return established_; }
  bool outage_open() const { return open_; }
  uint32_t current_duration_ms() const { return open_ ? current_.duration_ms : 0; }
  uint32_t longest_duration_ms() const {
    return open_ ? std::max(longest_ms_, current_.duration_ms) : longest_ms_;
  }
  uint32_t completed_outages() const { return completed_; }
  const HaGap &last_gap() const { return last_; }

 private:
  static uint32_t add_saturated_(uint32_t a, uint32_t b) {
    const auto maximum = std::numeric_limits<uint32_t>::max();
    return b > maximum - a ? maximum : a + b;
  }
  void accumulate_(const LinkSample &sample) {
    current_.minimum_heap_bytes = std::min(current_.minimum_heap_bytes, sample.free_heap_bytes);
    current_.minimum_block_bytes = std::min(current_.minimum_block_bytes, sample.largest_block_bytes);
    current_.wifi_loss_observed |= !sample.wifi_connected ||
        sample.wifi_disconnects != current_.before.wifi_disconnects;
    current_.ble_loss_observed |= !sample.ble_connected ||
        sample.ble_disconnects != current_.before.ble_disconnects;
    current_.stale_ble_observed |= !sample.recent_ble_reply;
  }
  bool sampled_{false};
  bool established_{false};
  bool open_{false};
  uint32_t previous_tick_{0};
  uint32_t completed_{0};
  uint32_t longest_ms_{0};
  LinkSample last_good_{};
  HaGap current_{};
  HaGap last_{};
};

}  // namespace inateck_link
