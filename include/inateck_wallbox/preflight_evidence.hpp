#pragma once
#include <cstddef>
#include <cstdint>
#include "charge_transaction.hpp"

namespace inateck_wallbox {
// Normalized observations only. No account, identity discovery, I/O or keys.
// Each field retains its own timestamp and connection generation.
enum class EvidenceField : uint8_t { PRODUCT, WORK, PERMISSION, ALARM, CHARGE_ACCESS, CURRENT_ACCESS, OFFERS, LIMIT };
struct EvidenceHealth { uint8_t missing{0}, stale{0}, unsupported{0}; };
class PreflightEvidence {
 public:
  void connection(bool online, uint32_t generation) {
    state_ = {}; state_.connected = online && generation; state_.generation = generation;
  }
  void invalidate() {
    const auto online = state_.connected; const auto generation = state_.generation;
    connection(online, generation);
  }
  ControlSnapshot snapshot() const { return state_; }
  // These two normalized sources are deliberately not inferred from a title,
  // configured MAC, account link, read permission, or a supported-tag list.
  bool identity(uint32_t product, uint32_t seen, uint32_t generation) {
    return store_(state_.product, product, seen, generation);
  }
  bool permission(bool allowed, uint32_t seen, uint32_t generation) {
    return store_(state_.allowed, allowed, seen, generation);
  }
  bool work(uint8_t code, uint32_t seen, uint32_t generation) {
    return store_(state_.work, code, seen, generation);
  }
  bool limit(uint16_t hundredths, uint32_t seen, uint32_t generation) {
    if (!active_(generation)) return false;
    if (level_(hundredths) < 0) { state_.limit.valid = false; return false; }
    return store_(state_.limit, hundredths / 100, seen, generation);
  }
  // Existing C310: count followed by unsigned hundredths-of-an-amp WORDs.
  // Reject the whole offer, including unknown/fractional/duplicate levels.
  bool offers(const uint8_t *data, size_t size, uint32_t seen, uint32_t generation) {
    if (!active_(generation)) return false;
    state_.offered_levels.valid = false;
    if (!data || !size || !data[0] || data[0] > 8 || size != 1U + 2U * data[0]) return false;
    uint8_t mask = 0;
    for (size_t i = 1; i < size; i += 2) {
      const auto bit = level_(uint16_t(data[i]) << 8 | data[i+1]);
      if (bit < 0 || (mask & (1U << bit))) return false;
      mask |= 1U << bit;
    }
    return store_(state_.offered_levels, mask, seen, generation);
  }
  // Existing C30A: count, then group byte + four-byte bitmap. Any set bit
  // blocks starts/increases; no unverified 'harmless alarm' exemption.
  bool alarms(const uint8_t *data, size_t size, uint32_t seen, uint32_t generation) {
    if (!active_(generation)) return false;
    state_.alarm.valid = false;
    if (!data || !size || size != 1U + 5U * data[0]) return false;
    uint8_t groups[32]{}; bool blocked = false;
    for (size_t i = 1; i < size; i += 5) {
      const auto group = data[i]; const auto bit = uint8_t(1U << (group & 7));
      if (groups[group >> 3] & bit) return false;
      groups[group >> 3] |= bit;
      blocked |= data[i+1] || data[i+2] || data[i+3] || data[i+4];
    }
    return store_(state_.alarm, blocked, seen, generation);
  }
  // Payload of an already validated/correlated 55 reply, as described by
  // metadata.py. Caller must supply the complete list; omitted tags revoke
  // access. This parser is not an account/user authorization mechanism.
  bool descriptors(const uint8_t *data, size_t size, uint32_t seen, uint32_t generation) {
    if (!active_(generation)) return false;
    state_.charge_writable.valid = state_.current_writable.valid = false;
    if (!data || !size || size > 192 || data[0] != 0) return false;
    uint16_t tags[64]{}; size_t count = 0, pos = 1;
    bool charge = false, current = false;
    while (pos < size) {
      // Saved descriptor replies contain terminal 00/00 records. Treat only
      // an entirely zero, even-length suffix as opaque tail data. It grants
      // no capability; a zero tag before nonzero data is still invalid.
      if (data[pos] == 0) {
        if ((size - pos) % 2) return false;
        for (size_t i = pos; i < size; ++i) if (data[i] != 0) return false;
        break;
      }
      uint16_t tag = data[pos++];
      if (tag >= 0xC0) { if (pos == size) return false; tag = tag << 8 | data[pos++]; }
      if (pos == size || count == 64) return false;
      for (size_t i = 0; i < count; ++i) if (tags[i] == tag) return false;
      tags[count++] = tag;
      const auto descriptor = data[pos++];
      if (tag == 0xC20F) charge = (descriptor & 0x3F) == 0x20;
      if (tag == 0xC20A) current = (descriptor & 0x3F) == 0x21;
    }
    store_(state_.charge_writable, charge, seen, generation);
    store_(state_.current_writable, current, seen, generation);
    return true;
  }
  EvidenceHealth health(uint32_t now) const {
    EvidenceHealth report{};
    const ControlSample *fields[] = {&state_.product, &state_.work, &state_.allowed,
      &state_.alarm, &state_.charge_writable, &state_.current_writable,
      &state_.offered_levels, &state_.limit};
    for (unsigned i = 0; i < 8; ++i) {
      const auto &v = *fields[i];
      if (!v.valid) report.missing |= 1U << i;
      else if (!state_.connected || v.generation != state_.generation ||
               uint32_t(now - v.seen) > ChargeTransaction::MAX_AGE_MS) report.stale |= 1U << i;
      else {
        bool supported = true;
        switch (EvidenceField(i)) {
          case EvidenceField::PRODUCT: supported = v.value == 0x500021; break;
          case EvidenceField::WORK: supported = v.value <= 7 && v.value != 2 && v.value != 7; break;
          case EvidenceField::PERMISSION: case EvidenceField::CHARGE_ACCESS:
          case EvidenceField::CURRENT_ACCESS: supported = v.value == 1; break;
          case EvidenceField::ALARM: supported = v.value == 0; break;
          case EvidenceField::OFFERS: supported = v.value > 0 && v.value <= 255; break;
          case EvidenceField::LIMIT: supported = v.value <= 32 && level_(uint16_t(v.value * 100)) >= 0; break;
        }
        if (!supported) report.unsupported |= 1U << i;
      }
    }
    return report;
  }
 private:
  bool active_(uint32_t generation) const { return state_.connected && generation && generation == state_.generation; }
  bool store_(ControlSample &field, uint32_t value, uint32_t seen, uint32_t generation) {
    if (!active_(generation)) return false;
    field = {value, seen, generation, true}; return true;
  }
  static int level_(uint16_t value) {
    constexpr uint16_t levels[] = {600, 800, 1000, 1300, 1600, 2000, 2400, 3200};
    for (int i = 0; i < 8; ++i) if (levels[i] == value) return i;
    return -1;
  }
  ControlSnapshot state_{};
};
}  // namespace inateck_wallbox
