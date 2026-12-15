#include <inateck_wallbox/ble_write_gate.hpp>
#include <cassert>
#include <cstdint>
#include <iostream>
#include <limits>

using inateck_link::BleWriteGate;

int main() {
  BleWriteGate gate;
  assert(gate.begin(0) == 0);  // No transmission before a BLE connection.
  gate.connected();
  const auto first = gate.begin(0);  // millis()==0 is a valid start time.
  assert(first != 0 && gate.busy());
  assert(gate.owns(first) && !gate.owns(0) && !gate.owns(first + 1));
  assert(gate.begin(1) == 0);  // A second writer cannot overlap the first.
  assert(!gate.complete(0, 2));
  assert(!gate.complete(first + 1, 2));
  assert(gate.busy());
  assert(!gate.expire(3000));  // Exact boundary is allowed.
  assert(gate.complete(first, 3000));
  assert(!gate.owns(first));
  assert(!gate.complete(first, 3000));  // Duplicate callback cannot release new work.

  const auto timed_out = gate.begin(5000);
  assert(timed_out != 0);
  assert(!gate.complete(timed_out, 8001));  // Late completion itself detects timeout.
  assert(gate.quarantined() && gate.timeouts() == 1);
  assert(gate.take_recovery_request());
  assert(!gate.take_recovery_request());
  assert(!gate.expire(9000));
  assert(gate.begin(10000) == 0);  // Timer cleanup alone cannot start more writes.
  gate.disconnected();
  assert(gate.quarantined());
  assert(gate.begin(10001) == 0);
  gate.connected();
  assert(!gate.quarantined() && !gate.busy());
  const auto after_reconnect = gate.begin(11000);
  assert(after_reconnect != timed_out);
  assert(!gate.complete(timed_out, 11001));  // Prior connection's callback is stale.
  assert(gate.busy());
  assert(gate.complete(after_reconnect, 11002));

  gate.valid_frame(0);
  assert(gate.has_frame() && gate.frame_age_ms(100) == 100);
  const auto cancelled = gate.begin(12000);
  gate.disconnected();
  assert(!gate.has_frame() && !gate.complete(cancelled, 12001));
  gate.connected();
  assert(!gate.has_frame());  // Old telemetry cannot make a new link fresh.
  const auto repaired_before_tick = gate.begin(15000);
  assert(repaired_before_tick != 0);
  assert(gate.expire(18001));
  gate.disconnected();
  gate.connected();
  assert(!gate.take_recovery_request());  // Already repaired; don't reconnect again.

  // Both transmission deadlines and frame ages cross the millis() rollover.
  constexpr auto max = std::numeric_limits<uint32_t>::max();
  const auto rollover = gate.begin(max - 1000);
  assert(!gate.expire(1999));
  assert(gate.complete(rollover, 1999));
  gate.valid_frame(max - 100);
  assert(gate.frame_age_ms(49) == 150);
  const auto expired_rollover = gate.begin(max - 1000);
  assert(gate.begin(2000) == 0);  // begin() also detects an expired owner.
  assert(gate.take_recovery_request());
  assert(!gate.complete(expired_rollover, 2001));

  // Stress arbitration and stale completion handling with deterministic interleaving.
  for (uint32_t i = 0; i < 10000; ++i) {
    gate.disconnected();
    gate.connected();
    const uint32_t now = i * 10000;
    const auto owner = gate.begin(now);
    assert(owner != 0);
    for (uint32_t rival = 0; rival < 5; ++rival)
      assert(gate.begin(now + rival + 1) == 0);
    assert(!gate.complete(owner - 1, now + 10));
    assert(gate.complete(owner, now + 100));
    assert(!gate.busy());
  }
  std::cout << "gate_interleavings=10000 device_transport=none\n";
}
