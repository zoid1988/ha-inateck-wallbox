#include <cstdint>
#include <iostream>
#include "receiver_protocol.h"

// Test-only stdio boundary. No radio, packet, credentials or flash operation.
int main() {
  static_assert(sizeof(inateck_receiver::EnergyRecord) == 48, "Checkpoint layout changed");
  inateck_receiver::EnergyRecord record{};
  for (auto &word : record.words) if (!(std::cin >> word)) return 2;
  if (!(std::cin >> record.history_incomplete >> record.reserved)) return 2;
  inateck_receiver::Receiver receiver;
  receiver.restore(record);
  receiver.connected(true);
  if (receiver.available(inateck_receiver::TOTAL_ENERGY, 0)) return 3;
  for (const auto word : receiver.energy.words) std::cout << word << ' ';
  std::cout << receiver.energy.history_incomplete << ' ' << receiver.energy.reserved << '\n';
  uint32_t clock[7]{};
  uint32_t wh, seconds, now, status;
  while (std::cin >> wh >> seconds >> now >> status) {
    if (status > 255) return 2;
    const int result = inateck_wallbox::energy_step(receiver.energy.words, clock,
      wh, seconds, now, uint8_t(status), 0);
    std::cout << result << ' ';
    for (const auto word : receiver.energy.words) std::cout << word << ' ';
    std::cout << receiver.energy.history_incomplete << '\n';
  }
  return 0;
}
