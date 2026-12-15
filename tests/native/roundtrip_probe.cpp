#include <inateck_wallbox/roundtrip_probe.hpp>
#include <cassert>
#include <cstdint>
#include <iostream>
#include <limits>

using inateck_link::RoundtripProbe;

int main() {
  RoundtripProbe probe;
  assert(!probe.fresh(0) && !probe.enabled());
  assert(!probe.request(0, 0) && !probe.request(0xFFFFFFFFU, 0));
  assert(!probe.confirm(7, 0));
  assert(probe.request(7, 0));
  assert(!probe.request(8, 1));  // Don't supersede an in-flight handshake.
  assert(!probe.confirm(8, 2));
  assert(!probe.fresh(3));  // Receiving a request is not a round trip.
  assert(probe.confirm(7, 4));
  assert(probe.fresh(4) && probe.enabled() && probe.confirmations() == 1);
  assert(!probe.confirm(7, 100));  // Duplicate confirmation cannot extend liveness.
  assert(probe.confirmed_age_ms() == 96);
  assert(!probe.request(7, 101));
  assert(probe.fresh(90004));
  assert(!probe.fresh(90005));
  assert(probe.request(8, 90006));
  assert(!probe.confirm(8, 110007));  // Expired confirmation fails closed.
  assert(probe.timeouts() == 1 && !probe.pending());
  assert(!probe.fresh(110008));
  assert(probe.request(9, 110009));
  assert(probe.confirm(9, 130009));  // Exact confirmation deadline is inclusive.
  assert(probe.fresh(130009));

  RoundtripProbe rollover;
  constexpr auto max = std::numeric_limits<uint32_t>::max();
  assert(rollover.request(RoundtripProbe::MAX_NONCE, max - 100));
  assert(rollover.confirm(RoundtripProbe::MAX_NONCE, 49));
  assert(rollover.fresh(90049) && !rollover.fresh(90050));

  // A full clock wrap must not resurrect stale evidence; ages saturate.
  rollover.tick(2100090050U);
  rollover.tick(4200090050U);
  rollover.tick(300000000U);
  assert(!rollover.fresh(300000001U));
  assert(rollover.confirmed_age_ms() == max);

  RoundtripProbe many;
  for (uint32_t nonce = 1; nonce <= 10000; ++nonce) {
    const uint32_t now = nonce * 30000;
    assert(many.request(nonce, now));
    assert(!many.fresh(now) || nonce > 1);
    assert(many.confirm(nonce, now + 250));
    assert(many.fresh(now + 1000));
  }
  assert(many.confirmations() == 10000 && many.timeouts() == 0);
  std::cout << "roundtrips=10000 device_transport=none\n";
}
