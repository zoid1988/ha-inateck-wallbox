# Confirmed HA–ESP communication

`roundtrip_probe.hpp` supplies transport-free diagnostic handshake logic. The
private ESP adapter and its separate HA automation use it to test actual message
delivery. This is not a charger protocol request and performs no BLE, charging,
current-setting or cloud operation. The read-only HA integration alpha does not
install this private firmware or the monitoring automation automatically.

## Exchange and freshness

1. HA selects a new positive diagnostic nonce and sends it through the existing
   authenticated ESPHome API connection.
2. ESP accepts one pending nonce and publishes its echo.
3. HA waits for the matching new echo, then confirms that nonce.
4. ESP accepts the matching timely confirmation and publishes a confirmation
   echo. HA checks that final echo before marking its own round successful.

An API subscription flag can remain set while data is no longer being delivered.
Receiving the initial request alone therefore does not refresh confirmed
liveness. Only step 3 refreshes the ESP's evidence, and HA additionally requires
step 4. A logger client or an old cached echo cannot stand in for the exchange.

The adapter exposes nonces as eight-character hexadecimal **text**. ESPHome
numeric sensor states use floating-point representation, which cannot represent
every integer above 16,777,216 exactly. Nonces stay within 1–2,147,483,646 for the
native API's signed integer parameter. HA keeps its sender sequence in a
restored helper, wraps it at the limit and skips both currently cached echo
values. It also checks response timestamps against the current request.

The class rejects zero/out-of-range nonces, a duplicate latest request, overlapping
pending requests, mismatched confirmations and confirmations received after the
20-second deadline. Duplicate confirmations do not refresh liveness. After a
timeout a later new nonce can start another exchange. Request/confirmation
counters and ages saturate rather than wrapping. Regular calls to `tick` or
`fresh` must be more frequent than a complete millisecond-clock cycle.

This is diagnostic freshness logic, not a cryptographic authentication or
anti-replay protocol. It relies on the existing authenticated transport and the
sender's nonce selection. It contains no credentials, nonce generation, network
client, payload queue or retry scheduler.

## Private adapter policy

The examined sender checks every 30 seconds. HA waits up to ten seconds for the
first echo and five seconds for the final echo. A failed exchange clears the
HA result. The ESP's monotonic freshness limit is 90 seconds after its most
recent accepted confirmation; duplicates cannot extend it. A reboot starts
without confirmed evidence. Helper states, ESP freshness and last-success age
are checked separately in the HA diagnostic display.

After the first successful exchange, the private outage journal combines the
API subscription flag with confirmed freshness. It can therefore record a
missing confirmation flow even while the API still reports subscribed. The
raw API status remains a separate diagnostic value. Before monitoring has ever
been confirmed, the journal retains its previous subscription-only policy.
No additional automatic restart, command replay or charger control is added.

Missing confirmations can also mean the HA sender was stopped, a helper was
renamed or HA itself was unavailable. They do not prove a broken ESP or WiFi
hardware. Approximate HA response-time measurements use HA's clock; they are
not a calibrated network-latency measurement. An in-device monotonic timeout
does not depend on HA's wall clock, but cannot run during a blocked main loop.

## Tests and operational boundaries

`tests/test_roundtrip_probe.py` compiles the actual C++ header and exercises
nonce limits, request/confirmation separation, duplicate and late responses,
deadline/freshness boundaries, millisecond rollover and age saturation. Ten
thousand synthetic exchanges use no account, HA server, radio or charger.

The private hardware checks also use nonces above the numeric sensor precision
limit, sender-counter wrap and cached-echo avoidance. A duplicate confirmation
and invalid request must leave confirmation count and freshness unchanged.
Pausing the sender while keeping the API connection active must eventually
clear confirmed health; resuming must produce a new successful exchange.

The diagnostic dashboard separates confirmed communication, the HA API flag and
the BLE link to the charger. It displays memory history and outage observations
without exposing internal nonce helpers as user controls. Planned tests create
intentional fault history and must be excluded from a later stability baseline.
Only a fixed-firmware observation window can support a meaningful 24-hour report.
Load-dependent current, charging start/stop and energy behavior still need a car.
