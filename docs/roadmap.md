# Roadmap

1. Keep the clean protocol/guard/counter core independently testable.
   Profile parsing, retry decisions, freshness generations and reduced diagnostic
   summaries are independently available; these helpers perform no I/O.
2. Observe ESP WLAN, memory, uptime and recovery over a longer interval in the
   private installation; those records do not belong in this repository.
3. Perform the supervised vehicle tests for live HA start/stop and consumption.
4. Design and implement the separate Home Assistant integration, including
   GUI sign-in/re-authentication and redacted diagnostics. The intended flow and
   open transport decisions are in [the integration plan](integration-plan.md);
   the bounded protocol-summary helper is already available independently.
5. Review supported-device claims and prepare an end-user
   release only after the remaining behavior is verified.
