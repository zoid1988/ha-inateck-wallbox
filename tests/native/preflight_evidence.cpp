#include <inateck_wallbox/preflight_evidence.hpp>
#include <cassert>
#include <iostream>
#include <string>
#include <vector>
using namespace inateck_wallbox;
struct Fixture {
  PreflightEvidence evidence;
  inateck_link::BleWriteGate gate;
  ChargeTransaction control{gate, 16, true};
  Fixture() {
    gate.connected(); evidence.connection(true, 1);
    evidence.identity(0x500021, 100, 1); evidence.permission(true, 100, 1);
    evidence.work(1, 100, 1); evidence.limit(1000, 100, 1);
    const uint8_t offers[] = {3, 2, 88, 3, 232, 6, 64};
    const uint8_t alarms[] = {0};
    const uint8_t descriptors[] = {0, 0xC2, 0x0F, 0xA0, 0xC2, 0x0A, 0xA1};
    assert(evidence.offers(offers, sizeof(offers), 100, 1));
    assert(evidence.alarms(alarms, sizeof(alarms), 100, 1));
    assert(evidence.descriptors(descriptors, sizeof(descriptors), 100, 1));
  }
  bool start(uint32_t now=100) { return control.begin(ChargeAction::START, 0, evidence.snapshot(), now); }
};
int main(int argc, char **argv) {
  assert(argc==2); const std::string test=argv[1];
  if(test=="ready") {
    Fixture f; const auto h=f.evidence.health(100); assert(!(h.missing|h.stale|h.unsupported)); assert(f.start());
  } else if(test=="missing_identity") {
    Fixture f; f.evidence.connection(true,1); f.evidence.work(1,100,1);
    assert(!f.start()); assert(f.control.reason()==ChargeReason::STALE);
    assert(f.evidence.health(100).missing & 1);
  } else if(test=="denied_permission") {
    Fixture f; f.evidence.permission(false,100,1); assert(!f.start());
    assert(f.control.reason()==ChargeReason::UNSUPPORTED && (f.evidence.health(100).unsupported & 4));
  } else if(test=="read_only_descriptor") {
    Fixture f; const uint8_t data[]={0,0xC2,0x0F,0x80,0xC2,0x0A,0xA1};
    assert(f.evidence.descriptors(data,sizeof(data),101,1)); assert(!f.start(101));
    assert(f.control.reason()==ChargeReason::UNSUPPORTED);
  } else if(test=="metadata_replacement") {
    Fixture f; const uint8_t data[]={0,0xC2,0x0F,0xA0};
    assert(f.evidence.descriptors(data,sizeof(data),101,1));
    assert(!f.control.begin(ChargeAction::SET_CURRENT,6,f.evidence.snapshot(),101));
    assert(f.control.reason()==ChargeReason::UNSUPPORTED);
  } else if(test=="zero_metadata_tail") {
    for (size_t count : {2,4,8}) {
      Fixture f; std::vector<uint8_t> data{0,0xC2,0x0F,0xA0,0xC2,0x0A,0xA1};
      data.insert(data.end(),count,0);
      assert(f.evidence.descriptors(data.data(),data.size(),101,1));
      assert(f.evidence.snapshot().charge_writable.value == 1);
      assert(f.evidence.snapshot().current_writable.value == 1);
    }
    Fixture f; const uint8_t empty[]={0,0,0,0,0};
    assert(f.evidence.descriptors(empty,sizeof(empty),101,1));
    assert(!f.evidence.snapshot().charge_writable.value && !f.evidence.snapshot().current_writable.value);
  } else if(test=="malformed_metadata_tail") {
    for (const auto &data : std::vector<std::vector<uint8_t>>{
      {0,0}, {0,0,1}, {0,0,0,0xC2,0x0F,0xA0},
      {0,0xC2,0x0F,0xA0,0xC2,0x0F,0xA0,0,0}}) {
      Fixture f; assert(!f.evidence.descriptors(data.data(),data.size(),101,1));
      assert(!f.evidence.snapshot().charge_writable.valid && !f.evidence.snapshot().current_writable.valid);
    }
  } else if(test=="bad_metadata") {
    for (const auto &data : std::vector<std::vector<uint8_t>>{{},{1},{0,0xC2},{0,0xC2,0x0F},{0,0xC2,0x0F,0xA0,0xC2,0x0F,0xA0}}) {
      Fixture f; assert(!f.evidence.descriptors(data.data(),data.size(),101,1));
      assert(!f.start(101)); assert(f.evidence.health(101).missing & 16);
    }
  } else if(test=="unknown_descriptor") {
    for (auto descriptor : {0xA1,0x90,0xB0,0xAF}) {
      Fixture f; const uint8_t data[]={0,0xC2,0x0F,uint8_t(descriptor),0xC2,0x0A,0xA1};
      assert(f.evidence.descriptors(data,sizeof(data),101,1)); assert(!f.start(101));
    }
  } else if(test=="bad_offers") {
    for (const auto &data : std::vector<std::vector<uint8_t>>{{},{0},{1,2},{1,2,188},{1,5,70},{2,2,88,2,88},{9}}) {
      Fixture f; assert(!f.evidence.offers(data.data(),data.size(),101,1)); assert(!f.start(101));
      assert(f.evidence.health(101).missing & 64);
    }
  } else if(test=="subset") {
    Fixture f; const uint8_t offers[]={1,3,232}; assert(f.evidence.offers(offers,sizeof(offers),100,1));
    assert(!f.control.begin(ChargeAction::SET_CURRENT,6,f.evidence.snapshot(),100));
    assert(f.control.reason()==ChargeReason::INVALID_LIMIT);
  } else if(test=="fractional_limit") {
    Fixture f; assert(!f.evidence.limit(1350,101,1)); assert(!f.start(101));
    assert(!f.evidence.snapshot().limit.valid);
  } else if(test=="alarm") {
    for(auto group:{1,2,255}) {
      Fixture f; const uint8_t data[]={1,uint8_t(group),0,0,2,0};
      assert(f.evidence.alarms(data,sizeof(data),101,1)); assert(!f.start(101));
      assert(f.control.reason()==ChargeReason::ALARM);
      f.evidence.work(4,101,1);
      assert(f.control.begin(ChargeAction::STOP,0,f.evidence.snapshot(),101));
    }
  } else if(test=="bad_alarms") {
    Fixture f; const uint8_t data[]={2,1,0,0,0,0,1,0,0,0,0};
    assert(!f.evidence.alarms(data,sizeof(data),101,1)); assert(!f.start(101));
  } else if(test=="stale") {
    Fixture f; f.evidence.work(1,5101,1); assert(!f.start(5101));
    const auto h=f.evidence.health(5101); assert(h.stale & 1); assert(!(h.stale & 2));
  } else if(test=="generation") {
    Fixture f; assert(!f.evidence.permission(false,101,2)); assert(f.evidence.snapshot().allowed.value==1);
    f.evidence.connection(false,1); assert(!f.start());
    f.evidence.connection(true,2); assert(f.evidence.health(100).missing==255);
    assert(!f.evidence.identity(0x500021,100,1)); assert(!f.start());
  } else if(test=="future_and_wrap") {
    Fixture f; f.evidence.work(1,101,1); assert(!f.start());
    f.evidence.work(1,0xFFFFFFFE,1); assert(!(f.evidence.health(1).stale & 2));
    assert(f.evidence.health(5000).stale & 2);
  } else if(test=="dispatch_recheck") {
    Fixture f; const auto ticket=f.control.begin(ChargeAction::START,0,f.evidence.snapshot(),100); assert(ticket);
    f.evidence.permission(false,101,1);
    assert(!f.control.dispatch(ticket,4,f.evidence.snapshot(),101));
    assert(!f.control.dispatched() && !f.gate.busy());
  } else return 2;
  std::cout << "passed " << test << '\n';
}
