#pragma once

#include <cstdint>
#include "ble_write_gate.hpp"

namespace inateck_wallbox {
// No packets, keys, sockets or automatic retries. Inputs must come from a
// validated adapter. Public receiver/HA adapters remain hardware-locked.
enum class ChargeAction : uint8_t { START, STOP, SET_CURRENT };
enum class ChargePhase : uint8_t {
  IDLE, PREPARED, AWAITING_WRITE, AWAITING_EVIDENCE, ACK_ONLY, EVIDENCE_ONLY,
  CONFIRMED, NO_CHANGE, REJECTED, UNCONFIRMED, EXPIRED, CANCELLED, DISCONNECTED
};
enum class ChargeReason : uint8_t {
  NONE, DISABLED, NO_LINK, BUSY, STALE, UNSUPPORTED, BAD_STATE, ALARM,
  ALREADY_TARGET, INVALID_LIMIT, INSTALLATION_LIMIT, WRITE_TIMEOUT,
  WRITE_FAILED, ACK_REJECTED, FEEDBACK_TIMEOUT, ACK_MISSING, CANCELLED,
  LINK_CHANGED, PREPARATION_EXPIRED, POLICY_CHANGED
};
struct ControlSample {
  uint32_t value{0}, seen{0}, generation{0};
  bool valid{false};
};
struct ControlSnapshot {
  bool connected{false};
  uint32_t generation{0};
  ControlSample product{}, work{}, alarm{}, charge_writable{},
                current_writable{}, offered_levels{}, limit{};
};
// Local operator configuration, never a measured/decoded device field. There
// is no implicit opt-in or default installation ceiling. Hardware acceptance
// remains a separate constructor input and cannot be changed by this policy.
struct ControlPolicy {
  bool owner_enabled{false};
  uint8_t installation_limit{0};
};
struct ControlFeedback {
  ControlSample work{}, power_w{}, limit{};
};

class ChargeTransaction {
 public:
  static constexpr uint32_t MAX_AGE_MS = 5000;
  static constexpr uint32_t PREPARE_MS = 2000;
  static constexpr uint32_t FEEDBACK_MS = 12000;
  static constexpr uint32_t STOP_STABLE_MS = 2000;
  // Provisional telemetry thresholds, not a physical meter/safety calibration.
  static constexpr uint32_t START_MIN_W = 100, STOP_MAX_W = 50;

  explicit ChargeTransaction(inateck_link::BleWriteGate &writer,
                             ControlPolicy policy = {}, bool hardware_accepted = false)
      : writer_(writer), policy_(policy), hardware_accepted_(hardware_accepted) {}

  ControlPolicy policy() const { return policy_; }
  void set_policy(ControlPolicy policy, uint32_t now) {
    tick(now);
    if (policy.owner_enabled == policy_.owner_enabled &&
        policy.installation_limit == policy_.installation_limit) return;
    policy_ = policy;
    if (pending()) {
      if (!dispatched_) writer_.complete(ticket_, now);
      // A sent command cannot be undone. Retain its outstanding completion
      // ownership, stop monitoring and never dispatch an inverse/retry.
      finish_(ChargePhase::CANCELLED, ChargeReason::POLICY_CHANGED, now);
    }
  }

  ChargePhase phase() const { return phase_; }
  ChargeReason reason() const { return reason_; }
  uint32_t ticket() const { return ticket_; }
  bool acknowledged() const { return ack_ok_; }
  bool target_observed() const { return target_; }
  bool effect_observed() const { return effect_; }
  bool dispatched() const { return dispatched_; }
  bool pending() const {
    return phase_ == ChargePhase::PREPARED || phase_ == ChargePhase::AWAITING_WRITE ||
      phase_ == ChargePhase::AWAITING_EVIDENCE || phase_ == ChargePhase::ACK_ONLY ||
      phase_ == ChargePhase::EVIDENCE_ONLY;
  }

