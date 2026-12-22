#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <limits>
#include <vector>

#include "energy_step.h"
#include "preflight_evidence.h"

namespace inateck_receiver {

enum Field : uint8_t { STATUS, POWER, VOLTAGE, CURRENT, LIMIT, TEMPERATURE,
                       SESSION_ENERGY, TOTAL_ENERGY, DURATION, FIELD_COUNT };
enum class Result : uint8_t { ACCEPTED, INVALID, MISSING_KEY, UNEXPECTED, DISCONNECTED, CONTROL_ACK, METADATA_REPLY, DEVICE_INFO_REPLY };
enum class PendingRead : uint8_t { TELEMETRY, METADATA, DEVICE_INFO };
struct Reading { double value{0}; uint32_t seen{0}; bool valid{false}; };
struct Key { std::array<uint8_t, 16> key{}, iv{}; bool configured{false}; };
struct EnergyRecord { uint64_t words[5]{}; uint32_t history_incomplete{0}, reserved{0}; };

// Transport-free. All AES material is supplied by the owner; no embedded tables.
class Receiver {
 public:
  static constexpr uint32_t FRESH_MS = 60000;
  static constexpr uint32_t REPLY_MS = 12000;
  static constexpr uint32_t METADATA_REPLY_MS = 2500;
  static constexpr uint32_t INFO_REPLY_MS = 2500;
  EnergyRecord energy{};
  uint32_t accepted{0}, rejected{0}, missing_keys{0};
  bool dirty{false}, last_is_read_reply{false};
  struct Ack { uint8_t sequence{0}, result{0}; } ack;
  struct ReadReply { uint8_t sequence{0}; uint32_t seen{0}; uint16_t mask{0}; bool has_work{false}; } read_reply;
  const Reading &reading(Field field) const { return readings_[field]; }
  void abandon_read(uint8_t sequence) { if (pending_ && sequence_ == sequence) pending_ = false; }
  Reading control_work() const { return {double(c300_state_), c300_seen_, c300_valid_}; }
  inateck_wallbox::ControlSnapshot control_snapshot() const { return evidence_.snapshot(); }
  inateck_wallbox::EvidenceHealth evidence_health(uint32_t now) const { return evidence_.health(now); }

  // Fixed known operations only; uses the already supplied owner key slot.
  // No key discovery, alternate authentication or generic write interface.
  template<typename AES>
  std::vector<uint8_t> control_request(bool current, uint8_t value, uint8_t key_id,
      uint8_t sequence, uint16_t nonce, AES aes) const {
    if (!connected_ || !has_key(key_id) || pending_ || sequence < 4 || sequence > 27) return {};
    if (current) {
      bool valid = false;
      for (auto v : {6, 8, 10, 13, 16, 20, 24, 32}) valid |= value == v;
      if (!valid) return {};
    } else if (value > 1) return {};
    uint8_t plain[16] = {0x50, 0xC2, uint8_t(current ? 0x0A : 0x0F)};
    const size_t length = current ? 5 : 4;
    if (current) { plain[3] = uint16_t(value * 100) >> 8; plain[4] = uint16_t(value * 100); }
    else plain[3] = value;
    for (size_t i = length; i < 16; ++i) plain[i] = 16 - length;
    uint8_t key[16], iv[16], cipher[16];
    derive_(keys_[key_id], nonce, key, iv);
    if (!aes(true, key, iv, plain, 16, cipher)) return {};
    const auto crc = crc_(plain, length);
    std::vector<uint8_t> frame{0xA5, 24, 0x64, sequence, uint8_t(crc >> 8), uint8_t(crc), uint8_t(nonce >> 8), uint8_t(nonce), key_id, 1};
    frame.insert(frame.end(), cipher, cipher + 16);
    return frame;
  }


  // Boot-time checkpoint restore never restores live measurements or certifies
  // the interval while the receiver was off. Separate namespace from old firmware.
  void restore(const EnergyRecord &checkpoint) {
    energy = checkpoint.words[0] == 0x494E415445434B31ULL ? checkpoint : EnergyRecord{};
    if (energy.words[0]) { energy.history_incomplete = 1; dirty = true; }
  }

