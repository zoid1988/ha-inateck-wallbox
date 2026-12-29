# Fresh Origin setup check — 29 December 2026

The existing first-setup flow is already implemented in the HA GUI. It offers
explicit consent for a one-time download, validates the pinned archive, prepares
private connection data, then opens account sign-in and device selection. A
working developer cache is not evidence that these steps work from scratch.

## Verified preparation

An isolated HA 2026.12.3 process started with empty Origin storage and used the
unchanged provider from commit `820ffd3`. It did not borrow a previous cache,
account session or private app file. Its public request received HTTP 302 from
`d.apkpure.net`, followed by HTTP 200 from the already-allowed `data.winudf.com`.
The response declared 51,725,573 bytes. The existing pinned archive/package/build,
library and response-constant checks all passed. The newly saved cache validated.
The process stopped and its entire temporary storage was removed.

The earlier documented HTTP 403 on 17 December remains a historical observation;
it was not reproduced in this attempt. This does not guarantee permanent mirror
availability. TLS verification, redirect restrictions, hashes and limits stayed
unchanged. No account request, device operation, alternative key recovery or app
execution was needed for this check.

## Verified native first-user flow

A second, independent HA 2026.12.3 instance on loopback started with no Origin
cache, account session or charger entries. Its component files matched public
commit `820ffd3`. Through the normal GUI it completed connection selection,
explicit download consent and automatic preparation. The owner entered their
existing Origin credentials themselves and proceeded through charger selection.
The supported **VCS-Z4-22S** entry was created and the UI reported the cloud
broker connected. The complete fresh account/device setup criterion **A2 passed**.

The UI also reported no fresh device reply and unavailable measurements. The
charger and ESP were unavailable for hardware checks. A broker connection does
not establish current charger readings: B1/B2/B3 remain pending their own live
measurement, public receiver and recovery acceptance. No charging controls or
production HA installation were changed.

After review, the browser tab and HA process were closed. The entire disposable
GUI configuration was removed, including the new account session, preparation
cache and synthetic local HA authentication. Only reduced proof was retained
privately. No account data, keys or raw private configuration enter this record.

The existing 42 Origin HA cases and 1,234 standalone Python/native C++ cases
passed, including synthetic expected login errors, consent and cancellation.
These complement the real successful GUI path; no intentional failed login was
sent to the owner's account.

No new runtime implementation or release is claimed by this record. The
preparation reads one fixed plaintext constant from a known archive; it does not
decrypt the app or defeat a cryptographic protection. No secret values, app files,
account data or raw private configuration are published here.
