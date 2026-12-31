<a id="beta-1-installieren-und-testen"></a>

# Install and test Beta 1

Beta 1 is for users who want to try the read-only integration and provide
specific feedback. It supports HA 2026.12.0+. The examined hardware variant is
VCS-Z4-22S; public ESP receiver acceptance and current live cloud measurements
still need confirmation. Start/stop and current changes remain locked.

<a id="download-wählen"></a>

## Choose a download

[Beta 1 is published](https://github.com/zoid1988/ha-inateck-wallbox/releases/tag/v0.1.0-beta.1)
as a prerelease. Other published versions appear under
[GitHub Releases](https://github.com/zoid1988/ha-inateck-wallbox/releases).
A revision on `main` can contain newer, unpublished development work.

For Marketplace/HACS installation, add the repository using the
[existing installation guide](marketplace.md). Explicitly select the desired
prerelease; a beta is not an automatic stable update.

For manual installation, download `inateck-wallbox-ha-0.1.0-beta.1.zip` and
`SHA256SUMS` from the same prerelease. The ZIP hash must match its line in
`SHA256SUMS`. For example, on macOS/Linux:

```sh
shasum -a 256 inateck-wallbox-ha-0.1.0-beta.1.zip
```

The ZIP contains `custom_components/inateck_wallbox/`. Copy that complete folder
to `/config/custom_components/inateck_wallbox/`, without nesting another outer
`custom_components` directory inside it. Restart HA and configure Inateck Wallbox
under **Devices & services → Add integration**. HA needs no Python development
tools for this installation.

<a id="aktualisieren-und-zurückkehren"></a>

## Update and roll back

1. Make a full HA backup before updating. For manual installation, also save
   the previous component folder.
2. Replace the complete component folder and restart HA. Keep the existing
   integration entry; do not delete it to update.
3. Check existing devices/entities, names, mappings and any enabled journal.
   Missing fresh data must remain unavailable.
4. If a problem occurs, restore the saved Alpha 17 component folder and restart
   HA. The separate [storage rehearsal](upgrade-rehearsal.md) checks that version
   transition with synthetic data. For earlier Alphas, follow its documented
   limits and restore a full backup where needed.

Firmware and saved ESP counters are a separate update operation. An HA update
does not transfer firmware to the ESP.

<a id="gezielte-rückmeldung"></a>

## Provide focused feedback

Choose the relevant path: existing local ESPHome receiver, Origin cloud or
local preferred. Cloud needs your own Origin account; first setup asks for the
documented download consent. Local use requires existing decoded wallbox entities.

Useful observations: does the wizard finish, do new plausible readings appear,
are names/units correct, do mappings survive restart, and do diagnostics help
explain a real fault? Record the selected path/version and which single action
produced which result. Use the appropriate
[issue form](https://github.com/zoid1988/ha-inateck-wallbox/issues/new/choose) or
[reduced diagnostic helpers](community-diagnostics.md). Passwords, account data,
network keys and raw captures do not belong in public feedback. No new charging
experiment is needed to report a setup or display problem.