  void set_key(uint8_t id, const uint8_t *key, const uint8_t *iv) {
    if (id > 23) return;
    std::memcpy(keys_[id].key.data(), key, 16);
    std::memcpy(keys_[id].iv.data(), iv, 16);
    keys_[id].configured = true;
  }
  void clear_network_keys() { for (uint8_t id = 16; id < 24; ++id) keys_[id] = {}; }
  bool has_key(uint8_t id) const { return id < 24 && keys_[id].configured; }
  void connected(bool connected, uint32_t generation = 0) {
    if (generation) generation_ = generation;
    else if (connected && !connected_) ++generation_;
    connected_ = connected;
    evidence_.connection(connected, generation_);
    pending_ = false;
    pending_kind_ = PendingRead::TELEMETRY;
    has_reply_ = false;
    c300_valid_ = false;
    hint_ = 0;
    std::memset(clock_, 0, sizeof(clock_));
    for (auto &value : readings_) value.valid = false;
    if (!connected && observed_energy_) { energy.history_incomplete = 1; dirty = true; }
    observed_energy_ = false;
  }
  bool available(Field field, uint32_t now) const {
    return connected_ && readings_[field].valid && uint32_t(now - readings_[field].seen) <= FRESH_MS;
  }
  double value(Field field) const { return readings_[field].value; }
  bool has_reply() const { return connected_ && has_reply_; }
  uint32_t reply_age(uint32_t now) const { return uint32_t(now - last_reply_); }
  bool energy_problem() const { return energy.history_incomplete || (energy.words[4] >> 63); }
  bool energy_blocked() const { return (energy.words[4] >> 63) != 0; }

  // AES callback: bool(encrypt, key, mutable_iv, input, length, output).
  // Polling is a fixed READ_TAGS request; control_request is a separate fixed encoder.
  template<typename AES>
  std::vector<uint8_t> request(uint8_t key_id, uint8_t sequence, uint16_t nonce,
                               uint32_t now, AES aes) {
    if (!connected_ || !has_key(key_id) ||
        (pending_ && uint32_t(now - sent_) <= pending_timeout_())) return {};
    const uint8_t plain[16] = {0x52, 0xC3, 0x00, 0xC3, 0x02, 0xC2, 0x0A, 0x2A,
                              0xC3, 0x10, 0xC3, 0x0A, 4, 4, 4, 4};
    uint8_t key[16], iv[16], cipher[16];
    derive_(keys_[key_id], nonce, key, iv);
    if (!aes(true, key, iv, plain, sizeof(plain), cipher)) return {};
    const uint16_t crc = crc_(plain, 12);
    std::vector<uint8_t> frame{0xA5, 23, 0x60, sequence, uint8_t(crc >> 8), uint8_t(crc),
                              uint8_t(nonce >> 8), uint8_t(nonce), key_id};
    frame.insert(frame.end(), cipher, cipher + 16);
    pending_ = true; sequence_ = sequence; sent_ = now;
    pending_kind_ = PendingRead::TELEMETRY;
    return frame;
  }

  // Established read-metadata operation: 54 with no parameters. Separate
  // sequence range and deadline; never a generic caller-supplied payload.
  template<typename AES>
  std::vector<uint8_t> metadata_request(uint8_t key_id, uint8_t sequence, uint16_t nonce,
                                       uint32_t now, AES aes) {
    return fixed_read_(PendingRead::METADATA, 0x54, key_id, sequence, nonce, now, aes);
  }

  // Previously observed 10/11 exchange; only the examined 19-byte reply layout.
  template<typename AES>
  std::vector<uint8_t> info_request(uint8_t key_id, uint8_t sequence, uint16_t nonce,
                                   uint32_t now, AES aes) {
    return fixed_read_(PendingRead::DEVICE_INFO, 0x10, key_id, sequence, nonce, now, aes);
  }

