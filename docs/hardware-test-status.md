# Hardware test status — 21 December 2026

These observations concern an **already installed private ESPHome prototype**
(ESPHome 2026.12.1, Home Assistant 2026.12.3) and the examined VCS-Z4-22S.
No new receiver firmware was installed during this session. The public alpha.10
receiver and its HA control adapter remain hardware-locked and unaccepted.
This is a functional test record, not a release or a permanent-reliability claim.

## Supervised vehicle session

| Check on the installed private path | Observed result |
| --- | --- |
| Set 6 A before connecting the vehicle | Acknowledgement and fresh limit readback; actual charging observed after connection. |
| Change 6 → 10 A under load through HA | Acknowledgement, fresh limit readback and increased measured current/power; vehicle display also checked. |
| Stop through HA | Acknowledgement, repeated paused state and zero measured current/power; owner confirmed the vehicle stopped. |
| Start through HA | Acknowledgement and fresh charging/current/power feedback; owner confirmed charging resumed. |
| Change 10 → 6 A under load through HA | Acknowledgement, fresh 6 A limit and reduced measured current/power. |
| Final stop and disconnect | Paused state, zero measured current/power, then a fresh unplugged state. |
| Restore the original limit without a vehicle | Acknowledgement and fresh readback; no further charging command. |

Each submitted setting/charge request was handed off once. Refused prechecks
sent no setting request. A GATT completion or application acknowledgement alone
was not treated as physical confirmation.

The session counter restarted after stop/start while the accumulated total
continued. The earlier energy-quality warning remains applicable. These checks
do not establish billing accuracy, recover missed historical energy or prove
energy migration into a different receiver implementation.

## Reconnection and the earlier failures

The first HA entry-reload attempt failed: HA entities remained unavailable while
USB/BLE reads continued. Later, an API no-client timeout caused an automatic ESP
restart. Other direct native API observations also timed out. These failures
remain part of the record.

Successful short checks later observed:

- Reloading the HA ESPHome entry recovered fresh readings and advancing confirmed
  HA–ESP exchanges, with no ESP restart during the test.
- A controlled ESP restart recovered fresh readings and retained the observed
  limit/energy total; the setting-request counter showed no replay.
- At the owner's chosen fixed location, another HA entry reload recovered
  without ESP restart, despite weak reported WLAN signal.
- A short physical wallbox power cycle at that location produced an observed
  BLE loss followed by fresh readings. Continuous USB capture showed no ESP
  restart; the setting-request counter remained unchanged and the observed
  limit/energy total were retained.

An earlier wallbox-return attempt was inconclusive: the ESP was unavailable, and
opening USB capture was accompanied by a POWERON_RESET. That attempt cannot be
counted as unassisted recovery. Equipment was also moved during the investigation;
its different WLAN conditions must not be presented as one controlled trial.
WLAN authentication/handshake failures and access-point changes were observed.
No single cause of the earlier connection failures has been established.

## What remains open

1. A fixed, uninterrupted 24-hour observation with active BLE polling, advancing
   HA exchanges, uptime and memory evidence. A short successful check is not a
   completed long-term test. Missing data, resets or stopped observation cannot
   count as a pass.
2. Safe installation and rollback planning for the **public** receiver, including
   real partitions, the installed image and energy/entity migration. The old
   private energy record is not automatically transferred.
3. The public adapter's missing live preflight sources and correlated metadata,
   followed by its own [hardware acceptance](hardware-acceptance.md). Successful
   private controls do not justify enabling public control gates.

The detailed installation-specific records stay private. This page deliberately
omits raw captures, local addresses, account information and device identifiers.
