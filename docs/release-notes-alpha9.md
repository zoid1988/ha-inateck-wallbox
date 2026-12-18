# Alpha.9 — explicit receiver network-key provisioning

Owners of a compatible public receiver can transfer the linked charger's Origin
network slots through Options instead of editing ESP YAML keys. Transfer/erase
requires explicit confirmation, encrypted ESPHome API, matching receiver/charger
identity and a correlated storage response. Old firmware is rejected. No public
charging controls or implicit cloud fallback are introduced.

The receiver persists a separate versioned network-key record, loads it locally
at reboot and can logically erase it after Origin unlink. Existing energy
records and HA entity bindings are preserved by setup. It does not migrate the
private firmware's energy totals or install firmware. See [setup and limits](receiver-provisioning.md).

Synthetic protocol/native/HA tests and a local ESPHome 2026.12.0 ESP32 build are
available. Physical installation, BLE slot sufficiency, NVS power-loss acceptance
and long-running radio reliability remain pending. The Origin download mirror
limitation from alpha.8 remains separate. No release publication is implied.