  // Returns an arbiter ticket, never a command payload. Zero means no permission.
  // The caller must share this exact writer with reads and all other writers.
  uint32_t begin(ChargeAction action, uint8_t amps, const ControlSnapshot &snapshot, uint32_t now) {
    tick(now);
    if (pending()) return 0;  // A competing UI click cannot replace this request.
    ticket_ = 0;
    ack_ok_ = target_ = effect_ = dispatched_ = stop_first_ = have_feedback_ = false;
    const auto refusal = validate_(action, amps, snapshot, now);
    if (refusal != ChargeReason::NONE) {
      phase_ = refusal == ChargeReason::ALREADY_TARGET ? ChargePhase::NO_CHANGE : ChargePhase::REJECTED;
      reason_ = refusal; return 0;
    }
    const auto ticket = writer_.begin(now);
    if (!ticket) { phase_ = ChargePhase::REJECTED; reason_ = ChargeReason::BUSY; return 0; }
    action_ = action; amps_ = amps; ticket_ = ticket; generation_ = snapshot.generation;
    prepared_ = now; phase_ = ChargePhase::PREPARED; reason_ = ChargeReason::NONE;
    ack_ok_ = target_ = effect_ = dispatched_ = stop_first_ = false;
    last_query_ = 0;
    have_feedback_ = false;
    return ticket;
  }

  // Recheck immediately before the adapter hands bytes to its transport.
  // The coordinator cannot enforce a caller that bypasses this boundary.
  bool dispatch(uint32_t ticket, uint8_t sequence, const ControlSnapshot &snapshot, uint32_t now) {
    tick(now);
    if (ticket != ticket_ || phase_ != ChargePhase::PREPARED || !writer_.owns(ticket)) return false;
    auto refusal = validate_(action_, amps_, snapshot, now);
    if (snapshot.generation != generation_) refusal = ChargeReason::LINK_CHANGED;
    if (sequence < 4 || sequence > 27) refusal = ChargeReason::UNSUPPORTED;
    if (refusal != ChargeReason::NONE) {
      writer_.complete(ticket_, now); phase_ = ChargePhase::REJECTED; reason_ = refusal;
      return false;
    }
    sent_ = now; sequence_ = sequence; dispatched_ = true;
    write_ticket_ = ticket; write_outstanding_ = true;
    phase_ = ChargePhase::AWAITING_WRITE;
    return true;
  }

  // Completion still releases only its own GATT ticket after cancellation.
  // Reported write failure can leave delivery uncertain; it never triggers retry.
  bool write_complete(uint32_t ticket, bool success, uint32_t now) {
    tick(now);
    if (!write_outstanding_ || ticket != write_ticket_) return false;
    const bool owned = writer_.complete(ticket, now);
    write_outstanding_ = false;
    if (!pending() || ticket != ticket_ || phase_ != ChargePhase::AWAITING_WRITE) return false;
    if (!owned || !success) {
      finish_(ChargePhase::UNCONFIRMED, owned ? ChargeReason::WRITE_FAILED : ChargeReason::WRITE_TIMEOUT, now);
      return false;
    }
    written_ = now;
    phase_ = ack_ok_ ? ChargePhase::ACK_ONLY : ChargePhase::AWAITING_EVIDENCE;
    return true;
  }

  bool acknowledgement(uint32_t ticket, uint32_t generation, uint8_t sequence, uint8_t result, uint32_t now) {
    tick(now);
    if (!pending() || !dispatched_ || ticket != ticket_ || generation != generation_ || sequence != sequence_) return false;
    if (result != 0) {
      finish_(ChargePhase::REJECTED, ChargeReason::ACK_REJECTED, now);
      return true;
    }
    ack_ok_ = true;
    if (phase_ != ChargePhase::AWAITING_WRITE) update_phase_(now);
    return true;
  }

