#pragma once
#include <cstdint>
#include <cstring>
#include <string>

namespace inateck_receiver {
// No crypto tables. Fixed, versioned blob: one atomic NVS key, network slots only.
struct Credentials {
  uint32_t magic{0x49524B31};
  uint8_t mac[6]{};
  uint8_t mask{0}, poll{16};
  uint8_t material[8][32]{};
};
static_assert(sizeof(Credentials) == 268);

inline int hex_digit(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  return -1;
}
inline bool decode_hex(const std::string &text, uint8_t *out, size_t size) {
  if (text.size() != size * 2) return false;
  for (size_t i = 0; i < size; ++i) {
    const int a = hex_digit(text[2*i]), b = hex_digit(text[2*i+1]);
    if (a < 0 || b < 0) return false;
    out[i] = uint8_t(a * 16 + b);
  }
  return true;
}
inline bool valid_credentials(const Credentials &record, const uint8_t *mac) {
  if (record.magic != 0x49524B31 || std::memcmp(record.mac, mac, 6)) return false;
  if (record.mask && (record.poll < 16 || record.poll > 23 || !(record.mask & (1U << (record.poll-16))))) return false;
  for (size_t i = 0; i < 8; ++i)
    if (!(record.mask & (1U << i)))
      for (auto v : record.material[i]) if (v) return false;
  return true;
}

// Validate first; persistence callback must commit the complete candidate before
// RAM changes. Failure cannot partially rotate slots. No keys in returned errors.
template<typename Persist>
const char *provision(Credentials &active, const uint8_t *expected_mac,
                      const std::string &operation, const std::string &transaction,
                      const std::string &target, const std::string &material,
                      bool busy, Persist persist) {
  uint8_t mac[6], nonce[16];
  if (!decode_hex(transaction, nonce, 16) || !decode_hex(target, mac, 6)) return "invalid_request";
  if (std::memcmp(mac, expected_mac, 6)) return "target_mismatch";
  if (operation == "inspect") return material.empty() ? "inspected" : "invalid_request";
  if (operation != "install" && operation != "erase") return "invalid_request";
  if (busy) return "busy";
  Credentials candidate{};
  std::memcpy(candidate.mac, mac, 6);
  if (operation == "erase") {
    if (!material.empty()) return "invalid_request";
  } else {
    if (material.empty() || material.size() > 8 * 66 || material.size() % 66) return "invalid_material";
    for (size_t pos = 0; pos < material.size(); pos += 66) {
      uint8_t slot;
      if (!decode_hex(material.substr(pos, 2), &slot, 1) || slot < 16 || slot > 23 ||
          (candidate.mask & (1U << (slot-16))) ||
          !decode_hex(material.substr(pos+2, 64), candidate.material[slot-16], 32)) return "invalid_material";
      candidate.mask |= 1U << (slot-16);
    }
    while (!(candidate.mask & (1U << (candidate.poll-16)))) ++candidate.poll;
  }
  if (!persist(candidate)) return "storage_error";
  active = candidate;
  return operation == "install" ? "stored" : "erased";
}
}  // namespace inateck_receiver
