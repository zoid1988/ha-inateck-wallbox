# Receiver memory and transport limits

Classic ESP32 receivers have to share internal RAM between BLE, WiFi, the native
API, application data and temporary buffers. Flash size does not describe the
available working memory. ESPHome also warns about BLE's RAM requirements in
its [tracker documentation](https://esphome.io/components/esp32_ble_tracker/).

A large total free-heap value does not guarantee that a sufficiently large,
internal 8-bit-capable block is available when a connection needs it. Compare
measurements with the same memory capabilities. Useful readings include:

- `heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT)`;
- `heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT)`;
- the corresponding minimum recorded during a connection gap;
- the number of active native API clients.

Internal minimums retained by the outage journal and periodic debug snapshots
are different observations. A minimum uploaded after recovery does not give
the exact instant at which it occurred. Missing data can hide a transient fall
in available memory. Conversely, an outage after a previously healthy heap
snapshot does not establish that memory exhaustion caused it.

## Explicit limits for a dedicated receiver

The following is a **configuration fragment**, not a complete decoded charger
receiver. It was prepared against ESPHome 2026.12.0. Preserve an installation's
existing API encryption, actions, BLE client, OTA credentials and entity IDs.

```yaml
api:
  max_connections: 2
  listen_backlog: 1
  max_send_queue: 4

esp32_ble:
  max_connections: 1
  max_notifications: 1
```

This example budgets for HA and one occasional diagnostic client, one charger
connection and its single notification characteristic. It does not fit a BLE
proxy or a receiver with other active BLE devices. A second diagnostic client
may be refused while both API slots are occupied. Do not keep a log client open
throughout a reliability observation.

The [native API documentation](https://esphome.io/components/api/) describes
connection and send-queue limits. A full queue disconnects its client instead
of growing indefinitely. Reducing the limit can therefore increase disconnects
with a slow but otherwise legitimate client. A queued-message limit is not a
universal cap on all connection RAM: transport buffers, in-progress messages
and initial synchronization also use memory. Check initial entity discovery,
reconnects and confirmed message delivery after changing it.

The [BLE component documentation](https://esphome.io/components/esp32_ble/)
describes the shared connection and notification limits. A valid compile does
not prove that a particular charger's notification path works after reducing
these limits; verify it with the charger powered and in range.

## Separate radio-path failures from memory pressure

ESPHome's [post-connect roaming](https://esphome.io/components/wifi/#post-connect-roaming)
normally checks for a better AP at five-minute intervals, up to three times.
Scans temporarily take the radio away from its current channel. A subsequent
AP switch closes TCP connections. A reported WiFi association alone therefore
does not prove an uninterrupted IP/API path.

For a stationary receiver, a controlled trial can set
`wifi.post_connect_roaming: false`. This stops the additional post-connect AP
search; it does not pin a BSSID or disable ordinary reconnects after link loss.
It also means the receiver will not proactively seek a better AP while the
current connection survives. Timing near five minutes is a hypothesis to test,
not evidence that roaming caused a particular outage. Check the actual AP,
radio logs, firmware version and recovery without a reboot before concluding.

## Reduce diagnostic publishing without disabling evidence

Slow periodic diagnostic counters and completed-gap summaries can publish every
30 seconds while the in-device outage sampler keeps running every second.
That preserves its minimum-memory evidence without publishing each observation.
The request/echo/confirmation handshake must retain immediate responses, and
the freshness policy must remain independent of the display-counter interval.
Do not slow charger status or energy processing as a substitute for controlling
diagnostic traffic. Raw protocol capture is a separate workload to account for.

## Evidence before calling a change successful

Back up the old source, included headers, actual OTA binary and partition table.
Record the compiler/SDK version as well as a configuration hash: a builder
update does not update an already-running ESP, and an unchanged configuration
hash alone cannot identify the compiled firmware's implementation.

Validate and compile first. Confirm the new image still fits the existing OTA
slot and preserves NVS layout before installation. Keep charger-control and
energy logic unchanged for a transport-only change. Avoid doing an OTA during
a charging test. Configure the server's compilation parallelism separately
from runtime behavior so a build does not exhaust HA host memory.

After installation, verify the deployed version, boot cause, uptime progression,
new diagnostic entities and multiple fresh HA round trips. Then examine memory
and connection behavior over a longer fixed-version interval. Also test with
BLE actually connected: a receiver without its charger has a different workload.
A short no-charger check cannot prove the old fault is fixed, charging controls
work, or energy accounting is accurate. An automatic periodic reboot would
hide the symptom rather than establish its cause.

## Crypto compatibility when moving to ESP-IDF 6

ESP-IDF 6 moved away from legacy Mbed TLS primitive headers; see Espressif's
[migration guide](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/migration-guides/release-6.x/6.0/security.html).
A private adapter using `mbedtls/aes.h` may need to use the supported
`aes/esp_aes.h` interface instead. Verify context initialization/freeing, key
length, encryption/decryption mode, mutable IV handling and error propagation.
Do not change packet padding, key selection, framing or CRC as part of this
compatibility adaptation.

`aes_cbc_probe.hpp` supplies a transport-free known-answer check based on the
first AES-128-CBC block in [NIST SP 800-38A, F.2.1/F.2.2](https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-38a.pdf).
It accepts a backend callback and checks encryption and decryption separately,
resetting the IV in between. It contains only public reference data, no charger
keys, radio operation or platform dependency. An ESP adapter can run it once
at boot and publish only the pass/fail result. It sends no test packet to the
charger and is not a cryptographic certification or complete protocol test.

The host test independently verifies the public vector using Python's crypto
library, compiles the actual C++ helper and exercises corrupt outputs, backend
failures and IV mutation. Its synthetic callback is not the ESP hardware AES
implementation; a separate on-device result is required to validate that path.
