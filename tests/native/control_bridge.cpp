#include "control_bridge_fixture.hpp"
int main(int argc,char **argv){
  assert(argc==2);const std::string test=argv[1];
  if(test=="locked"){
    Fixture f(false);assert(std::string(f.call("submit").phase)=="locked");f.bridge.loop();assert(f.io.writes.empty());
    assert(std::string(f.bridge.request("inspect",ID,"","","",0).phase)=="locked");
  }else if(test=="owner_disabled"){
    inateck_link::BleWriteGate gate; gate.connected(); IO io;
    ControlBridge bridge(gate,io,ControlPolicy{false,16},true); bridge.identity(TARGET,BOOT);
    assert(!bridge.owner_enabled() && bridge.ceiling()==16);
    assert(std::string(bridge.request("inspect",ID,TARGET,BOOT,"",0).reason)=="disabled");
    assert(std::string(bridge.request("submit",ID,TARGET,BOOT,"start",0).reason)=="disabled");
    bridge.loop(); assert(io.writes.empty());
  }else if(test=="policy_revocation"){
    Fixture f; f.call("submit");
    f.bridge.set_policy(ControlPolicy{false,16});
    const auto cancelled=f.call("status");
    assert(std::string(cancelled.phase)=="cancelled" && std::string(cancelled.reason)=="policy_changed");
    f.bridge.loop(); assert(f.io.writes.size()==1);
    f.written(); f.bridge.set_policy(ControlPolicy{true,16}); f.bridge.loop();
    assert(std::string(f.call("submit").phase)=="cancelled" && f.io.writes.size()==1);
    ++f.io.clock;
    assert(f.call("submit","start",0,OTHER).pending && f.io.writes.size()==2);
  }else if(test=="policy_dispatch_recheck"){
    Fixture f; f.io.encoding_hook=[&](){f.bridge.set_policy(ControlPolicy{false,16});};
    const auto result=f.call("submit");
    assert(std::string(result.phase)=="cancelled" && std::string(result.reason)=="policy_changed");
    assert(!result.dispatched && f.io.writes.empty() && !f.gate.busy());
  }else if(test=="start"){
    Fixture f;assert(f.call("submit").pending);const auto sequence=f.io.writes[0].bytes[3];
    f.written();f.bridge.ack(1,sequence,0);f.bridge.loop();f.answer();
    assert(std::string(f.call("status").phase)=="confirmed");assert(f.io.writes.size()==2);
  }else if(test=="same_id"){
    Fixture f;f.call("submit");f.call("submit");assert(f.io.writes.size()==1);
    assert(std::string(f.call("submit","stop").reason)=="request_conflict");
    assert(std::string(f.call("submit","stop",0,OTHER).reason)=="busy");assert(f.io.writes.size()==1);
  }else if(test=="identity"){
    Fixture f;assert(std::string(f.bridge.request("submit",ID,TARGET,OTHER,"start",0).reason)=="boot_changed");
    assert(std::string(f.bridge.request("submit",ID,"000000000002",BOOT,"start",0).reason)=="target_mismatch");assert(f.io.writes.empty());
  }else if(test=="late_callback"){
    Fixture f;f.call("submit");auto old=f.io.writes.back();
    f.bridge.write_result(old.ticket+1,1,true);f.bridge.loop();assert(f.io.writes.size()==1);
    f.bridge.write_result(old.ticket,2,true);f.bridge.loop();assert(f.io.writes.size()==1);
    f.written();f.bridge.loop();auto read=f.io.writes.back();
    f.bridge.write_result(old.ticket,1,true);assert(f.gate.owns(read.ticket));
  }else if(test=="disconnect"){
    Fixture f;f.call("submit");auto old=f.io.writes.back();f.gate.disconnected();f.io.online=false;f.bridge.connection(false,1);
    assert(std::string(f.call("status").phase)=="disconnected");
    f.gate.connected();f.io.online=true;f.io.generation=2;f.bridge.connection(true,2);
    f.bridge.write_result(old.ticket,1,true);f.bridge.loop();assert(f.io.writes.size()==1);
  }else if(test=="no_ack"){
    Fixture f;f.call("submit");f.written();f.bridge.loop();f.answer();
    assert(std::string(f.call("status").phase)=="evidence_only");
    f.io.clock=13000;f.bridge.loop();assert(std::string(f.call("status").phase)=="unconfirmed");
    assert(f.io.writes[0].bytes[0]==0xCC);unsigned commands=0;for(auto&w:f.io.writes)commands+=w.bytes[0]==0xCC;assert(commands==1);
  }else if(test=="write_timeout"){
    Fixture f;f.call("submit");auto old=f.io.writes.back();f.io.clock=4000;f.bridge.loop();
    assert(f.gate.quarantined());assert(std::string(f.call("status").phase)=="unconfirmed");
    f.bridge.write_result(old.ticket,1,true);assert(f.io.writes.size()==1);
  }else if(test=="cancel"){
    Fixture f;f.call("submit");auto old=f.io.writes.back();assert(std::string(f.call("cancel").phase)=="cancelled");
    f.bridge.write_result(old.ticket,1,true);f.bridge.loop();assert(f.io.writes.size()==1);
    assert(std::string(f.call("submit").phase)=="cancelled");assert(f.io.writes.size()==1);
  }else if(test=="enqueue_failure"){
    Fixture f;f.io.enqueue=false;assert(std::string(f.call("submit").phase)=="unconfirmed");f.bridge.loop();assert(f.io.writes.size()==1);
  }else if(test=="no_frame"){
    Fixture f;f.io.empty_command=true;assert(std::string(f.call("submit").reason)=="encoding_unavailable");assert(f.io.writes.empty()&&!f.gate.busy());
  }else if(test=="read_timeout"){
    Fixture f;f.call("submit");f.written();f.bridge.loop();f.written();
    f.io.clock+=3000;f.bridge.loop();assert(f.io.abandoned==1);
    unsigned commands=0;for(auto&w:f.io.writes)commands+=w.bytes[0]==0xCC;assert(commands==1);
  }else if(test=="restart"){
    Fixture old;old.call("submit");Fixture fresh;fresh.bridge.loop();assert(fresh.io.writes.empty());
    assert(std::string(fresh.call("status").reason)=="not_found");
  }else return 2;
  std::cout<<"passed "<<test<<'\n';
}