  // query_id is nonzero and strictly increasing within this command. The adapter
  // must first correlate a *new read reply* to a query issued after write completion.
  // Arbitrary notifications, retained data and write ACKs are not such evidence.
  bool feedback(uint32_t ticket, uint32_t generation, uint32_t query_id,
                uint32_t query_started, const ControlFeedback &sample, uint32_t now) {
    tick(now);
    if (!pending() || phase_ == ChargePhase::PREPARED || phase_ == ChargePhase::AWAITING_WRITE ||
        ticket != ticket_ || generation != generation_ || !query_id || query_id <= last_query_ ||
        int32_t(query_started - written_) < 0 || uint32_t(now - query_started) > FEEDBACK_MS ||
        (have_feedback_ && int32_t(query_started - last_feedback_at_) < 0)) return false;
    if (action_ == ChargeAction::SET_CURRENT) {
      if (!feedback_sample_(sample.limit, query_started, now) || sample.limit.value > 32) return false;
      target_ = effect_ = sample.limit.value == amps_;
    } else {
      if (!feedback_sample_(sample.work, query_started, now) || sample.work.value > 7 ||
          !feedback_sample_(sample.power_w, query_started, now) || sample.power_w.value > 25000 ||
          sample.work.seen != sample.power_w.seen) return false;
      target_ = sample.work.value == (action_ == ChargeAction::START ? 4U : 5U);
      if (action_ == ChargeAction::START) effect_ = target_ && sample.power_w.value >= START_MIN_W;
      else {
        const bool quiet = target_ && sample.power_w.value <= STOP_MAX_W;
        if (!quiet) { stop_first_ = false; effect_ = false; }
        else if (!stop_first_) { stop_first_ = true; stop_seen_ = now; effect_ = false; }
        else effect_ = uint32_t(query_started - stop_seen_) >= STOP_STABLE_MS;
      }
    }
    last_query_ = query_id;
    last_feedback_at_ = now; have_feedback_ = true;
    update_phase_(now);
    return true;
  }

  void connection_changed(bool connected, uint32_t generation, uint32_t now) {
    if (pending() && (!connected || generation != generation_)) {
      if (!dispatched_) writer_.complete(ticket_, now);
      finish_(ChargePhase::DISCONNECTED, ChargeReason::LINK_CHANGED, now);
    }
    // Actual BLE callbacks, not this coordinator, own writer.connected/disconnected.
  }
  bool cancel(uint32_t ticket, uint32_t now) {
    if (!pending() || ticket != ticket_) return false;
    if (!dispatched_) writer_.complete(ticket_, now);
    finish_(ChargePhase::CANCELLED, ChargeReason::CANCELLED, now);
    return true;
  }
  void tick(uint32_t now) {
    writer_.expire(now);
    if (!pending()) return;
    if (phase_ == ChargePhase::PREPARED) {
      if (uint32_t(now - prepared_) > PREPARE_MS || !writer_.owns(ticket_)) {
        writer_.complete(ticket_, now);
        finish_(ChargePhase::EXPIRED, ChargeReason::PREPARATION_EXPIRED, now);
      }
    } else if (phase_ == ChargePhase::AWAITING_WRITE && !writer_.owns(ticket_))
      finish_(ChargePhase::UNCONFIRMED, ChargeReason::WRITE_TIMEOUT, now);
    else if (uint32_t(now - sent_) > FEEDBACK_MS)
      finish_(ChargePhase::UNCONFIRMED, effect_ && !ack_ok_ ? ChargeReason::ACK_MISSING : ChargeReason::FEEDBACK_TIMEOUT, now);
  }

