<a id="install-the-alpha-from-a-marketplace-link"></a>

# Install the read-only integration from a Marketplace link

The public repository can be added as a custom repository before it is in the
searchable catalog. **Installation and a working first-time charger setup are
separate checks.** This project is an experimental read-only beta for
the examined Inateck VCS-Z4-22S.

## Install

1. Use Home Assistant **2026.12.0 or later** and make a backup before updating an
   existing installation.
2. Open **Settings → Marketplace → Add from link**. Connect GitHub if prompted;
   custom repositories need this connection.
3. Paste `https://github.com/zoid1988/ha-inateck-wallbox`. If asked for a category,
   choose **Integration**. Alternatively use the
   [Marketplace link](https://my.home-assistant.io/redirect/marketplace_repository/?owner=zoid1988&repository=ha-inateck-wallbox&category=integration).
4. Open **Inateck Wallbox**, review its limitations and select the intended
   version. [Beta 1](https://github.com/zoid1988/ha-inateck-wallbox/releases/tag/v0.1.0-beta.1)
   is a published prerelease: opt into/select that prerelease explicitly. Check
   the selected tag/version; the default branch can contain newer development
   work and is not a frozen stable version.
5. Follow the Marketplace's restart request if one appears. A first installation
   with a config flow can load without restarting; updating an already loaded
   integration needs a restart.
6. Open **Settings → Devices & services → Add integration → Inateck Wallbox**.
   Choose the local ESPHome or Origin cloud setup and follow the
   [configuration guide](ha-alpha.md).

No shell, Python package installation or manual copying is needed for the HA
integration. The Marketplace does not install or flash the separate ESP firmware.
The local review ZIP built by `tools/build_ha_alpha.py` is not configured as a
Marketplace `zip_release` asset; the current repository layout is used instead.

## What a new user can expect

| Starting point | Current state |
| --- | --- |
| Existing decoded ESPHome status/power sensors in HA | Local assignment needs no Origin account or bootstrap download. HA fixtures exercise setup, readings, reconfiguration, recovery and unloading. |
| No ESP, new Origin account setup | The GUI and automatic preparation exist. Fresh preparation from empty HA storage passed on 29 December 2026 with the unchanged public code. A separate fresh GUI then completed real sign-in, supported-device selection and broker connection. Live device replies remain pending; see the [first-setup check](first-setup-check.md). |
| New public ESPHome receiver | The separate firmware compiles, but physical BLE/provisioning acceptance remains open. Installing the HA integration does not make an unprovisioned receiver ready. |
| Charging start/stop or current adjustment | Public controls remain disabled and hardware-locked. They are not a released feature. |

The repository's Marketplace validation and hassfest checks pass without ignored
checks. HA tests cover 2026.12.0, .2 and .3; archive upgrade/rollback rehearsals
use isolated synthetic storage. A separate [real Marketplace installation probe](marketplace-install-test.md)
on HA 2026.12.3 verified first installation, the setup dialog, an update, restart
and removal. The separate [fresh Origin check](first-setup-check.md) subsequently passed
preparation, real sign-in, device selection and broker connection on 29 December.
Live cloud measurements, public receiver acceptance and charger reliability
remain separate.
See the [historical bootstrap limitation](release-notes-alpha8.md),
[receiver scope](decoded-receiver.md) and [hardware record](hardware-test-status.md).

## Later: appear in the searchable catalog

This is not necessary for installation from a link. The remaining publishing
steps include a suitable published GitHub release and a completed submission
to the `integration` list in `hacs/default`. Beta 1 is already published; no
catalog submission is claimed by this record. That repository still
provides the built-in Marketplace catalog. Acceptance and review timing are
controlled by its maintainers; publication alone does not put us in the catalog.

Before a general end-user release, our project still needs live read replies
from the now-verified fresh Origin setup and physical acceptance of the public
read-only receiver/provisioning path, including recovery. These are project
readiness criteria, not a claim that the catalog requires a particular duration
of hardware testing. Vehicle control acceptance can stay separate from a
read-only first release. No release or catalog submission is made by this guide.

Sources, checked 27 December 2026:

- [How the Marketplace works](https://contributors.home-assistant.io/marketplace/how-it-works/)
- [Add from a link and get into the catalog](https://contributors.home-assistant.io/marketplace/guides/catalog/)
- [Releases and updates](https://contributors.home-assistant.io/marketplace/guides/releases/)
