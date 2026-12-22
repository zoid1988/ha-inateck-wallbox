#include "receiver_protocol.h"
#include <cassert>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <string>
#include <vector>

std::vector<uint8_t> bytes(const std::string &text) {
  std::vector<uint8_t> out;
  if (text == "-") return out;
  assert(text.size() % 2 == 0);
  for (size_t i = 0; i < text.size(); i += 2)
    out.push_back(uint8_t(std::stoul(text.substr(i, 2), nullptr, 16)));
  return out;
}
void hex(const std::vector<uint8_t> &data) {
  if (data.empty()) { std::cout << '-'; return; }
  for (auto v : data) std::cout << std::hex << std::setw(2) << std::setfill('0') << unsigned(v);
  std::cout << std::dec;
}
int main() {
  inateck_receiver::Receiver receiver;
  char action;
  while (std::cin >> action) {
    if (action == 'K') {
      unsigned slot; std::string key, iv;
      std::cin >> slot >> key >> iv;
      const auto k = bytes(key), v = bytes(iv); assert(k.size() == 16 && v.size() == 16);
      receiver.set_key(uint8_t(slot), k.data(), v.data());
    } else if (action == 'C') {
      bool connected; std::cin >> connected; receiver.connected(connected);
    } else if (action == 'X') {
      unsigned sequence; std::cin >> sequence; receiver.abandon_read(uint8_t(sequence));
    } else if (action == 'A' || action == 'R' || action == 'W' || action == 'M' || action == 'I') {
      uint32_t now; unsigned slot = 0, sequence = 0, nonce = 0, current = 0, value = 0;
      std::string frame, key, iv, plain, cipher;
      std::cin >> now;
      if (action == 'R' || action == 'M' || action == 'I') std::cin >> slot >> sequence >> nonce;
      else if (action == 'W') std::cin >> current >> value >> slot >> sequence >> nonce;
      else std::cin >> frame;
      std::cin >> key >> iv >> plain >> cipher;
      const auto k = bytes(key), v = bytes(iv), p = bytes(plain), c = bytes(cipher);
      auto aes = [&](bool encrypt, const uint8_t *actual_key, uint8_t *actual_iv,
          const uint8_t *input, size_t length, uint8_t *output) -> bool {
        assert(encrypt == (action == 'R' || action == 'W' || action == 'M' || action == 'I'));
        assert(k.size() == 16 && v.size() == 16 && length == p.size() && length == c.size());
        assert(std::equal(k.begin(), k.end(), actual_key));
        assert(std::equal(v.begin(), v.end(), actual_iv));
        const auto &expected = encrypt ? p : c, &result = encrypt ? c : p;
        assert(std::equal(expected.begin(), expected.end(), input));
        std::copy(result.begin(), result.end(), output);
        return true;
      };
      if (action == 'I') { const auto out = receiver.info_request(uint8_t(slot), uint8_t(sequence), uint16_t(nonce), now, aes); std::cout << "I "; hex(out); std::cout << '\n'; }
      else if (action == 'M') { const auto out = receiver.metadata_request(uint8_t(slot), uint8_t(sequence), uint16_t(nonce), now, aes); std::cout << "M "; hex(out); std::cout << '\n'; }
      else if (action == 'W') { const auto out = receiver.control_request(current, uint8_t(value), uint8_t(slot), uint8_t(sequence), uint16_t(nonce), aes); std::cout << "W "; hex(out); std::cout << '\n'; }
      else if (action == 'R') { const auto out = receiver.request(uint8_t(slot), uint8_t(sequence), uint16_t(nonce), now, aes); std::cout << "R "; hex(out); std::cout << '\n'; }
      else { const auto data = bytes(frame); auto result = receiver.accept(data.data(), data.size(), now, aes); std::cout << "A " << unsigned(result) << '\n'; }
    } else if (action == 'H') {
      uint32_t now; std::cin >> now;
      std::cout << "H " << receiver.has_reply() << ' ' << receiver.last_is_read_reply << ' '
                << (receiver.has_reply() ? receiver.reply_age(now) : 0) << '\n';
    } else if (action == 'S') {
      uint32_t now; std::cin >> now;
      std::cout << "S " << receiver.accepted << ' ' << receiver.rejected << ' ' << receiver.missing_keys << ' ' << receiver.energy_problem() << ' ' << receiver.energy.words[1];
      for (uint8_t i = 0; i < inateck_receiver::FIELD_COUNT; ++i)
        std::cout << ' ' << std::setprecision(12) << (receiver.available(inateck_receiver::Field(i), now) ? receiver.value(inateck_receiver::Field(i)) : NAN);
      std::cout << '\n';
    } else if (action == 'E') {
      uint32_t now; std::cin >> now;
      const auto s = receiver.control_snapshot(); const auto h = receiver.evidence_health(now);
      std::cout << "E " << unsigned(h.missing) << ' ' << unsigned(h.stale) << ' ' << unsigned(h.unsupported);
      for (const auto &v : {s.product,s.work,s.allowed,s.alarm,s.charge_writable,s.current_writable,s.offered_levels,s.limit})
        std::cout << ' ' << v.value << ' ' << v.seen << ' ' << v.generation << ' ' << v.valid;
      std::cout << '\n';
    } else if (action == 'B') {
      const auto checkpoint = receiver.energy;
      receiver = {};
      receiver.restore(checkpoint);
    } else return 3;
  }
  return std::cin.eof() ? 0 : 4;
}
