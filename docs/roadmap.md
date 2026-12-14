# Roadmap

1. Keep the clean protocol/guard/counter core independently testable.
   Profile parsing, retry decisions, freshness generations and reduced diagnostic
   summaries are independently available; these helpers perform no I/O.
   A conservative counter-jump guard is available. The read-only HA alpha now
   mirrors upstream energy warnings and retains stable source bindings across
   entity-ID renames; it does not calculate or repair energy totals.
2. Observe ESP WLAN, memory, uptime and recovery over a longer interval in the
   private installation; those records do not belong in this repository.
3. Perform the supervised vehicle tests for live HA start/stop and consumption.
4. Extend the read-only local HA alpha toward both adapters.
   GUI account linking/re-authentication, a pinned app-data bootstrap and
   optional read-only MQTT diagnostics are implemented. The observer is off by
   default and does not replace local readings. See [cloud observation](cloud-observer.md).
   General cloud-only setup and local/cloud arbitration remain pending;
   [the integration plan](integration-plan.md) describes that target.
5. Review supported-device claims and prepare an end-user
   release only after the remaining behavior is verified.
