#include <inateck_wallbox/charge_transaction.hpp>
#include <cassert>
#include <iostream>
#include <string>

using namespace inateck_wallbox;
using A = ChargeAction;
using P = ChargePhase;
using R = ChargeReason;
ControlSample value(uint32_t v, uint32_t now, uint32_t generation = 1) {
  return {v, now, generation, true};
}
ControlSnapshot snapshot(uint32_t now, uint32_t state = 1, uint32_t generation = 1) {
  ControlSnapshot s;
  s.connected = true; s.generation = generation;
  s.product = value(0x500021, now, generation); s.work = value(state, now, generation);
  s.alarm = value(0, now, generation);
  s.charge_writable = value(1, now, generation); s.current_writable = value(1, now, generation);
  s.offered_levels = value(255, now, generation); s.limit = value(10, now, generation);
  return s;
}
ControlFeedback feedback(uint32_t now, uint32_t state = 4, uint32_t power = 1500, uint32_t limit = 10, uint32_t generation = 1) {
  return {value(state, now, generation), value(power, now, generation), value(limit, now, generation)};
}
struct Fixture {
  inateck_link::BleWriteGate gate;
  ChargeTransaction control;
  uint32_t ticket{0};
  Fixture(uint8_t ceiling = 16, bool enabled = true) : control(gate, ControlPolicy{true, ceiling}, enabled) { gate.connected(); }
  void send(A action = A::START, uint8_t amps = 0, uint32_t now = 100) {
    const auto s = snapshot(now, action == A::STOP ? 4 : 1);
    ticket = control.begin(action, amps, s, now); assert(ticket);
    assert(control.dispatch(ticket, 7, s, now));
  }
  void written(uint32_t now = 101) { assert(control.write_complete(ticket, true, now)); }
  void ack(uint32_t now = 102) { assert(control.acknowledgement(ticket, 1, 7, 0, now)); }
};
int main(int argc, char **argv) {
  assert(argc == 2);
  const std::string test = argv[1];
  if (test == "disabled") {
    Fixture f(16, false); assert(!f.control.begin(A::START, 0, snapshot(0), 0));
    assert(f.control.reason() == R::DISABLED && !f.gate.busy());
  } else if (test == "owner_defaults") {
    inateck_link::BleWriteGate gate; gate.connected();
    ChargeTransaction no_policy(gate, {}, true);
    for (auto action : {A::START,A::STOP,A::SET_CURRENT}) {
      assert(!no_policy.begin(action, action == A::SET_CURRENT ? 6 : 0,
          snapshot(100, action == A::STOP ? 4 : 1), 100));
      assert(no_policy.reason() == R::DISABLED && !gate.busy());
    }
    ChargeTransaction locked(gate, ControlPolicy{true,16}, false);
    assert(!locked.begin(A::START,0,snapshot(100),100));
    assert(locked.reason() == R::DISABLED);
  } else if (test == "policy_revoke_prepared") {
    Fixture f; const auto t = f.control.begin(A::START,0,snapshot(100),100); assert(t);
    f.control.set_policy(ControlPolicy{false,16},101);
    assert(f.control.phase() == P::CANCELLED && f.control.reason() == R::POLICY_CHANGED);
    assert(!f.control.dispatched() && !f.gate.busy());
    assert(!f.control.dispatch(t,7,snapshot(102),102));
    f.control.set_policy(ControlPolicy{true,16},103); f.control.tick(104);
    assert(f.control.phase() == P::CANCELLED && !f.control.dispatched());
    assert(f.control.begin(A::START,0,snapshot(105),105));
  } else if (test == "policy_revoke_sent") {
    Fixture f; f.send(); const auto t = f.ticket;
    f.control.set_policy(ControlPolicy{false,16},101);
    assert(f.control.phase() == P::CANCELLED && f.control.dispatched() && f.gate.busy());
    assert(!f.control.effect_observed());
    assert(!f.control.write_complete(t,true,102) && !f.gate.busy());
    assert(!f.control.acknowledgement(t,1,7,0,103));
    f.control.set_policy(ControlPolicy{true,16},104);
    assert(!f.control.begin(A::START,0,snapshot(100),105));
    assert(f.control.reason() == R::STALE);
    assert(f.control.begin(A::START,0,snapshot(106),106));
  } else if (test == "policy_ceiling_change") {
    Fixture f; const auto t = f.control.begin(A::SET_CURRENT,13,snapshot(100),100); assert(t);
    f.control.set_policy(ControlPolicy{true,10},101);
    assert(!f.control.dispatch(t,7,snapshot(102),102) && !f.control.dispatched());
    assert(!f.control.begin(A::SET_CURRENT,13,snapshot(103),103));
    assert(f.control.reason() == R::INSTALLATION_LIMIT);
    assert(f.control.begin(A::SET_CURRENT,6,snapshot(104),104));
  } else if (test == "same_policy_keeps_intent") {
    Fixture f; const auto t = f.control.begin(A::START,0,snapshot(100),100); assert(t);
    f.control.set_policy(ControlPolicy{true,16},101);
    assert(f.control.phase() == P::PREPARED && f.gate.owns(t));
    assert(f.control.dispatch(t,7,snapshot(102),102));
  } else if (test == "guard") {
    Fixture f; auto s = snapshot(100);
    s.connected = false; assert(!f.control.begin(A::START, 0, s, 100)); assert(f.control.reason() == R::NO_LINK);
    s = snapshot(0); assert(!f.control.begin(A::START, 0, s, 5001)); assert(f.control.reason() == R::STALE);
    s = snapshot(100); s.product.value = 42; assert(!f.control.begin(A::START, 0, s, 100)); assert(f.control.reason() == R::UNSUPPORTED);
    s = snapshot(100, 7); assert(!f.control.begin(A::START, 0, s, 100)); assert(f.control.reason() == R::BAD_STATE);
    s = snapshot(100); s.alarm.value = 1; assert(!f.control.begin(A::START, 0, s, 100)); assert(f.control.reason() == R::ALARM);
  } else if (test == "generation") {
    Fixture f; auto s = snapshot(100, 1, 2); s.limit.generation = 1;
    assert(!f.control.begin(A::START, 0, s, 100)); assert(f.control.reason() == R::STALE);
    s = snapshot(100); s.alarm.valid = false;
    assert(!f.control.begin(A::START, 0, s, 100)); assert(f.control.reason() == R::STALE);
    s = snapshot(100); s.work.seen = 101;
    assert(!f.control.begin(A::START, 0, s, 100)); assert(f.control.reason() == R::STALE);
  } else if (test == "already") {
    Fixture f; assert(!f.control.begin(A::START, 0, snapshot(0, 4), 0));
    assert(f.control.reason() == R::ALREADY_TARGET && !f.gate.busy());
    assert(!f.control.begin(A::STOP, 0, snapshot(0, 5), 0)); assert(f.control.reason() == R::ALREADY_TARGET);
  } else if (test == "ceiling") {
    Fixture f; auto s = snapshot(100); s.limit.value = 32;
    assert(!f.control.begin(A::START, 0, s, 100)); assert(f.control.reason() == R::INSTALLATION_LIMIT);
    assert(!f.control.begin(A::SET_CURRENT, 24, snapshot(100), 100)); assert(f.control.reason() == R::INSTALLATION_LIMIT);
    Fixture missing(0); assert(!missing.control.begin(A::START, 0, snapshot(100), 100));
    assert(missing.control.reason() == R::INSTALLATION_LIMIT);
    assert(missing.control.begin(A::STOP, 0, snapshot(100, 4), 100));
  } else if (test == "limits") {
    Fixture f; assert(!f.control.begin(A::SET_CURRENT, 7, snapshot(100), 100)); assert(f.control.reason() == R::INVALID_LIMIT);
    auto s = snapshot(100); s.offered_levels.value = 4;  // 10 A only
    assert(!f.control.begin(A::SET_CURRENT, 6, s, 100)); assert(f.control.reason() == R::INVALID_LIMIT);
    assert(!f.control.begin(A::SET_CURRENT, 10, s, 100)); assert(f.control.reason() == R::ALREADY_TARGET);
    s = snapshot(100); s.alarm.value = 1;
    assert(!f.control.begin(A::SET_CURRENT, 13, s, 100)); assert(f.control.reason() == R::ALARM);
    assert(f.control.begin(A::SET_CURRENT, 6, s, 100));
  } else if (test == "busy") {
    Fixture f; const auto poll = f.gate.begin(99); assert(poll);
    assert(!f.control.begin(A::START, 0, snapshot(100), 100)); assert(f.control.reason() == R::BUSY);
    assert(f.gate.complete(poll, 100)); f.send(); const auto t = f.ticket;
    assert(!f.control.begin(A::STOP, 0, snapshot(101, 4), 101));
    assert(f.control.ticket() == t && f.control.phase() == P::AWAITING_WRITE);
  } else if (test == "lease") {
    Fixture f; const auto t = f.control.begin(A::START, 0, snapshot(0), 0); assert(t);
    assert(!f.control.dispatch(t, 7, snapshot(2001), 2001));
    assert(f.control.phase() == P::EXPIRED && !f.control.dispatched() && !f.gate.busy());
  } else if (test == "recheck") {
    Fixture f; const auto t = f.control.begin(A::START, 0, snapshot(5000), 5000); assert(t);
    auto s = snapshot(5001); s.alarm.value = 1;
    assert(!f.control.dispatch(t, 7, s, 5001)); assert(f.control.reason() == R::ALARM && !f.gate.busy());
    assert(!f.control.dispatched());
  } else if (test == "ack_only") {
    Fixture f; f.send(); f.written(); f.ack();
    assert(f.control.phase() == P::ACK_ONLY && !f.control.effect_observed());
    f.control.tick(12101); assert(f.control.phase() == P::UNCONFIRMED && f.control.reason() == R::FEEDBACK_TIMEOUT);
    f.control.tick(99999); assert(f.control.phase() == P::UNCONFIRMED && !f.gate.busy());
  } else if (test == "start") {
    Fixture f; f.send(); f.written(); f.ack();
    assert(f.control.feedback(f.ticket, 1, 1, 103, feedback(104), 104));
    assert(f.control.phase() == P::CONFIRMED && f.control.effect_observed());
  } else if (test == "no_power") {
    Fixture f; f.send(); f.written(); f.ack();
    assert(f.control.feedback(f.ticket, 1, 1, 103, feedback(104, 4, 0), 104));
    assert(f.control.phase() == P::EVIDENCE_ONLY && !f.control.effect_observed());
    f.control.tick(12101); assert(f.control.phase() == P::UNCONFIRMED);
  } else if (test == "no_ack") {
    Fixture f; f.send(); f.written();
    assert(f.control.feedback(f.ticket, 1, 1, 103, feedback(104), 104));
    assert(f.control.phase() == P::EVIDENCE_ONLY && f.control.effect_observed());
    f.control.tick(12101); assert(f.control.reason() == R::ACK_MISSING);
    assert(!f.control.acknowledgement(f.ticket, 1, 7, 0, 12102));
    assert(f.control.phase() == P::UNCONFIRMED);
  } else if (test == "rejected") {
    Fixture f; f.send(); f.written();
    assert(f.control.feedback(f.ticket, 1, 1, 103, feedback(104), 104));
    assert(f.control.acknowledgement(f.ticket, 1, 7, 9, 105));
    assert(f.control.phase() == P::REJECTED && f.control.reason() == R::ACK_REJECTED);
  } else if (test == "correlation") {
    Fixture f; f.send();
    assert(!f.control.feedback(f.ticket, 1, 1, 100, feedback(101), 101));
    f.written(102);
    assert(!f.control.acknowledgement(f.ticket + 1, 1, 7, 0, 103));
    assert(!f.control.acknowledgement(f.ticket, 2, 7, 0, 103));
    assert(!f.control.acknowledgement(f.ticket, 1, 8, 0, 103));
    assert(!f.control.feedback(f.ticket, 1, 1, 101, feedback(103), 103));
    assert(!f.control.feedback(f.ticket, 2, 1, 103, feedback(104, 4, 1500, 10, 2), 104));
    auto sample = feedback(104); sample.work.seen = 100;
    assert(!f.control.feedback(f.ticket, 1, 1, 103, sample, 104));
    assert(!f.control.feedback(f.ticket, 1, 0, 103, feedback(104), 104));
    assert(f.control.phase() == P::AWAITING_EVIDENCE);
  } else if (test == "stop") {
    Fixture f; f.send(A::STOP); f.written(); f.ack();
    assert(f.control.feedback(f.ticket, 1, 1, 103, feedback(104, 5, 0), 104));
    assert(!f.control.effect_observed());
    assert(f.control.feedback(f.ticket, 1, 2, 2104, feedback(2105, 5, 0), 2105));
    assert(f.control.phase() == P::CONFIRMED);
  } else if (test == "stop_stability") {
    Fixture f; f.send(A::STOP); f.written(); f.ack();
    assert(f.control.feedback(f.ticket, 1, 1, 103, feedback(104, 5, 0), 104));
    assert(f.control.feedback(f.ticket, 1, 2, 105, feedback(110, 5, 0), 110));
    assert(!f.control.effect_observed());
    assert(f.control.feedback(f.ticket, 1, 3, 2104, feedback(2105, 5, 900), 2105));
    assert(!f.control.effect_observed());
    assert(f.control.feedback(f.ticket, 1, 4, 2200, feedback(2201, 5, 0), 2201));
    assert(f.control.feedback(f.ticket, 1, 5, 4201, feedback(4202, 5, 0), 4202));
    assert(f.control.phase() == P::CONFIRMED);
  } else if (test == "duplicate_query") {
    Fixture f; f.send(A::STOP); f.written(); f.ack();
    assert(f.control.feedback(f.ticket, 1, 1, 103, feedback(104, 5, 0), 104));
    assert(!f.control.feedback(f.ticket, 1, 1, 2104, feedback(2105, 5, 0), 2105));
    assert(!f.control.feedback(f.ticket, 1, 2, 103, feedback(2105, 5, 0), 2105));
    assert(!f.control.effect_observed());
  } else if (test == "current") {
    Fixture f; f.send(A::SET_CURRENT, 6); f.written(); f.ack();
    assert(f.control.feedback(f.ticket, 1, 1, 103, feedback(104, 1, 0, 10), 104));
    assert(f.control.phase() != P::CONFIRMED);
    assert(f.control.feedback(f.ticket, 1, 2, 105, feedback(106, 1, 0, 6), 106));
    assert(f.control.phase() == P::CONFIRMED);  // Limit setting, not actual draw.
  } else if (test == "write_timeout") {
    Fixture f; f.send(); f.control.tick(3101);
    assert(f.control.phase() == P::UNCONFIRMED && f.control.reason() == R::WRITE_TIMEOUT);
    assert(f.gate.quarantined() && f.gate.take_recovery_request());
    assert(!f.control.write_complete(f.ticket, true, 3102));
    assert(!f.control.begin(A::START, 0, snapshot(3103), 3103));
  } else if (test == "write_failed") {
    Fixture f; f.send(); assert(!f.control.write_complete(f.ticket, false, 101));
    assert(f.control.reason() == R::WRITE_FAILED && !f.gate.busy());
    assert(!f.control.begin(A::START, 0, snapshot(100), 102));
    assert(f.control.reason() == R::STALE && !f.control.dispatched() && f.control.ticket() == 0);
    assert(f.control.begin(A::START, 0, snapshot(103), 103));
  } else if (test == "cancel") {
    Fixture f; f.send(); const auto old = f.ticket;
    assert(!f.control.cancel(old + 1, 101)); assert(f.control.cancel(old, 101));
    assert(f.control.phase() == P::CANCELLED && f.gate.busy());
    assert(!f.control.write_complete(old, true, 102)); assert(!f.gate.busy());
    assert(f.control.begin(A::START, 0, snapshot(103), 103)); const auto next = f.control.ticket();
    assert(next != old && !f.control.write_complete(old, true, 104)); assert(f.gate.owns(next));
  } else if (test == "disconnect") {
    Fixture f; f.send(); f.written(); f.gate.disconnected(); f.control.connection_changed(false, 1, 103);
    assert(f.control.phase() == P::DISCONNECTED);
    f.gate.connected(); assert(!f.control.acknowledgement(f.ticket, 1, 7, 0, 104));
    auto stale = snapshot(105, 1, 2); stale.alarm.generation = 1;
    assert(!f.control.begin(A::START, 0, stale, 105));
    assert(f.control.begin(A::START, 0, snapshot(106, 1, 2), 106));
  } else if (test == "zero_and_rollover") {
    for (const uint32_t start : {0U, 0xFFFFFF00U}) {
      Fixture f; f.send(A::START, 0, start); f.written(start + 1); f.ack(start + 2);
      assert(f.control.feedback(f.ticket, 1, 1, start + 3, feedback(start + 4), start + 4));
      assert(f.control.phase() == P::CONFIRMED);
      Fixture stop; stop.send(A::STOP, 0, start); stop.written(start + 1); stop.ack(start + 2);
      assert(stop.control.feedback(stop.ticket, 1, 1, start + 3, feedback(start + 4, 5, 0), start + 4));
      assert(stop.control.feedback(stop.ticket, 1, 2, start + 2004, feedback(start + 2005, 5, 0), start + 2005));
      assert(stop.control.phase() == P::CONFIRMED);
    }
  } else if (test == "after_success") {
    Fixture f; f.send(); f.written(); f.ack();
    assert(f.control.feedback(f.ticket, 1, 1, 103, feedback(104), 104));
    assert(!f.control.begin(A::START, 0, snapshot(100), 105)); assert(f.control.reason() == R::STALE);
    assert(f.control.begin(A::STOP, 0, snapshot(106, 4), 106));
  } else if (test == "all_levels") {
    for (const uint8_t amps : {6, 8, 10, 13, 16, 20, 24, 32}) {
      Fixture f(32); const auto t = f.control.begin(A::SET_CURRENT, amps, snapshot(0, 0), 0);
      if (amps == 10) assert(!t && f.control.phase() == P::NO_CHANGE);
      else assert(t && f.control.phase() == P::PREPARED);
    }
  } else if (test == "cancel_prepared") {
    Fixture f; const auto t = f.control.begin(A::START, 0, snapshot(0), 0);
    assert(t && f.gate.busy()); assert(f.control.cancel(t, 1));
    assert(!f.gate.busy() && !f.control.dispatched());
    assert(!f.control.dispatch(t, 7, snapshot(2), 2));
  } else if (test == "restart_no_replay") {
    Fixture old; old.send(); old.written();
    Fixture fresh; fresh.control.tick(1000);
    assert(fresh.control.phase() == P::IDLE && !fresh.gate.busy());
    assert(!fresh.control.acknowledgement(old.ticket, 1, 7, 0, 1000));
    const auto t = fresh.control.begin(A::START, 0, snapshot(1001, 1, 2), 1001);
    assert(t && fresh.control.dispatch(t, 7, snapshot(1001, 1, 2), 1001));
    assert(!fresh.control.acknowledgement(t, 1, 7, 0, 1002));
  } else if (test == "partial_feedback") {
    Fixture f; f.send(); f.written(); f.ack(); auto sample = feedback(104);
    sample.power_w.valid = false;
    assert(!f.control.feedback(f.ticket, 1, 1, 103, sample, 104));
    sample = feedback(104); sample.power_w.generation = 2;
    assert(!f.control.feedback(f.ticket, 1, 1, 103, sample, 104));
    sample = feedback(104); sample.power_w.seen = 103;
    assert(!f.control.feedback(f.ticket, 1, 1, 103, sample, 104));
    assert(f.control.phase() == P::ACK_ONLY && !f.control.effect_observed());
  } else if (test == "spurious_completion") {
    Fixture f; const auto t = f.control.begin(A::START, 0, snapshot(0), 0);
    assert(t && !f.control.write_complete(t, true, 1));
    assert(f.gate.owns(t) && f.control.phase() == P::PREPARED);
  } else if (test == "cancel_competing_click") {
    Fixture f; f.send(); const auto old = f.ticket;
    assert(f.control.cancel(old, 101));
    assert(!f.control.begin(A::START, 0, snapshot(102), 102));
    assert(f.control.reason() == R::BUSY);
    assert(!f.control.write_complete(old, true, 103));
    assert(!f.gate.busy());
    const auto next = f.control.begin(A::START, 0, snapshot(104), 104);
    assert(next && next != old && !f.control.write_complete(old, true, 105));
    assert(f.gate.owns(next));
  } else if (test == "explicit_parameters") {
    Fixture f;
    assert(!f.control.begin(A(255), 0, snapshot(0), 0));
    assert(f.control.reason() == R::UNSUPPORTED);
    assert(!f.control.begin(A::START, 6, snapshot(0), 0));
    assert(f.control.reason() == R::INVALID_LIMIT);
    assert(!f.control.begin(A::STOP, 6, snapshot(0, 4), 0));
    assert(f.control.reason() == R::INVALID_LIMIT);
  } else if (test == "boundaries") {
    Fixture ready; const auto t = ready.control.begin(A::START, 0, snapshot(100), 100);
    assert(t && ready.control.dispatch(t, 7, snapshot(2100), 2100));
    assert(ready.control.write_complete(t, true, 3100));
    Fixture exact; exact.send(); exact.written(); exact.ack();
    assert(exact.control.feedback(exact.ticket, 1, 1, 12099, feedback(12100), 12100));
    assert(exact.control.phase() == P::CONFIRMED);
    Fixture late; late.send(); late.written(); late.ack();
    assert(!late.control.feedback(late.ticket, 1, 1, 12100, feedback(12101), 12101));
    assert(late.control.phase() == P::UNCONFIRMED);
  } else if (test == "interleavings") {
    Fixture f(32); uint32_t now = 0xFFFFF000U, rng = 19, generation = 1, query = 0;
    for (int i = 0; i < 10000; ++i) {
      rng = rng * 1664525U + 1013904223U; now += 1 + (rng >> 24);
      const auto t = f.control.ticket();
      switch ((rng >> 16) % 9) {
        case 0: f.control.begin(A((rng >> 8) % 3), 6, snapshot(now, (rng >> 4) % 8, generation), now); break;
        case 1: f.control.dispatch(t, 7, snapshot(now, 1, generation), now); break;
        case 2: f.control.write_complete(t, bool(rng & 1), now); break;
        case 3: f.control.acknowledgement(t, generation, 7, (rng & 1) ? 0 : 7, now); break;
        case 4: f.control.feedback(t, generation, ++query, now, feedback(now, 4, 1500, 6, generation), now); break;
        case 5: f.control.cancel(t, now); break;
        case 6: f.gate.disconnected(); f.control.connection_changed(false, generation, now); ++generation; f.gate.connected(); break;
        case 7: { const auto poll = f.gate.begin(now); if (poll) f.gate.complete(poll, now); break; }
        default: f.control.tick(now); break;
      }
      f.control.tick(now);  // End of the adapter loop, including external writer events.
      if (f.control.phase() == P::CONFIRMED) {
        assert(f.control.acknowledged() && f.control.effect_observed() && f.control.dispatched());
        assert(f.control.ticket());
      }
      if (f.control.phase() == P::PREPARED) assert(!f.control.dispatched() && f.gate.owns(f.control.ticket()));
    }
  } else return 2;
  std::cout << "passed " << test << '\n';
}
