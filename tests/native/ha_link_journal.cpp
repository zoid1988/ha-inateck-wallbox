#include <inateck_wallbox/ha_link_journal.hpp>
#include <cassert>
#include <cstdint>
#include <iostream>
#include <limits>

using inateck_link::HaLinkJournal;
using inateck_link::LinkSample;

int main() {
  LinkSample healthy{true, true, true, 0, 0, 100000, 70000};
  HaLinkJournal journal;
  journal.observe(0, false, healthy);
  journal.observe(50000, false, healthy);
  assert(!journal.has_connected() && !journal.outage_open());
  assert(!journal.last_gap().valid && journal.completed_outages() == 0);
  journal.observe(60000, true, healthy);
  assert(journal.has_connected());
  auto pressure = healthy;
  pressure.free_heap_bytes = 50000;
  pressure.largest_block_bytes = 20000;
  journal.observe(61000, false, pressure);
  assert(journal.outage_open() && journal.current_duration_ms() == 0);
  pressure.free_heap_bytes = 40000;
  pressure.largest_block_bytes = 10000;
  pressure.wifi_disconnects = 1;  // Callback detected a short WiFi loss between samples.
  pressure.ble_disconnects = 1;
  pressure.recent_ble_reply = false;
  journal.observe(62000, false, pressure);
  journal.observe(63000, true, healthy);
  const auto &gap = journal.last_gap();
  assert(gap.valid && gap.duration_ms == 2000);
  assert(gap.before.free_heap_bytes == 100000 && gap.after.free_heap_bytes == 100000);
  assert(gap.minimum_heap_bytes == 40000 && gap.minimum_block_bytes == 10000);
  assert(gap.wifi_loss_observed && gap.ble_loss_observed && gap.stale_ble_observed);
  assert(journal.completed_outages() == 1 && !journal.outage_open());
  journal.observe(64000, true, healthy);
  assert(journal.completed_outages() == 1);  // Repeated reports don't duplicate closure.
  journal.observe(65000, false, healthy);
  assert(journal.last_gap().duration_ms == 2000);  // Preserve the last completed event.
  journal.observe(66000, true, healthy);
  assert(journal.last_gap().duration_ms == 1000 && journal.longest_duration_ms() == 2000);
  assert(!journal.last_gap().wifi_loss_observed && !journal.last_gap().ble_loss_observed);
  assert(!journal.last_gap().stale_ble_observed);

  HaLinkJournal radio;
  radio.observe(1, true, healthy);
  auto offline = healthy;
  offline.wifi_connected = false;
  offline.ble_connected = false;
  radio.observe(2, false, offline);
  radio.observe(3, true, healthy);
  assert(radio.last_gap().wifi_loss_observed && radio.last_gap().ble_loss_observed);

  HaLinkJournal delayed;
  delayed.observe(1, true, offline);  // Subscriber state can lag a radio change.
  delayed.observe(2, false, healthy);
  delayed.observe(3, true, healthy);
  assert(delayed.last_gap().wifi_loss_observed && delayed.last_gap().ble_loss_observed);

  // Zero timestamps/durations are valid; no sentinel timestamp inference.
  HaLinkJournal zero;
  zero.observe(0, true, healthy);
  zero.observe(0, false, healthy);
  zero.observe(0, true, healthy);
  assert(zero.last_gap().valid && zero.last_gap().duration_ms == 0);

  HaLinkJournal rollover;
  constexpr auto max = std::numeric_limits<uint32_t>::max();
  rollover.observe(max - 100, true, healthy);
  rollover.observe(max - 50, false, healthy);
  rollover.observe(49, true, healthy);
  assert(rollover.last_gap().duration_ms == 100);

  HaLinkJournal long_gap;
  long_gap.observe(0, true, healthy);
  long_gap.observe(1, false, healthy);
  long_gap.observe(2100000001U, false, healthy);
  long_gap.observe(4200000001U, false, healthy);
  long_gap.observe(200000000U, false, healthy);
  assert(long_gap.current_duration_ms() == max);  // No apparent short gap after a full wrap.
  long_gap.observe(200000001U, true, healthy);
  assert(long_gap.last_gap().duration_ms == max && long_gap.longest_duration_ms() == max);

  // Repeated episodes are independent, with bounded fixed-size storage.
  HaLinkJournal repeated;
  repeated.observe(0, true, healthy);
  for (uint32_t i = 0; i < 10000; ++i) {
    repeated.observe(i * 10000 + 1, false, healthy);
    repeated.observe(i * 10000 + 1001, true, healthy);
    assert(repeated.completed_outages() == i + 1);
    assert(repeated.last_gap().duration_ms == 1000);
    assert(!repeated.last_gap().wifi_loss_observed);
  }
  std::cout << "journal_episodes=10000 device_transport=none\n";
}
