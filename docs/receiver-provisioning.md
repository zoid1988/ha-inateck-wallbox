# Receiver key setup from Home Assistant — alpha.9

Alpha.9 adds **ESP · transfer Origin keys** and **ESP · erase Origin keys** to
the integration's Options menu for a charger with a local receiver. It transfers
only the selected Origin charger's account network slots **16–23**. No password,
Origin bearer token, MQTT password or original-app key table is sent to the ESP.
The operation does not start/stop charging or change its current limit.

This path is implemented and tested with synthetic HA/ESP transports and a local
ESPHome build. It has not yet been installed or accepted on the physical ESP.
Whether account network slots alone enable a fresh BLE session still needs a
real-wallbox test. Storage confirmation is not proof of charger communication.

## Prerequisites and GUI steps

1. Prepare a separate/reviewed ESP with the current
   [decoded receiver example](../examples/decoded_receiver.yaml). Its BLE client
   and component use the same wallbox MAC secret; validation rejects mismatches.
   Keep `keys: []` for GUI setup. WiFi, native API encryption and the initial
   firmware installation still need ESPHome; HA does not flash this firmware.
2. Add that ESP through HA's normal ESPHome integration. It must be online with
   an encrypted native API connection and advertise the new response-capable
   `inateck_receiver_provision_v1` action. Older/private receiver firmware is
   rejected without writing keys. The bridge is scoped to the tested HA
   2026.12.0/2026.12.2 API models; other versions need verification.
3. Set up/map the local receiver in Inateck Wallbox, or attach it to the existing
   cloud entry using Reconfigure. Link the matching Origin charger via Options
   if it is not already linked. The first app-data bootstrap remains subject to
   [the existing mirror limitation](release-notes-alpha8.md).
4. Open **Options → ESP · transfer Origin keys**, review the selected entry and
   confirm. HA checks the receiver identity, fetches fresh keys for the already
   linked account/device, and sends one explicit install request. No second
   password or manual YAML key editing is needed while the saved Origin session
   is valid. An expired session needs normal Origin reauthentication first.
5. A successful result means the ESP acknowledged an NVS commit and applied the
   network slots. Bluetooth is disconnected briefly; normal receiver reconnection
   follows. Check fresh decoded status/power and reply-age diagnostics. Missing
   incoming decryption slots remain a distinct problem; no bundled manufacturer
   keys are silently substituted.

After provisioning, the receiver loads its network slots from local NVS at boot.
It does not request Origin or HA credentials on normal restart. Existing cloud
mode/observer/fallback choices are not changed by provisioning; disable them
separately if local-only operation is desired. This does not change the wallbox's
own cloud use. The flow preserves mappings, entity identities and energy records.

## Removal and replacement

Use **Options → ESP · erase Origin keys** while that receiver is online. It
clears the provisioned network slots as a complete record and confirms the commit.
It does not remove manually compiled base slots, HA's Origin session, mappings
or the energy record. If static network slots were compiled into the firmware,
the saved empty record overrides them on reboot; removing secrets embedded in
firmware itself still requires a reviewed rebuild.

A small private binding (source device and charger MAC, no keys) is saved in HA
after confirmed provisioning, so explicit erase remains available after Origin
unlink. An unrelated replacement receiver cannot inherit that binding silently.
Reconfigure/relink deliberately before provisioning a different receiver.

Removing the HA integration or unlinking Origin **does not remotely erase keys**
on an offline ESP. Use explicit erase before retiring the receiver. NVS wear
levelling can retain old physical flash pages; this is logical erasure, not a
forensic wipe. Preserve the existing firmware/energy backup before replacement.
The prototype has no automatic migration of private firmware identity or totals.

## Confirmation, failures and cancellation

The response includes only schema version, request ID, target MAC, outcome and
a configured boolean. HA checks the complete shape and request/target correlation;
an RPC write completion alone is insufficient. Unsupported actions, keyless
connections, wrong targets, invalid slots and busy writes are rejected.

The ESP validates the whole candidate before attempting storage. All network
slots are stored in one versioned NVS blob; failed persistence leaves active RAM
keys unchanged. An observed storage error blocks normal receiver polling until
explicit repair/re-provisioning. Synthetic tests exercise this contract; actual
power-loss durability of an NVS commit still needs hardware acceptance.

There is no automatic retry, key rotation, queue or reconnection replay. A lost
response, cancellation or disconnect after dispatch can leave the ESP changed
without HA receiving confirmation. HA then does not claim successful setup or
roll back blindly. Inspect the receiver and retry/erase deliberately when its
state is clear. Cancellation before dispatch sends no material. Concurrent
provisioning/removal of the same source is rejected as busy.

## Secret handling and compatibility

The HA code uses the existing encrypted ESPHome client directly. Secret payloads
are not passed through HA's general service bus, entity states, diagnostics,
options or config-entry storage. Fresh key objects exist in memory only for the
explicit operation. HA retains only its already linked Origin session and the
non-key receiver binding. No extra permanent cloud connection is created.

NVS is **not encrypted at rest by this component**. Protect physical device and
backup access. Native API/OTA/WiFi secrets and any manually compiled keys remain
sensitive. Low-level verbose protocol logging or a debugger can expose RPC
payloads despite encrypted transport; do not share unreviewed full API traces.
The integration's normal errors are fixed reasons and do not echo peer payloads.
There is no claim of forensic memory clearing or protection from a compromised
HA administrator/API key holder.

The component checks native API encryption during ESPHome validation. HA also
checks the effective client's Noise key, online state, parent-device binding,
action argument types and response mode. No additional ESP socket is opened.
This bridge uses ESPHome's runtime client/services in the tested HA versions,
rather than a standalone protocol connection; future API changes must fail
closed and be covered before claiming compatibility.

## Tests without hardware

- `tests/test_receiver_setup.py`: actual native C++ validation/storage-callback
  logic, complete slot sets, invalid/duplicate material, wrong target, busy,
  storage failure, saved-record validation, simulated restart and logical erase.
- `tests_ha/test_receiver_setup.py`: real options flows, explicit consent,
  insecure/unsupported receivers, identity changes, confirmation failures,
  cancellation before/after dispatch, no retries, erase after unlink and entity/
  energy preservation. A separate smoke check uses the real pinned API client's
  RPC serializer/correlation with only its socket boundary replaced.
- `tools/check_receiver_config.py --compile`: generated synthetic secrets,
  encrypted API/target validation and an ESPHome 2026.12.0 classic ESP32 build.

No test logs into a real account, transmits keys to hardware, flashes a device or
proves real BLE delivery. These remain explicit later acceptance steps.