 private:
  static int level_index_(uint8_t amps) {
    constexpr uint8_t levels[] = {6, 8, 10, 13, 16, 20, 24, 32};
    for (int i = 0; i < 8; ++i) if (levels[i] == amps) return i;
    return -1;
  }
  bool fresh_(const ControlSample &value, uint32_t generation, uint32_t now) const {
    return value.valid && value.generation == generation && uint32_t(now - value.seen) <= MAX_AGE_MS &&
      (!barrier_ || barrier_generation_ != generation || int32_t(value.seen - barrier_seen_) > 0);
  }
  bool feedback_sample_(const ControlSample &value, uint32_t query_started, uint32_t now) const {
    return fresh_(value, generation_, now) && int32_t(value.seen - sent_) > 0 &&
      int32_t(value.seen - query_started) >= 0;
  }
  ChargeReason validate_(ChargeAction action, uint8_t amps, const ControlSnapshot &s, uint32_t now) const {
    if (!hardware_accepted_ || !policy_.owner_enabled) return ChargeReason::DISABLED;
    if (!s.connected || !s.generation) return ChargeReason::NO_LINK;
    if (action != ChargeAction::START && action != ChargeAction::STOP && action != ChargeAction::SET_CURRENT) return ChargeReason::UNSUPPORTED;
    if (action != ChargeAction::SET_CURRENT && amps != 0) return ChargeReason::INVALID_LIMIT;
    if (!fresh_(s.product, s.generation, now) || !fresh_(s.work, s.generation, now) ||
        !fresh_(s.alarm, s.generation, now)) return ChargeReason::STALE;
    if (s.product.value != 0x500021 || s.alarm.value > 1) return ChargeReason::UNSUPPORTED;
    if (s.work.value > 7 || s.work.value == 2 || s.work.value == 7) return ChargeReason::BAD_STATE;
    if (action == ChargeAction::STOP) {
      if (!fresh_(s.charge_writable, s.generation, now) || s.charge_writable.value != 1) return ChargeReason::UNSUPPORTED;
      if (s.work.value == 5) return ChargeReason::ALREADY_TARGET;
      return s.work.value == 3 || s.work.value == 4 ? ChargeReason::NONE : ChargeReason::BAD_STATE;
    }
    const auto ceiling = policy_.installation_limit;
    if (ceiling < 6 || ceiling > 32) return ChargeReason::INSTALLATION_LIMIT;
    if (!fresh_(s.limit, s.generation, now) || !fresh_(s.offered_levels, s.generation, now)) return ChargeReason::STALE;
    const int current = s.limit.value <= 32 ? level_index_(uint8_t(s.limit.value)) : -1;
    if (!s.offered_levels.value || s.offered_levels.value > 255 || current < 0 ||
        !(s.offered_levels.value & (1U << current))) return ChargeReason::UNSUPPORTED;
    if (action == ChargeAction::START) {
      if (!fresh_(s.charge_writable, s.generation, now) || s.charge_writable.value != 1) return ChargeReason::UNSUPPORTED;
      if (s.limit.value > ceiling) return ChargeReason::INSTALLATION_LIMIT;
      if (s.alarm.value) return ChargeReason::ALARM;
      if (s.work.value == 4) return ChargeReason::ALREADY_TARGET;
      return s.work.value == 1 || s.work.value == 3 || s.work.value == 5 ? ChargeReason::NONE : ChargeReason::BAD_STATE;
    }
    if (!fresh_(s.current_writable, s.generation, now) || s.current_writable.value != 1) return ChargeReason::UNSUPPORTED;
    const int requested = level_index_(amps);
    if (requested < 0 || !(s.offered_levels.value & (1U << requested))) return ChargeReason::INVALID_LIMIT;
    if (amps > ceiling) return ChargeReason::INSTALLATION_LIMIT;
    if (s.alarm.value && amps > s.limit.value) return ChargeReason::ALARM;
    return amps == s.limit.value ? ChargeReason::ALREADY_TARGET : ChargeReason::NONE;
  }
  void finish_(ChargePhase phase, ChargeReason reason, uint32_t now) {
    phase_ = phase; reason_ = reason;
    if (dispatched_) { barrier_ = true; barrier_generation_ = generation_; barrier_seen_ = now; }
  }
  void update_phase_(uint32_t now) {
    if (ack_ok_ && effect_) finish_(ChargePhase::CONFIRMED, ChargeReason::NONE, now);
    else if (target_ || effect_) phase_ = ChargePhase::EVIDENCE_ONLY;
    else phase_ = ack_ok_ ? ChargePhase::ACK_ONLY : ChargePhase::AWAITING_EVIDENCE;
  }
  inateck_link::BleWriteGate &writer_;
  ControlPolicy policy_{};
  uint8_t amps_{0}, sequence_{0};
  bool hardware_accepted_{false}, ack_ok_{false}, target_{false}, effect_{false}, dispatched_{false},
       stop_first_{false}, barrier_{false}, have_feedback_{false}, write_outstanding_{false};
  ChargeAction action_{ChargeAction::STOP};
  ChargePhase phase_{ChargePhase::IDLE};
  ChargeReason reason_{ChargeReason::NONE};
  uint32_t ticket_{0}, generation_{0}, prepared_{0}, sent_{0}, written_{0}, last_query_{0},
           stop_seen_{0}, barrier_generation_{0}, barrier_seen_{0}, last_feedback_at_{0}, write_ticket_{0};
};
}  // namespace inateck_wallbox
