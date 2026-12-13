#include <inateck_wallbox/charge_guard.hpp>
#include <inateck_wallbox/energy_step.hpp>
#include <cassert>
#include <cstdint>
#include <cstring>
#include <iostream>

int main() {
  using namespace inateck_wallbox;
  unsigned cases = 0;
  for (int state = 0; state < 256; ++state)
  for (bool start : {false, true}) for (bool connected : {false, true})
  for (bool busy : {false, true}) for (bool fresh : {false, true})
  for (bool alarm : {false, true}) for (bool setting : {false, true}) {
    const uint32_t seen = fresh ? 99900 : 1;
    const bool eligible = start ? (state == 1 || state == 3 || state == 5) : (state == 3 || state == 4);
    const bool expected = connected && !busy && fresh && setting && eligible && !(start && alarm);
    assert((charge_guard(start, connected, busy, state, 100000, seen, seen, seen, 8000, setting, alarm) == 0) == expected);
    ++cases;
  }
  assert(charge_guard(true, true, false, 5, 50, 0xFFFFFF00, 0xFFFFFF00, 0xFFFFFF00, 8000, true, false) == 0);
  assert(charge_guard(true, true, false, 5, 1000, 0, 900, 900, 8000, true, false) != 0);
  uint64_t record[5]{};
  uint32_t clock[7]{};
  assert(energy_step(record, clock, 0, 0, 1000, 0, 0) == 1);
  energy_step(record, clock, 460, 821, 822000, 4, 0);
  assert(record[1] == 460);
  energy_step(record, clock, 460, 821, 852000, 5, 0);
  assert(record[1] == 460);
  assert(energy_step(record, clock, 0, 0, 862000, 4, 861000) == 3);
  assert(energy_step(record, clock, 460, 821, 863000, 4, 0) == 0);
  energy_step(record, clock, 2880, 4419, 5281000, 4, 0);
  assert(record[1] == 3340);
  energy_step(record, clock, 2880, 4419, 5291000, 0, 0);
  assert(record[1] == 3340);
  assert(energy_step(record, clock, 0, 0, 5301000, 0, 0) == 3);
  energy_step(record, clock, 10, 20, 5321000, 4, 0);
  assert(record[1] == 3350);
  uint64_t restored[5];
  std::memcpy(restored, record, sizeof(record));
  std::memset(clock, 0, sizeof(clock));
  energy_step(restored, clock, 15, 30, 1000, 4, 0);
  assert(restored[1] == 3355);
  assert(energy_step(restored, clock, 2, 4, 5000, 4, 0) == 6);
  assert(energy_step(restored, clock, 3, 8, 9000, 4, 0) == 3);
  assert(restored[1] == 3358);
  energy_step(restored, clock, 3, 8, 9100, 4, 0);
  assert(restored[1] == 3358);
  assert(energy_step(restored, clock, 15, 30, 9200, 4, 0) == 0);
  assert(energy_step(restored, clock, 2, 7, 10000, 4, 0) == 0);
  energy_step(restored, clock, 5, 12, 13000, 4, 0);
  assert(restored[1] == 3360);
  restored[1] = UINT64_MAX - 1;
  assert(energy_step(restored, clock, 8, 16, 17000, 4, 0) == 0);
  assert(restored[1] == UINT64_MAX - 1);
  std::cout << "guard_cases=" << cases << ";energy_cases=15;device_transport=none\n";
}
