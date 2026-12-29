# Automated HA browser journeys

`tools/check_ha_browser.py` installs the built component ZIP in fresh temporary
native Home Assistant configurations and uses **real headless Chromium** to
operate the actual frontend. No configuration or options-flow responses are
mocked. It reuses the [native laboratory](end-to-end-lab.md)'s synthetic HTTPS
Origin/MQTT peers and validated TLS sessions.

## Run

Use the separate HA Python 3.14.2+ environment:

```sh
python -m pip install -r requirements-ha-test.txt -r requirements-browser.txt
python tools/prepare_ha_lab.py --install --browser
python -m playwright install --only-shell chromium
python tools/build_ha_alpha.py
python tools/check_ha_browser.py --output dist/inateck-browser
```

On Linux, use `python -m playwright install --with-deps --only-shell chromium`
to install the required operating-system libraries before running the lab.
Browser binaries must match the pinned `playwright==1.66.1`. These preparation
steps may download packages; the test journeys themselves connect only to their
temporary HA server. See Playwright's [installation](https://playwright.dev/python/docs/browsers)
and [CI guidance](https://playwright.dev/python/docs/ci).

The browser preparation also resolves the exact requirements from the installed
HA manifests for its service-description base domains and their dependencies.
HA's native `get_services` validates all those domains when the frontend starts,
even when their integrations are not enabled. A minimal pytest installation can
therefore start the backend yet fail to render the frontend (for example, without
`hassil`). Preparation installs the packages only; it does not enable cameras,
voice services or other integrations. The isolated laboratory still skips pip.

Each disposable browser instance enables the real Recorder with its default
temporary SQLite database: this frontend requests `recorder/info` during startup.
An HA process without that integration can reject the startup request with
`unknown_command`. The database stays in the temporary HA directory and is never
published; no production history is loaded.

The default installed browser cache is resolved before the child HOME is
isolated. An explicit `PLAYWRIGHT_BROWSERS_PATH` directory can be shared by the
installation and test commands; package-local mode `0` is deliberately unsupported.
The cache contains executables, not a browsing profile. Each case uses a new
non-persistent context and temporary browser data. No personal browser is opened.

For focused diagnosis:

```sh
python tools/check_ha_browser.py --case de-mobile \
  --output dist/inateck-browser --debug-log /tmp/inateck-browser.log
```

The default matrix is German/English × desktop/mobile: `de-desktop`, `de-mobile`,
`en-desktop`, `en-mobile`. Subsets are explicitly listed in `requested_cases` in
the report. Cases run sequentially, with a five-minute deadline each. A failed
case ends the run; it does not silently skip a journey. On timeout, the worker's
process group is killed so Node/Chromium cannot remain as orphan test processes.

## What the browser does

- Signs in through the real HA login page using a synthetic local owner account.
  It confirms the test instance's temporary loopback HTTP configuration and
  verifies the selected frontend language.
- Finds Inateck through the normal integration picker. Checks missing download
  consent, aborts setup, reopens it, checks a wrong Origin password, aborts again,
  then completes fresh cloud setup and the normal device assignment screen.
- Signs in again through the options dialog and confirms that entry identity is
  preserved while the synthetic session changes.
- Adds a synthetic existing local source through HA's Reconfigure menu, reviews
  its automatically suggested mappings and explicitly confirms attachment.
- Reviews a cloud source change, cancels without changing saved options, then
  applies cloud and local-preferred policies through the UI.
- Sets the journal tariff, checks an invalid currency, corrects only the currency
  and verifies that the user's other form choices are retained. Opens known
  journal history and reads the CSV rendered by the actual frontend.
- Checks dialog bounds in each viewport, captures three successful screenshots,
  rejects unhandled page exceptions and closes browser resources.

The synthetic local source is an ignored ESPHome registry owner with real HA
registry rows and state reports. It does not start an ESP API connection. The
journal display fixture is a known completed observation generated with the
public journal model; it provides 0.04 kWh and EUR 0.012 for deterministic UI/CSV
checks. It is not historical data from a real charger. The separate native lab
still checks live source events, real idle timing and persistence across actual
process restarts; this browser suite does not repeat those timing claims.

The four cases use 1440×1000 desktop and 390×844 mobile viewports. Mobile cases
include Chromium touch/mobile emulation; they do not certify Safari, iOS,
Android hardware or every screen size. Dialog geometry and usable controls are
asserted, rather than a platform-dependent pixel-perfect screenshot baseline.
Selectors use visible text/accessible roles; decorative switch controls are
clicked normally and their actual checked state is verified. Tests do not force
clicks, change field values with JavaScript or drive flows through backend APIs.
Reused dialogs wait for HA's native `dialog-closed` event before another flow is
opened. Picker searches use ordinary keyboard typing. These lifecycle waits
observe frontend events without changing flow state or suppressing errors.

## Boundaries and published evidence

HTTP requests may reach only the exact temporary HA origin. WebSockets may
connect only to its real `/api/websocket` endpoint and pass messages unchanged.
Optional brand-image requests to `brands.home-assistant.io` are blocked and may
display a fallback icon; other attempted destinations fail the case. Browser
background networking is disabled. The native process also retains the existing
loopback socket guard and synthetic account/device peers. These safeguards are
for trusted project code, not an OS sandbox for arbitrary archives or websites.

The frontend is genuine, including unchanged preparation consent wording. The
download it authorizes in the lab is inert generated fixture data, not a vendor
application or real cloud login. The HA owner is prepared through native auth
helpers; this suite tests subsequent login, not initial HA onboarding itself.

`report.json` contains artifact version/hash, HA version, fixed check names,
bounded counters and requested case names. Successful cases must contain the
entire expected check set. Stale reports/screenshots for requested cases are
removed before a rerun. Failure summaries use fixed case names and keep earlier
reviewed successful cases. Bounded failure diagnostics identify completed checks,
timeout/assertion categories, allowlisted rejection codes/checkpoints and local
request/error counts, without URLs, raw
exceptions or page content. Initial HA login-page readiness has a separate
60-second cold-start allowance; normal action deadlines remain bounded.
Native service-catalogue failures print only fixed exception-class names and
bounded installed-code fingerprints with line numbers; raw native logs remain
in the optional local debug file.

Screenshots are limited to fixed case/stage filenames. All accounts, devices,
names and measurements are synthetic. CI publishes the report and PNGs only;
it does not publish browser cookies, storage state, HAR files, traces, video,
private HA stores or optional raw debug logs. Failed cases capture their visible
screen when possible. All temporary profiles, accounts and configurations are
removed with the disposable run.

The existing HA workflow includes a separate browser job on HA 2026.12.3. It runs
all four cases and publishes `ha-browser-2026.12.3-<commit>-<attempt>` for 30 days,
including a failed lab's available report/screenshots. The native backend matrix
continues on HA 2026.12.0/.2/.3. Ordinary pytest stays transport-free and checks
the browser runner's URL/report boundaries and process-group cleanup separately.

Passing these journeys does not replace real cloud, public ESP firmware or
receiver-stability acceptance, and does not unlock charging controls.

## Dated validation

On 29 December 2026 the full four-case run passed **27 fixed checks per case**
(108 total) against the Alpha-17 ZIP on native HA 2026.12.3, producing twelve
synthetic screenshots. The final [code revision](https://github.com/zoid1988/ha-inateck-wallbox/commit/1884c1d46659696517658fef28ecd892fd770018)
also passed all four cases on Linux in the [GitHub HA workflow](https://github.com/zoid1988/ha-inateck-wallbox/actions/runs/52617913527).
The downloaded CI artifact was reviewed: exactly twelve PNGs and a successful
108-check report, with the same component ZIP hash as the local run.
HA 2026.12.0/.2/.3 passed 480 existing/new HA tests per version;
1,293 standalone/native tests passed, including 28 browser-boundary cases and
five manifest-preparation cases.
The native 60-check laboratory passed on Alpha 17, and the saved-storage
Alpha-16 → Alpha-17 → Alpha-16 upgrade/rollback rehearsal passed with retained
local roles and journal history. Hardware acceptance remains a separate task.
