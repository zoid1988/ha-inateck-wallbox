#include <inateck_wallbox/read_cycle.hpp>
#include <cassert>
#include <iostream>
#include <string>
using namespace inateck_wallbox;
int main(int argc, char **argv) {
  assert(argc == 2); const std::string test = argv[1];
  ReadCycle cycle;
  if (test == "startup") {
    assert(cycle.next(3000) == ReadKind::NONE);
    assert(!cycle.sent(ReadKind::TELEMETRY, 0, 3000));
    cycle.connection(true, 100);
    assert(cycle.next(3099) == ReadKind::NONE);
    assert(cycle.next(3100) == ReadKind::TELEMETRY);
  } else if (test == "bounded_pair") {
    cycle.connection(true, 0);
    assert(cycle.sent(ReadKind::TELEMETRY, 0, 3000));
    assert(cycle.next(3001) == ReadKind::NONE);
    assert(cycle.telemetry_reply(0, 3010));
    assert(cycle.next(3010) == ReadKind::METADATA);
    assert(cycle.sent(ReadKind::METADATA, 28, 3010));
    assert(!cycle.telemetry_reply(0, 3011));
    for (uint32_t t = 3011; t < 23000; ++t) assert(cycle.next(t) == ReadKind::NONE);
    assert(cycle.next(23000) == ReadKind::TELEMETRY);
  } else if (test == "alternating_extras") {
    cycle.connection(true, 0);
    for (uint32_t i = 0; i < 40; ++i) {
      const auto now = 3000 + 20000 * i;
      assert(cycle.sent(ReadKind::TELEMETRY, i % 4, now));
      assert(cycle.telemetry_reply(i % 4, now + 10));
      const auto expected = i % 2 ? ReadKind::DEVICE_INFO : ReadKind::METADATA;
      assert(cycle.next(now + 10) == expected);
      const auto other = i % 2 ? ReadKind::METADATA : ReadKind::DEVICE_INFO;
      assert(!cycle.sent(other, 28 + i % 4, now + 10));
      assert(cycle.sent(expected, 28 + i % 4, now + 10));
      // No extra-reply event is needed; even a lost reply gets no retry.
      assert(cycle.next(now + 11) == ReadKind::NONE);
    }
    cycle.connection(false, 803000); cycle.connection(true, 803001);
    assert(cycle.sent(ReadKind::TELEMETRY, 0, 806001));
    assert(cycle.telemetry_reply(0, 806002));
    assert(cycle.next(806002) == ReadKind::METADATA);
  } else if (test == "lost_reply") {
    cycle.connection(true, 0); assert(cycle.sent(ReadKind::TELEMETRY, 1, 3000));
    assert(!cycle.telemetry_reply(2, 3001));
    assert(cycle.next(15001) == ReadKind::NONE);
    assert(cycle.next(23000) == ReadKind::TELEMETRY);
    assert(!cycle.telemetry_reply(1, 23000));
    assert(cycle.sent(ReadKind::TELEMETRY, 2, 23000));
    assert(!cycle.telemetry_reply(1, 23001));
    assert(cycle.telemetry_reply(2, 23002));
  } else if (test == "reconnect") {
    cycle.connection(true, 0); assert(cycle.sent(ReadKind::TELEMETRY, 1, 3000));
    assert(cycle.telemetry_reply(1, 3001));
    cycle.connection(false, 3002);
    assert(cycle.next(6002) == ReadKind::NONE);
    assert(!cycle.telemetry_reply(1, 6002));
    cycle.connection(true, 6003);
    assert(cycle.next(9002) == ReadKind::NONE);
    assert(cycle.next(9003) == ReadKind::TELEMETRY);
    assert(!cycle.telemetry_reply(1, 9003));
  } else if (test == "expired_window") {
    cycle.connection(true, 0); assert(cycle.sent(ReadKind::TELEMETRY, 0, 3000));
    assert(cycle.telemetry_reply(0, 3010));
    assert(cycle.next(8010) == ReadKind::METADATA);
    assert(cycle.next(8011) == ReadKind::NONE);
    assert(!cycle.sent(ReadKind::METADATA, 28, 8011));
    assert(cycle.next(23000) == ReadKind::TELEMETRY);
  } else if (test == "sequence_ranges") {
    cycle.connection(true, 0);
    assert(!cycle.sent(ReadKind::TELEMETRY, 28, 3000));
    assert(!cycle.sent(ReadKind::NONE, 0, 3000));
    assert(cycle.sent(ReadKind::TELEMETRY, 3, 3000));
    assert(cycle.telemetry_reply(3, 3010));
    assert(!cycle.sent(ReadKind::METADATA, 3, 3010));
    assert(cycle.sent(ReadKind::METADATA, 31, 3010));
  } else if (test == "rollover") {
    const uint32_t base = 0xFFFFF800;
    cycle.connection(true, base);
    assert(cycle.next(base + 2999) == ReadKind::NONE);
    assert(cycle.sent(ReadKind::TELEMETRY, 0, base + 3000));
    assert(cycle.telemetry_reply(0, base + 3010));
    assert(cycle.sent(ReadKind::METADATA, 28, base + 3011));
    assert(cycle.next(base + 22999) == ReadKind::NONE);
    assert(cycle.next(base + 23000) == ReadKind::TELEMETRY);
  } else return 2;
  std::cout << "passed " << test << '\n';
}
