#pragma once
#include <string>
#include <vector>
#include "charge_transaction.hpp"

namespace inateck_wallbox {
// Transport boundary. Only an adapter may validate/decode samples; no key or
// protocol implementation lives here. Native tests supply a fake transport.
class ControlTransport {
 public:
  virtual ~ControlTransport() = default;
  virtual uint32_t now() const = 0;
  virtual ControlSnapshot snapshot() const = 0;
  virtual std::vector<uint8_t> command(ChargeAction, uint8_t amps, uint8_t sequence) = 0;
  virtual std::vector<uint8_t> query(uint8_t sequence) = 0;
  virtual bool write(const std::vector<uint8_t> &, uint32_t ticket, uint32_t generation) = 0;
  virtual void abandon_query(uint8_t sequence) = 0;
};
inline const char *phase_name(ChargePhase phase) {
  static const char *const names[] = {"idle", "prepared", "awaiting_write", "awaiting_evidence", "ack_only", "evidence_only", "confirmed", "no_change", "rejected", "unconfirmed", "expired", "cancelled", "disconnected"};
  const auto i = unsigned(phase); return i < sizeof(names)/sizeof(*names) ? names[i] : "unconfirmed";
}
inline const char *reason_name(ChargeReason reason) {
  static const char *const names[] = {"none", "disabled", "no_link", "busy", "stale", "unsupported", "bad_state", "alarm", "already_target", "invalid_limit", "installation_limit", "write_timeout", "write_failed", "ack_rejected", "feedback_timeout", "ack_missing", "cancelled", "link_changed", "preparation_expired", "policy_changed"};
  const auto i = unsigned(reason); return i < sizeof(names)/sizeof(*names) ? names[i] : "unsupported";
}
struct BridgeReply {
  const char *phase{"locked"}, *reason{"hardware_not_accepted"};
  bool pending{false}, dispatched{false}, ack{false}, effect{false};
};
class ControlBridge {
 public:
  static constexpr uint32_t QUERY_TIMEOUT_MS = 2500, QUERY_INTERVAL_MS = 2000;
  ControlBridge(inateck_link::BleWriteGate &gate, ControlTransport &io, ControlPolicy policy = {}, bool accepted = false)
    : gate_(gate), io_(io), transaction_(gate, policy, accepted), accepted_(accepted) {}
  void identity(const std::string &target, const std::string &boot) { target_ = target; boot_ = boot; }
  bool accepted() const { return accepted_; }
  uint8_t ceiling() const { return transaction_.policy().installation_limit; }
  bool owner_enabled() const { return transaction_.policy().owner_enabled; }
  // Local configuration only. No RPC/packet operation changes owner consent.
  void set_policy(ControlPolicy policy) { transaction_.set_policy(policy, io_.now()); }
  const std::string &boot() const { return boot_; }
  const std::string &target() const { return target_; }
  const std::string &request_id() const { return request_; }
  bool busy() const { return transaction_.pending(); }
  BridgeReply diagnostic_state() const { return state_(); }
  // Public firmware constructs accepted=false; no network request can unlock it.
  BridgeReply request(const std::string &operation, const std::string &id,
                      const std::string &target, const std::string &boot,
                      const std::string &action, int amps) {
    if (!hex_(id, 32)) return failure_("invalid_request");
    if (operation == "inspect" && (target.empty() || target == target_))
      return !accepted_ ? BridgeReply{} : !owner_enabled() ? failure_("disabled") : state_();
    if (target != target_) return failure_("target_mismatch");
    if (boot != boot_) return failure_("boot_changed");
    if (!accepted_) return {};
    if (operation == "status") return id == request_ ? state_() : failure_("not_found");
    if (operation == "cancel") {
      if (id != request_) return failure_("not_found");
      transaction_.cancel(transaction_.ticket(), io_.now()); return state_();
    }
    if (operation != "submit") return failure_("invalid_request");
    ChargeAction intent;
    if (action == "start") intent = ChargeAction::START;
    else if (action == "stop") intent = ChargeAction::STOP;
    else if (action == "set_current") intent = ChargeAction::SET_CURRENT;
    else return failure_("invalid_request");
    if (amps < 0 || amps > 32 || (intent != ChargeAction::SET_CURRENT && amps != 0)) return failure_("invalid_limit");
    if (id == request_) return action == action_ && amps == amps_ ? state_() : failure_("request_conflict");
    if (transaction_.pending() || write_ticket_) return failure_("busy");
    const auto ticket = transaction_.begin(intent, uint8_t(amps), io_.snapshot(), io_.now());
    request_ = id; action_ = action; amps_ = amps;
    if (!ticket) return state_();
    control_sequence_ = uint8_t(4 + (control_sequence_counter_++ % 24));
    const auto frame = io_.command(intent, uint8_t(amps), control_sequence_);
    if (frame.empty()) { transaction_.cancel(ticket, io_.now()); return failure_("encoding_unavailable"); }
    const auto dispatch_snapshot = io_.snapshot();
    if (!transaction_.dispatch(ticket, control_sequence_, dispatch_snapshot, io_.now())) return state_();
    generation_ = dispatch_snapshot.generation;
    query_id_ = 0; last_query_at_ = io_.now(); queried_ = false;
    write_ticket_ = ticket; write_generation_ = generation_; control_write_ = true;
    if (!io_.write(frame, ticket, generation_)) write_result(ticket, generation_, false);
    return state_();
  }
  void write_result(uint32_t ticket, uint32_t generation, bool success) {
    if (!write_ticket_ || ticket != write_ticket_ || generation != write_generation_) return;
    write_ticket_ = 0;
    if (control_write_) transaction_.write_complete(ticket, success, io_.now());
    else {
      gate_.complete(ticket, io_.now());
      if (!success && query_waiting_) { io_.abandon_query(query_sequence_); query_waiting_ = false; }
    }
  }
  void ack(uint32_t generation, uint8_t sequence, uint8_t result) {
    transaction_.acknowledgement(transaction_.ticket(), generation, sequence, result, io_.now());
  }
  void read_reply(uint32_t generation, uint8_t sequence, const ControlFeedback &sample) {
    if (!query_waiting_ || generation != generation_ || sequence != query_sequence_) return;
    query_waiting_ = false;
    transaction_.feedback(transaction_.ticket(), generation, query_id_, query_started_, sample, io_.now());
  }
  void connection(bool connected, uint32_t generation) {
    transaction_.connection_changed(connected, generation, io_.now());
    if (!connected || generation != generation_) {
      if (query_waiting_) io_.abandon_query(query_sequence_);
      query_waiting_ = false; write_ticket_ = 0;
    }
    generation_ = generation;
  }
  void loop() {
    const auto now = io_.now(); transaction_.tick(now);
    if (!transaction_.pending()) {
      if (query_waiting_) io_.abandon_query(query_sequence_);
      query_waiting_ = false; return;
    }
    if (write_ticket_ && !gate_.owns(write_ticket_)) {
      write_ticket_ = 0;
      if (query_waiting_) io_.abandon_query(query_sequence_);
      query_waiting_ = false;
    }
    if (query_waiting_ && uint32_t(now - query_started_) > QUERY_TIMEOUT_MS) {
      io_.abandon_query(query_sequence_); query_waiting_ = false;
    }
    const auto phase = transaction_.phase();
    if (phase == ChargePhase::PREPARED || phase == ChargePhase::AWAITING_WRITE || write_ticket_ || query_waiting_ || gate_.quarantined()) return;
    if (queried_ && uint32_t(now - last_query_at_) < QUERY_INTERVAL_MS) return;
    // Eight reserved read slots, no reuse inside one bounded command.
    if (query_id_ >= 8) return;
    const auto ticket = gate_.begin(now); if (!ticket) return;
    static constexpr uint8_t sequences[] = {0, 1, 2, 3, 28, 29, 30, 31};
    query_sequence_ = sequences[query_id_];
    const auto frame = io_.query(query_sequence_);
    if (frame.empty()) { gate_.complete(ticket, now); return; }
    ++query_id_; query_started_ = last_query_at_ = now; queried_ = query_waiting_ = true;
    write_ticket_ = ticket; write_generation_ = generation_; control_write_ = false;
    if (!io_.write(frame, ticket, generation_)) write_result(ticket, generation_, false);
  }
 private:
  static bool hex_(const std::string &v, size_t n) {
    if (v.size() != n) return false;
    for (auto c : v) if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    return true;
  }
  static BridgeReply failure_(const char *reason) { return {"rejected", reason, false, false, false, false}; }
  BridgeReply state_() const {
    return {phase_name(transaction_.phase()), reason_name(transaction_.reason()), transaction_.pending(),
      transaction_.dispatched(), transaction_.acknowledged(), transaction_.effect_observed()};
  }
  inateck_link::BleWriteGate &gate_;
  ControlTransport &io_;
  ChargeTransaction transaction_;
  uint8_t control_sequence_{4}, query_sequence_{0};
  bool accepted_{false}, control_write_{false}, query_waiting_{false}, queried_{false};
  int amps_{0};
  std::string target_{}, boot_{}, request_{}, action_{};
  uint32_t generation_{0}, write_ticket_{0}, write_generation_{0}, query_id_{0}, query_started_{0}, last_query_at_{0}, control_sequence_counter_{0};
};
}  // namespace inateck_wallbox
