#pragma once

#include <cstdint>
#include <limits>

namespace inateck_link {

// Transport-free arbitration only. Contains no payloads, timers, retries or I/O.
// The adapter must stop pending automations and reconnect after a timeout.
// A GATT completion releases ownership; it does not confirm a charger setting.
class BleWriteGate {
 public:
  static constexpr uint32_t TIMEOUT_MS = 3000;

  void connected() {
    connected_ = true;
    quarantined_ = false;
    recovery_pending_ = false;
    active_ticket_ = 0;
    has_frame_ = false;
    increment_(connections_);
  }

  void disconnected() {
    if (connected_)
      increment_(disconnects_);
    connected_ = false;
    active_ticket_ = 0;
    has_frame_ = false;
    // Keep a timeout quarantine until a completed new connection, not a TCP/API event.
  }

  uint32_t begin(uint32_t now) {
    // A caller cannot revive an expired transaction by arriving before tick().
    expire(now);
    if (!connected_ || quarantined_ || active_ticket_ != 0) {
      increment_(rejected_);
      return 0;
    }
    // Saturation stops new work instead of reusing an old completion token.
    if (sequence_ == std::numeric_limits<uint32_t>::max()) {
      quarantined_ = true;
      increment_(rejected_);
      return 0;
    }
    active_ticket_ = ++sequence_;
    started_at_ = now;
    return active_ticket_;
  }

  bool complete(uint32_t ticket, uint32_t now) {
    expire(now);
    if (!connected_ || quarantined_ || ticket == 0 || ticket != active_ticket_)
      return false;
    active_ticket_ = 0;
    increment_(completed_);
    return true;
  }

  bool expire(uint32_t now) {
    if (active_ticket_ == 0 || quarantined_ || uint32_t(now - started_at_) <= TIMEOUT_MS)
      return false;
    active_ticket_ = 0;
    quarantined_ = true;
    recovery_pending_ = true;
    increment_(timeouts_);
    return true;
  }

  // Exactly one request per timeout, even if begin()/complete() noticed it first.
  bool take_recovery_request() {
    const bool pending = recovery_pending_;
    recovery_pending_ = false;
    return pending;
  }

  void valid_frame(uint32_t now) {
    if (!connected_ || quarantined_)
      return;
    has_frame_ = true;
    last_frame_at_ = now;
    increment_(frames_);
  }

  bool has_frame() const { return connected_ && !quarantined_ && has_frame_; }
  uint32_t frame_age_ms(uint32_t now) const { return uint32_t(now - last_frame_at_); }
  bool busy() const { return active_ticket_ != 0; }
  bool owns(uint32_t ticket) const {
    return connected_ && !quarantined_ && ticket != 0 && ticket == active_ticket_;
  }
  bool quarantined() const { return quarantined_; }
  uint32_t timeouts() const { return timeouts_; }
  uint32_t rejected() const { return rejected_; }
  uint32_t completed() const { return completed_; }
  uint32_t connections() const { return connections_; }
  uint32_t disconnects() const { return disconnects_; }
  uint32_t frames() const { return frames_; }

 private:
  static void increment_(uint32_t &value) {
    if (value != std::numeric_limits<uint32_t>::max())
      ++value;
  }
  uint32_t sequence_{0};
  uint32_t active_ticket_{0};
  uint32_t started_at_{0};
  uint32_t last_frame_at_{0};
  uint32_t timeouts_{0};
  uint32_t rejected_{0};
  uint32_t completed_{0};
  uint32_t connections_{0};
  uint32_t disconnects_{0};
  uint32_t frames_{0};
  bool connected_{false};
  bool quarantined_{false};
  bool recovery_pending_{false};
  bool has_frame_{false};
};

}  // namespace inateck_link
