#pragma once
#include <cstdint>

namespace inateck_wallbox {
enum class ReadKind : uint8_t { NONE, TELEMETRY, METADATA, DEVICE_INFO };

// One telemetry poll per interval; at most one extra read after its matching
// reply, alternating metadata and device info. No retries or commands.
class ReadCycle {
 public:
  static constexpr uint32_t STARTUP_MS = 3000, INTERVAL_MS = 20000,
                            EXTRA_WINDOW_MS = 5000;
  void connection(bool online, uint32_t now) {
    online_ = online; connected_at_ = now;
    cycled_ = waiting_ = extra_due_ = false;
    extra_ = ReadKind::METADATA;
  }
  ReadKind next(uint32_t now) const {
    if (!online_ || uint32_t(now - connected_at_) < STARTUP_MS) return ReadKind::NONE;
    if (!cycled_ || uint32_t(now - cycle_at_) >= INTERVAL_MS) return ReadKind::TELEMETRY;
    return extra_due_ && uint32_t(now - replied_at_) <= EXTRA_WINDOW_MS
      ? extra_ : ReadKind::NONE;
  }
  bool sent(ReadKind kind, uint8_t sequence, uint32_t now) {
    if (kind == ReadKind::NONE || kind != next(now)) return false;
    if ((kind == ReadKind::TELEMETRY && sequence > 3) ||
        (kind != ReadKind::TELEMETRY && (sequence < 28 || sequence > 31))) return false;
    if (kind == ReadKind::TELEMETRY) {
      cycled_ = waiting_ = true; cycle_at_ = now; sequence_ = sequence;
    } else {
      extra_ = kind == ReadKind::METADATA ? ReadKind::DEVICE_INFO : ReadKind::METADATA;
    }
    extra_due_ = false;
    return true;
  }
  bool telemetry_reply(uint8_t sequence, uint32_t now) {
    if (!online_ || !waiting_ || sequence != sequence_ ||
        uint32_t(now - cycle_at_) >= INTERVAL_MS) return false;
    waiting_ = false; extra_due_ = true; replied_at_ = now;
    return true;
  }
 private:
  uint32_t connected_at_{0}, cycle_at_{0}, replied_at_{0};
  uint8_t sequence_{0};
  ReadKind extra_{ReadKind::METADATA};
  bool online_{false}, cycled_{false}, waiting_{false}, extra_due_{false};
};
}  // namespace inateck_wallbox
