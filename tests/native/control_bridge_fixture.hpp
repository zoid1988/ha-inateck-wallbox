#pragma once
#include <inateck_wallbox/control_bridge.hpp>
#include <cassert>
#include <iostream>
#include <functional>
using namespace inateck_wallbox;
struct IO : ControlTransport {
  uint32_t clock{1}, generation{1}, state{1}; bool online{true}, enqueue{true}, empty_command{false};
  struct Write { uint32_t ticket, generation; std::vector<uint8_t> bytes; };
  std::vector<Write> writes; unsigned abandoned{0};
  std::function<void()> encoding_hook{};
  uint32_t now() const override { return clock; }
  ControlSnapshot snapshot() const override {
    ControlSnapshot s; s.connected=online;s.generation=generation;
    auto sample=[&](uint32_t value){ return ControlSample{value,clock,generation,true}; };
    s.product=sample(0x500021);s.work=sample(state);s.alarm=sample(0);
    s.limit=sample(10);s.offered_levels=sample(255);s.charge_writable=sample(1);s.current_writable=sample(1);return s;
  }
  std::vector<uint8_t> command(ChargeAction action,uint8_t amps,uint8_t sequence) override {
    if (encoding_hook) encoding_hook();
    return empty_command ? std::vector<uint8_t>{} : std::vector<uint8_t>{0xCC,uint8_t(action),amps,sequence};
  }
  std::vector<uint8_t> query(uint8_t sequence) override { return {0xDD,sequence}; }
  bool write(const std::vector<uint8_t>&bytes,uint32_t ticket,uint32_t generation) override {
    writes.push_back({ticket,generation,bytes});return enqueue;
  }
  void abandon_query(uint8_t) override { ++abandoned; }
};
const std::string TARGET="000000000001", BOOT(32,'a'), ID(32,'b'), OTHER(32,'c');
struct Fixture {
  inateck_link::BleWriteGate gate;IO io;ControlBridge bridge;
  Fixture(bool release=true):bridge(gate,io,ControlPolicy{true,16},release){gate.connected();bridge.identity(TARGET,BOOT);bridge.connection(true,1);}
  BridgeReply call(const std::string &op,const std::string &action="start",int amps=0,const std::string &id=ID){return bridge.request(op,id,TARGET,BOOT,action,amps);}
  void written(){const auto write=io.writes.back();++io.clock;bridge.write_result(write.ticket,write.generation,true);}
  void answer(uint32_t state=4,uint32_t power=1500,uint32_t limit=10){
    const auto write=io.writes.back();const uint8_t sequence=write.bytes[1];written();++io.clock;
    ControlFeedback f{{state,io.clock,io.generation,true},{power,io.clock,io.generation,true},{limit,io.clock,io.generation,true}};
    bridge.read_reply(io.generation,sequence,f);
  }
};
