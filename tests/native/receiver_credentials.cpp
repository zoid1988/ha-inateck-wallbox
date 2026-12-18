#include "receiver_credentials.h"
#include <cassert>
#include <iostream>
#include <string>

int main() {
  const uint8_t mac[6] = {0, 0, 0, 0, 0, 1};
  inateck_receiver::Credentials active{}, saved{};
  std::memcpy(active.mac, mac, 6);
  unsigned writes = 0;
  std::string op, transaction, target, material;
  bool failure, busy;
  while (std::cin >> op) {
    if (op == "reboot") {
      assert(inateck_receiver::valid_credentials(saved, mac));
      active = saved;
      continue;
    }
    std::cin >> transaction >> target >> material >> failure >> busy;
    if (material == "-") material.clear();
    const auto before = active;
    const char *result = inateck_receiver::provision(active, mac, op, transaction,
      target, material, busy, [&](const inateck_receiver::Credentials &record) {
        if (failure) return false;
        assert(inateck_receiver::valid_credentials(record, mac));
        saved = record; ++writes; return true;
      });
    if (std::string(result) != "stored" && std::string(result) != "erased")
      assert(!std::memcmp(&before, &active, sizeof(active)));
    uint32_t checksum = 0;
    for (auto &row : active.material) for (auto v : row) checksum = checksum * 31 + v;
    std::cout << result << ' ' << unsigned(active.mask) << ' ' << unsigned(active.poll) << ' ' << writes << ' ' << checksum << '\n';
  }
  // Rejected blob versions/targets/missing poll slots/hidden erased bytes.
  auto corrupt = active; corrupt.magic = 0;
  assert(!inateck_receiver::valid_credentials(corrupt, mac));
  corrupt = active; corrupt.mac[0] = 1;
  assert(!inateck_receiver::valid_credentials(corrupt, mac));
  corrupt = {}; std::memcpy(corrupt.mac, mac, 6); corrupt.mask = 1; corrupt.poll = 15;
  assert(!inateck_receiver::valid_credentials(corrupt, mac));
  corrupt.mask = 0; corrupt.material[0][0] = 1;
  assert(!inateck_receiver::valid_credentials(corrupt, mac));
}
