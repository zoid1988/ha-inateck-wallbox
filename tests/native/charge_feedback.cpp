#include <inateck_wallbox/charge_feedback.hpp>
#include <cstdint>
#include <iostream>

// Offline test adapter. It evaluates predicates and performs no device action.
int main() {
  char action;
  while (std::cin >> action) {
    if (action == 'F') {
      bool start, connected;
      int ack;
      unsigned state;
      uint32_t sent, seen;
      if (!(std::cin >> start >> connected >> ack >> state >> sent >> seen) || state > 255)
        return 2;
      std::cout << inateck_wallbox::charge_wait_complete(start, connected, ack, state, sent, seen)
                << ' ' << inateck_wallbox::charge_confirmed(start, connected, ack, state, sent, seen)
                << '\n';
    } else if (action == 'A') {
      bool pending;
      uint32_t sent;
      unsigned received, expected;
      if (!(std::cin >> pending >> sent >> received >> expected) || received > 255 || expected > 255)
        return 3;
      std::cout << inateck_wallbox::charge_ack_matches(pending, sent, received, expected) << '\n';
    } else {
      return 4;
    }
  }
  return std::cin.eof() ? 0 : 5;
}
