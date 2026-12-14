#include <inateck_wallbox/energy_step.hpp>
#include <cstdint>
#include <cstring>
#include <iostream>

// Test-only adapter for the exported counter. No transport, credentials or writes.
int main() {
  uint64_t record[5]{};
  uint32_t clock[7]{};
  uint32_t hint = 0;
  unsigned work = 255;
  char action;
  while (std::cin >> action) {
    int result = -1;
    if (action == 'W') {
      uint32_t now;
      unsigned next;
      if (!(std::cin >> now >> next) || next > 255) return 2;
      if (next == 4 && (work == 5 || work == 6 || work == 0 || work == 1))
        hint = now;
      work = next;
    } else if (action == 'M') {
      uint32_t now, wh, seconds;
      unsigned status;
      if (!(std::cin >> now >> status >> wh >> seconds) || status > 255) return 3;
      // The installed caller excludes measurements contradicting its C300 state.
      if (work == 255 || status == work) {
        result = inateck_wallbox::energy_step(
            record, clock, wh, seconds, now, static_cast<uint8_t>(status), hint);
        if (result == 3) hint = 0;
      }
    } else if (action == 'R') {
      // Simulated RAM loss after a saved checkpoint; keep the persistent record.
      std::memset(clock, 0, sizeof(clock));
      work = 255;
      hint = 0;
    } else if (action == 'Q') {
      // Reserved metadata bit: a rejected counter jump needs a fresh epoch.
      result = (record[4] >> 63) ? 7 : 4;
    } else {
      return 4;
    }
    std::cout << action << ' ' << result << ' ' << record[1] << ' '
              << record[2] << ' ' << record[3] << ' ' << (record[4] & (UINT64_MAX >> 1)) << '\n';
  }
  return std::cin.eof() ? 0 : 5;
}