  template<typename AES>
  Result accept(const uint8_t *frame, size_t size, uint32_t now, AES aes) {
    last_is_read_reply = false;
    if (!connected_) return Result::DISCONNECTED;
    if (size < 25 || size > 193 || frame[0] != 0xA5 || frame[1] >= 0xC0 ||
        frame[1] != size - 2 || (frame[2] & 0x60) != 0x60 || (frame[2] & 0x93)) return fail_();
    size_t offset = (frame[2] & 4) ? 10 : 9;
    if (size <= offset || (size - offset) % 16) return fail_();
    const uint8_t key_id = frame[8];
    if (key_id > 23) return fail_();
    if (!has_key(key_id)) { increment_(missing_keys); return Result::MISSING_KEY; }
    uint8_t key[16], iv[16]; std::array<uint8_t, 192> plain{};
    derive_(keys_[key_id], uint16_t(frame[6]) << 8 | frame[7], key, iv);
    size_t length = size - offset;
    if (!aes(false, key, iv, frame + offset, length, plain.data())) return fail_();
    const uint16_t expected_crc = uint16_t(frame[4]) << 8 | frame[5];
    const uint8_t pad = plain[length - 1];
    bool padded = pad > 0 && pad <= 16 && pad <= length;
    if (padded) for (size_t i = length - pad; i < length; ++i) padded &= plain[i] == pad;
    if (padded && crc_(plain.data(), length - pad) == expected_crc) length -= pad;
    else if (crc_(plain.data(), length) != expected_crc) return fail_();
    if (!length) return fail_();
    size_t pos = 1;
    uint16_t command = plain[0];
    if (command >= 0xC0) {
      if (length < 2) return fail_();
      command = uint16_t(command & 0x3F) << 8 | plain[pos++];
    }
    if (frame[2] & 8) { if (length - pos < 4) return fail_(); pos += 4; }
    if (command == 0x51) {
      if (pos >= length) return fail_();
      ack = {frame[3], plain[pos]};
      return Result::CONTROL_ACK;  // Does not refresh telemetry or energy.
    }
    if (command == 0x55) {
      if (!pending_ || pending_kind_ != PendingRead::METADATA || sequence_ != frame[3] ||
          uint32_t(now - sent_) > METADATA_REPLY_MS) return Result::UNEXPECTED;
      pending_ = false;
      if (!evidence_.descriptors(plain.data() + pos, length - pos, now, generation_)) return fail_();
      increment_(accepted);
      // Capability data is neither telemetry, a control ACK, nor effect evidence.
      return Result::METADATA_REPLY;
    }
    if (command == 0x11) {
      if (!pending_ || pending_kind_ != PendingRead::DEVICE_INFO || sequence_ != frame[3] ||
          uint32_t(now - sent_) > INFO_REPLY_MS) return Result::UNEXPECTED;
      pending_ = false;
      if (length - pos != 19 || plain[pos] != 0) return fail_();
      evidence_.identity(be_(plain.data() + pos + 1, 4), now, generation_);
      increment_(accepted);
      // The network flag and version bytes never grant operating permission.
      // Device info does not refresh measurements, reply-age, energy or ACKs.
      return Result::DEVICE_INFO_REPLY;
    }
    if (command != 0x53 && command != 0x56) return Result::UNEXPECTED;
    if (command == 0x53) {
      if (!pending_ || pending_kind_ != PendingRead::TELEMETRY || sequence_ != frame[3] || uint32_t(now - sent_) > REPLY_MS) return Result::UNEXPECTED;
      if (pos >= length || plain[pos++] != 0) return fail_();
    }
    Update update{};
    if (!parse_(plain.data() + pos, length - pos, update)) return fail_();
    if (update.has_measurement &&
        ((update.has_work && update.work != update.measurement_state) ||
         (!update.has_work && c300_valid_ && uint32_t(now - c300_seen_) <= FRESH_MS &&
          c300_state_ != update.measurement_state))) return fail_();
    // Apply policy atomically with telemetry, after full packet validation.
    auto evidence = evidence_;
    if ((update.offers && !evidence.offers(update.offers, update.offers_size, now, generation_)) ||
        (update.alarms && !evidence.alarms(update.alarms, update.alarms_size, now, generation_))) return fail_();
    if (update.has_work) evidence.work(update.work, now, generation_);
    if (update.mask & (1U << LIMIT)) evidence.limit(update.limit, now, generation_);
    evidence_ = evidence;
    // Operating permission still needs a defined and verified source.
    // Apply only after the complete packet has passed framing, CRC and tags.
    if (update.has_work) {
      if (update.work == 4 && c300_valid_ && uint32_t(now - c300_seen_) <= FRESH_MS &&
          (c300_state_ == 0 || c300_state_ == 1 || c300_state_ == 5 || c300_state_ == 6)) hint_ = now;
      c300_state_ = update.work; c300_seen_ = now; c300_valid_ = true;
    }
    for (uint8_t i = 0; i < FIELD_COUNT; ++i)
      if (update.mask & (1U << i)) readings_[i] = {update.values[i], now, true};
    if (update.has_measurement && c300_valid_ && uint32_t(now - c300_seen_) <= FRESH_MS) {
      const auto before = energy;
      const bool new_record = energy.words[0] != 0x494E415445434B31ULL;
      const int result = inateck_wallbox::energy_step(energy.words, clock_, update.wh,
          update.seconds, now, update.measurement_state, hint_);
      if ((new_record && update.wh != 0) || result == 7) energy.history_incomplete = 1;
      if (result == 3) hint_ = 0;
      if (result == 1 || result == 2 || result == 3 || result == 4) {
        readings_[SESSION_ENERGY] = {energy.words[2] / 1000.0, now, true};
        readings_[TOTAL_ENERGY] = {energy.words[1] / 1000.0, now, true};
        observed_energy_ = true;
      } else {
        readings_[SESSION_ENERGY].valid = readings_[TOTAL_ENERGY].valid = false;
      }
      dirty |= std::memcmp(&before, &energy, sizeof(energy)) != 0;
    }
    if (command == 0x53) { last_is_read_reply = true; pending_ = false; read_reply = {frame[3], now, update.mask, update.has_work}; }
    last_reply_ = now; has_reply_ = true; increment_(accepted);
    return Result::ACCEPTED;
  }

