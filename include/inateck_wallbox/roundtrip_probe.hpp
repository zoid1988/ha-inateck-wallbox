#pragma once

#include <cstdint>
#include <limits>

namespace inateck_link {

// Diagnostic handshake only. No radio, charger command, payload queue or I/O.
// HA requests a nonce, sees its echo, confirms that nonce, then sees confirmation.
class RoundtripProbe {
 public:
  static constexpr uint32_t MAX_NONCE = 2147483646U;
  static constexpr uint32_t CONFIRM_TIMEOUT_MS = 20000;
  static constexpr uint32_t FRESH_MS = 90000;

  void tick(uint32_t now) {
    const uint32_t delta = sampled_ ? uint32_t(now - previous_tick_) : 0;
    sampled_ = true;
    previous_tick_ = now;
    if (ever_confirmed_)
      confirmed_age_ = add_(confirmed_age_, delta);
    if (pending_) {
      pending_age_ = add_(pending_age_, delta);
      if (pending_age_ > CONFIRM_TIMEOUT_MS) {
        pending_ = false;
        timeouts_ = add_(timeouts_, 1);
      }
    }
  }

  bool request(uint32_t nonce, uint32_t now) {
    tick(now);
    if (nonce == 0 || nonce > MAX_NONCE || nonce == received_nonce_ || pending_) {
      rejected_ = add_(rejected_, 1);
      return false;
    }
    received_nonce_ = nonce;
    pending_age_ = 0;
    pending_ = true;
    requests_ = add_(requests_, 1);
    return true;
  }

  bool confirm(uint32_t nonce, uint32_t now) {
    tick(now);
    if (!pending_ || nonce != received_nonce_) {
      rejected_ = add_(rejected_, 1);
      return false;
    }
    pending_ = false;
    confirmed_nonce_ = nonce;
    confirmed_age_ = 0;
    ever_confirmed_ = true;
    confirmed_ = add_(confirmed_, 1);
    return true;
  }

  bool fresh(uint32_t now) {
    tick(now);
    return ever_confirmed_ && confirmed_age_ <= FRESH_MS;
  }
  bool enabled() const { return ever_confirmed_; }
  bool pending() const { return pending_; }
  uint32_t received_nonce() const { return received_nonce_; }
  uint32_t confirmed_nonce() const { return confirmed_nonce_; }
  uint32_t confirmed_age_ms() const { return confirmed_age_; }
  uint32_t requests() const { return requests_; }
  uint32_t confirmations() const { return confirmed_; }
  uint32_t rejected() const { return rejected_; }
  uint32_t timeouts() const { return timeouts_; }

 private:
  static uint32_t add_(uint32_t a, uint32_t b) {
    const auto maximum = std::numeric_limits<uint32_t>::max();
    return b > maximum - a ? maximum : a + b;
  }
  uint32_t previous_tick_{0};
  uint32_t received_nonce_{0};
  uint32_t confirmed_nonce_{0};
  uint32_t pending_age_{0};
  uint32_t confirmed_age_{0};
  uint32_t requests_{0};
  uint32_t confirmed_{0};
  uint32_t rejected_{0};
  uint32_t timeouts_{0};
  bool sampled_{false};
  bool pending_{false};
  bool ever_confirmed_{false};
};

}  // namespace inateck_link
