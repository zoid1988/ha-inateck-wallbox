// Test-only stdio RPC boundary. Every transport byte below is synthetic.
#include "control_bridge_fixture.hpp"
#include <memory>
int main() {
  auto fixture = std::make_unique<Fixture>();
  std::string op,id,target,boot,action,scenario;
  int amps=0,status_calls=0;unsigned command_count=0;bool running=false;
  std::string requested_action;int requested_amps=0;std::string actual_boot=BOOT;
  while(std::cin>>op){
    if(op=="stats"){std::cout<<command_count<<std::endl;continue;}
    std::cin>>id>>target>>boot>>action>>amps>>scenario;
    if (target == "-") { target.clear(); }
    if (boot == "-") { boot.clear(); }
    if (action == "-") { action.clear(); }
    auto &f=*fixture;
    if(op=="status" && running){
      ++status_calls;
      if(scenario=="restart"){
        fixture=std::make_unique<Fixture>();actual_boot=OTHER;fixture->bridge.identity(TARGET,actual_boot);running=false;
      }else if(status_calls==1){
        const auto seq=f.io.writes.front().bytes[3];f.written();
        if(scenario!="no_ack")f.bridge.ack(1,seq,0);
        f.bridge.loop();
        if(requested_action=="stop" && scenario!="no_effect")f.answer(5,0);
        else f.answer(4,1500,requested_action=="set_current" ? requested_amps : 10);
      }else if(scenario=="no_ack" || scenario=="no_effect"){
        f.io.clock=13000;f.bridge.loop();
      }else if(requested_action=="stop"){
        f.io.clock+=2100;f.bridge.loop();f.answer(5,0);
      }
    }
    auto &current=*fixture;
    if(op=="submit" && action=="stop") current.io.state=4;
    const auto before=current.io.writes.size();
    const auto reply=current.bridge.request(op,id,target,boot,action,amps);
    for(size_t i=before;i<current.io.writes.size();++i) if(current.io.writes[i].bytes[0]==0xCC)++command_count;
    if(op=="submit" && reply.pending){running=true;status_calls=0;requested_action=action;requested_amps=amps;}
    std::cout<<"{\"schema\":1,\"request_id\":\""<<id<<"\",\"boot_id\":\""<<actual_boot<<"\",\"target_mac\":\""<<TARGET
      <<"\",\"hardware_accepted\":true,\"ceiling\":16,\"offered\":[6,10,16],\"phase\":\""<<reply.phase<<"\",\"reason\":\""<<reply.reason
      <<"\",\"pending\":"<<(reply.pending?"true":"false")<<",\"dispatched\":"<<(reply.dispatched?"true":"false")
      <<",\"ack\":"<<(reply.ack?"true":"false")<<",\"effect\":"<<(reply.effect?"true":"false")<<"}"<<std::endl;
  }
  return 0;
}
