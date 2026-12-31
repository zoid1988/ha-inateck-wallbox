<a id="reale-marketplace-installationsprobe--27-dezember-2026"></a>

# Real Marketplace installation probe — 27 December 2026

Plan package **A1** was checked with an independent native HA Core **2026.12.3**
process and frontend **20261125.7** on macOS. The configuration was created for
this probe, without an Inateck entry, ESPHome device or Origin cache. General HA
onboarding, including a local test owner, used the normal onboarding API. The
actual Marketplace sequence then ran through the real HA frontend.

The instance listened only locally. No production HA installation, wallbox or
ESP was contacted. No Origin credentials, bootstrap download, provisioning or
charging commands were used.

| Check | Observation |
| --- | --- |
| Add repository | Settings → Marketplace → Add from link worked with the public GitHub repository. |
| GitHub prerequisite | Normal device activation completed after explicit owner approval. GitHub displayed read-only access to public information. |
| First installation | Marketplace installed commit `2e90308`, manifest `0.1.0-alpha.11`; no manual component or private developer-file copying. |
| Package content | All 38 installed component files matched that public commit. |
| Setup dialog | Connection selection opened without import/dependency errors. With no ESPHome device, only the cloud entry point appeared as expected; the flow was cancelled. |
| Restart | The installation survived stopping/restarting the HA process and the wizard opened again. |
| Warning found | HA reported deprecated `device_registry.devices.values()` usage. Commit `952ba7f` uses supported iteration and public per-device entity queries. |
| Update | Refresh information offered `952ba7f`. The normal update entity installed it; all 38 files again matched the public commit. |
| Update restart | The normal restart action was triggered in the frontend and the stopped Core process was started again. The wizard opened without the Inateck compatibility warning. |
| Uninstall | The normal Marketplace dialog removed component files and showed Not installed. The expected restart notice for loaded code appeared; final test-instance shutdown removed that code from the running process. |
| Cleanup | The probe-only Marketplace entry and locally stored GitHub access were removed through the normal HA API. Saved configuration then contained neither Marketplace nor Inateck entries. Temporary API access was removed and the instance stopped. Existing global HACS application grants for other installations were not revoked. |

The regression test exercises device selection with a collection lacking the
deprecated dictionary methods. Locally, **298 HA tests** passed on 2026.12.0 and
.3, plus **1,234 Python/C++ tests**. On `952ba7f`, GitHub HA workflows including
.2, Repository validation and Python/native passed. The unchanged ESP build did
not run for this HA-only change, following A0.

<a id="grenzen-des-nachweises"></a>

## Evidence limits

This was an actual Marketplace/browser/Core-process test, not a relabelled
fixture or ZIP rehearsal. It was not a full HA OS/container test or a configured
charger installation. There was no source whose measurements or real history
could be checked. At that date, fresh Origin access, public ESP provisioning,
BLE communication, measurements and long-term stability remained separate open
acceptance items. Fresh Origin setup subsequently passed on 29 December; see the
[separate record](first-setup-check.md) and [current state](../PROJECT_STATE.md).
The native macOS environment also reported installation-method and unused media
library notices; these were not interpreted as Inateck faults or device acceptance.

Private paths, account data, device codes, tokens and complete logs are excluded
from this public record. This probe did not publish a release or request catalog
inclusion. Its dated versions, file counts and outcomes remain historical evidence.