 private:
  uint32_t pending_timeout_() const {
    return pending_kind_ == PendingRead::TELEMETRY ? REPLY_MS :
      pending_kind_ == PendingRead::DEVICE_INFO ? INFO_REPLY_MS : METADATA_REPLY_MS;
  }
  template<typename AES>
  std::vector<uint8_t> fixed_read_(PendingRead kind, uint8_t opcode, uint8_t key_id,
      uint8_t sequence, uint16_t nonce, uint32_t now, AES aes) {
    if (!connected_ || !has_key(key_id) || sequence < 28 || sequence > 31 ||
        (pending_ && uint32_t(now - sent_) <= pending_timeout_())) return {};
    uint8_t plain[16]; plain[0] = opcode;
    for (size_t i = 1; i < sizeof(plain); ++i) plain[i] = 15;
    uint8_t key[16], iv[16], cipher[16];
    derive_(keys_[key_id], nonce, key, iv);
    if (!aes(true, key, iv, plain, sizeof(plain), cipher)) return {};
    const uint16_t crc = crc_(plain, 1);
    std::vector<uint8_t> frame{0xA5, 23, 0x60, sequence, uint8_t(crc >> 8), uint8_t(crc),
                              uint8_t(nonce >> 8), uint8_t(nonce), key_id};
    frame.insert(frame.end(), cipher, cipher + 16);
    pending_ = true; pending_kind_ = kind; sequence_ = sequence; sent_ = now;
    return frame;
  }
  struct Update {
    double values[FIELD_COUNT]{};
    uint16_t mask{0};
    bool has_work{false}, has_measurement{false};
    uint8_t work{0}, measurement_state{0};
    uint32_t wh{0}, seconds{0};
    uint16_t limit{0};
    const uint8_t *offers{nullptr}, *alarms{nullptr};
    size_t offers_size{0}, alarms_size{0};
    void set(Field field, double value) { values[field] = value; mask |= 1U << field; }
  };
  static uint32_t be_(const uint8_t *p, size_t n) {
    uint32_t value = 0; for (size_t i = 0; i < n; ++i) value = value << 8 | p[i]; return value;
  }
  static bool parse_(const uint8_t *p, size_t length, Update &u) {
    uint16_t seen = 0;
    size_t pos = 0;
    while (pos < length) {
      uint16_t tag = p[pos++];
      if (tag >= 0xC0) { if (pos == length) return false; tag = tag << 8 | p[pos++]; }
      size_t n = 0; uint8_t bit = 0;
      switch (tag) {
        case 0xC300: n = 1; bit = 0; break;
        case 0xC302: bit = 1; break;
        case 0xC20A: n = 2; bit = 2; break;
        case 0x2A: n = 1; bit = 3; break;
        case 0xC310: bit = 4; break;
        case 0xC30A: bit = 5; break;
        case 0xC316: bit = 6; break;
        case 0xC20F: n = 1; bit = 7; break;
        default: return false;
      }
      if (seen & (1U << bit)) return false;
      seen |= 1U << bit;
      if (!n) { if (pos == length || p[pos] >= 0xC0) return false; n = p[pos++]; }
      if (n > length - pos) return false;
      const uint8_t *v = p + pos; pos += n;
      if (tag == 0xC300) {
        u.work = v[0] & 127; if (u.work > 7) return false;
        u.has_work = true; u.set(STATUS, u.work);
      } else if (tag == 0xC302) {
        if ((n != 14 && n != 22) || bool(v[0] & 128) != (n == 22)) return false;
        u.measurement_state = v[0] & 127; if (u.measurement_state > 7) return false;
        u.seconds = be_(v + 1, 3); u.wh = be_(v + (n == 14 ? 10 : 18), 4);
        const uint32_t power = be_(v + 4, 2);
        uint32_t voltage = be_(v + 6, 2);
        if (n == 22) { const auto b = be_(v + 8, 2), c = be_(v + 10, 2); if (b > voltage) voltage = b; if (c > voltage) voltage = c; }
        const uint32_t current = be_(v + (n == 14 ? 8 : 12), 2);
        if (power > 25000 || voltage > 5000 || current > 4000 ||
            uint64_t(u.wh) > uint64_t(u.seconds) * 25000 / 3600 + 100) return false;
        u.has_measurement = true;
        if (!u.has_work) u.set(STATUS, u.measurement_state);
        u.set(POWER, power); u.set(VOLTAGE, voltage / 10.0); u.set(CURRENT, current / 100.0); u.set(DURATION, u.seconds);
      } else if (tag == 0xC20A) { const auto amps = be_(v, 2); if (amps > 4000) return false; u.limit = amps; u.set(LIMIT, amps / 100.0); }
      else if (tag == 0x2A) u.set(TEMPERATURE, (v[0] & 128) ? -int(v[0] & 127) : int(v[0]));
      else if (tag == 0xC310 && (!n || n != 1U + 2U * v[0])) return false;
      else if (tag == 0xC30A && (!n || n != 1U + 5U * v[0])) return false;
      if (tag == 0xC310) { u.offers = v; u.offers_size = n; }
      if (tag == 0xC30A) { u.alarms = v; u.alarms_size = n; }
    }
    return u.mask != 0 || u.offers || u.alarms;
  }
  static uint16_t crc_(const uint8_t *data, size_t n) {
    uint16_t crc = 0xFFFF;
    for (size_t i = 0; i < n; ++i) { crc ^= data[i]; for (uint8_t b = 0; b < 8; ++b) crc = (crc >> 1) ^ ((crc & 1) ? 0xA001 : 0); }
    return crc;
  }
  static uint8_t rol_(uint8_t value, uint8_t count) {
    count &= 7; return uint8_t((value << count) | (value >> ((8 - count) & 7)));
  }
  static void derive_(const Key &base, uint16_t nonce, uint8_t *key, uint8_t *iv) {
    const uint8_t r[2] = {uint8_t(nonce >> 8), uint8_t(nonce)}; uint8_t mask[16];
    for (uint8_t i = 0; i < 16; ++i) mask[i] = rol_(uint8_t(r[i & 1] ^ (i * 0x5A)), i & 3) ^ r[1 - (i & 1)];
    for (uint8_t i = 0; i < 16; ++i) {
      key[i] = rol_(base.key[i] ^ mask[i], (mask[i] + i) & 7) ^ mask[(i + 7) & 15];
      iv[i] = rol_(base.iv[i] ^ mask[15 - i], (mask[15 - i] + i) & 7) ^ mask[(i + 11) & 15];
    }
  }
  static void increment_(uint32_t &value) { if (value != UINT32_MAX) ++value; }
  Result fail_() { evidence_.invalidate(); increment_(rejected); return Result::INVALID; }
  inateck_wallbox::PreflightEvidence evidence_{};
  std::array<Key, 24> keys_{};
  std::array<Reading, FIELD_COUNT> readings_{};
  uint32_t clock_[7]{}, hint_{0}, c300_seen_{0}, last_reply_{0}, sent_{0}, generation_{0};
  uint8_t c300_state_{0}, sequence_{0};
  PendingRead pending_kind_{PendingRead::TELEMETRY};
  bool connected_{false}, pending_{false}, has_reply_{false}, c300_valid_{false}, observed_energy_{false};
};
}  // namespace inateck_receiver
