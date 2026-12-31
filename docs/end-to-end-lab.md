# Native HA end-to-end laboratory

This opt-in laboratory installs the **built public component ZIP** into an empty
temporary Home Assistant configuration. Three independent native HA processes
exercise setup, a restart with reauthentication, and a final restart/removal.
It uses no pytest HA fixtures or mocked HA storage. The existing transport-free
unit/integration suites and [saved-storage rehearsal](upgrade-rehearsal.md)
remain separate checks.

```mermaid
flowchart LR
  ZIP[Built component ZIP] --> HA[Disposable native HA]
  HA <-->|Verified HTTPS| Origin[Synthetic Origin peer]
  HA <-->|Verified MQTT TLS| MQTT[Bounded read-only MQTT peer]
  States[Synthetic HA state events] --> HA
  HA --> Store[Real temporary HA stores]
  Store --> Restart[Two fresh HA processes]
  Restart --> Report[Reduced JSON report]
```

## Run

Use the existing separate Python 3.14.2+ HA environment. Installing dependencies
requires ordinary package access; **the lab run itself is loopback-only**.

```sh
python3.14 -m venv .venv-ha
source .venv-ha/bin/activate
python -m pip install -r requirements-ha-test.txt
python tools/prepare_ha_lab.py --install
python tools/build_ha_alpha.py
python tools/check_ha_end_to_end.py --report dist/inateck-end-to-end.json
```

The explicit preparation step reads the exact frontend pin from the installed
HA version's own manifest. Native HA requires that package to avoid recovery
mode, while pytest fixtures do not load it. Without `--install`, the helper only
prints the pin and makes no network request. The lab uses `skip_pip=True`.

An explicit trusted archive/interpreter can be selected:

```sh
python tools/check_ha_end_to_end.py \
  --archive dist/inateck-wallbox-ha-0.1.0-beta.1.zip \
  --python "$VIRTUAL_ENV/bin/python" \
  --report dist/inateck-end-to-end.json
```

Use an **absolute** interpreter path when the launcher is outside that environment:
child working directories are deliberately temporary. The default interpreter is
the launcher's current Python executable. Allow about 2–4 minutes on a normal
development machine; every phase has a 240-second deadline. Journal closure uses
the real one-minute idle setting and unmodified wall-clock time. Cloud poll,
reply and freshness deadlines are shortened only inside the disposable process.
Broker retry delays and local recovery timing remain production defaults.

For a failed local run, add `--debug-log /tmp/inateck-lab.log`. That log contains
synthetic-only native HA diagnostics and local paths. It is not a published CI
artifact. Some minimal HA environments report unavailable optional camera/media
libraries; those messages are separate from the checked wallbox scenarios.

## What is exercised

| Phase | Checks |
| --- | --- |
| Setup | Empty wallbox configuration; explicit preparation consent; cancelled download; synthetic pinned archive and private cache; invalid password; unsupported device; successful native login/device selection; actual HTTPS and aiomqtt/Paho exchanges |
| Data and failures | Correlated diagnostic measurements; retained, delayed and malformed replies rejected; missing replies expire to unavailable; abrupt broker outage and real reconnection; no control requests or unexpected subscriptions |
| Local and journal | Native registry/state boundary for a synthetic local source; reviewed source attachment and local preference closing cloud activity; opt-in settings/tariff through native options flows; measured counter difference and exact cost; real idle timeout; read-only CSV; stale source closes an uncertain journal segment |
| First restart | Native config, device/entity registry and journal stores persist; custom entity name/ID and tariff survive; interrupted session stays uncertain; restored values do not become fresh charging data; fresh local reports restore availability without cloud traffic; expired session triggers native reauth and recovery without replacing identity |
| Final restart | Recheck persistence and absence of phantom sessions; normal integration removal deletes its journal store while preserving the upstream synthetic source; owned peers and connections close |

The source is an explicitly synthetic **HA registry/state boundary**. An ignored
`esphome` entry owns its device and rows, so no ESP API runtime, Bluetooth or
receiver firmware runs. Its state events carry units, connection/freshness flags
and a reviewed local energy counter. This tests our HA adapter, not ESPHome radio
behavior or actual charger measurements.

The application fixture is generated inert nested ZIP data with its own pins and
plaintext test constant. It contains no vendor binary or real account material.
The real preparation/cache code downloads and validates that fixture over HTTPS.
The known response-envelope format is encoded independently using synthetic
account/key values. No real app download or manufacturer service is contacted.

The MQTT peer implements only the client-used subset of
[MQTT 3.1.1](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html):
CONNECT/CONNACK, exact subscriptions/SUBACK, QoS-1 request/PUBACK, diagnostic
reply publications, PING and disconnect. It rejects commands other than the
fixed diagnostic read and the two existing server-read codes. It is a fixture,
not an interoperable replacement broker or a conformance certification.

## Isolation and reports

The launcher uses `-I`, a small environment allowlist and temporary HOME/TMP
directories. Production modules must resolve beneath the installed ZIP root.
Only test endpoint routing, bootstrap fixture pins and cloud test timing are
overridden. The native backend configuration/option flows, transport requests,
response validation, MQTT client, source selection, journal and HA stores run
unchanged. This is backend flow automation; it does not claim browser rendering
or frontend interaction coverage. The separate first-setup GUI proof still
applies independently.

Both peers and HA's required HTTP listener use disposable loopback ports. A
process-local socket guard refuses external TCP/UDP destinations and non-loopback
listeners. Auxiliary native HA HTTP clients use a lab resolver that refuses other
hosts and avoids multicast discovery; native interface route detection is fixed
to loopback as well. Proxy/account environment variables are
not inherited. These are safeguards for **trusted project code**, not an OS
security sandbox for untrusted archives.

TLS certificate and hostname verification remain enabled. A private temporary CA
is trusted explicitly; a client without it must fail before application data is
sent. Endpoint redirection follows
[aiohttp's resolver/TLS facilities](https://docs.aiohttp.org/en/stable/client_advanced.html).
Nothing changes production TLS, endpoints, credentials or firmware.

`dist/inateck-end-to-end.json` contains the component version/hash, HA version,
fixed check names/booleans and bounded HTTP/MQTT counters for each phase. A strict
allowlist rejects omitted checks, extra payloads, unexpected names and invalid
counter values. Certificates, private keys, private stores, raw responses,
addresses, device/account identifiers and CSV content are not included. Temporary
installations and synthetic sessions are removed after the run, including failed
child runs.

A failed child/deadline or invalid stage report produces a reduced `failed`
summary with the fixed phase name and any previously reviewed successful stages.
It does not reuse an older successful report or copy raw failure output into the
artifact. Keep the optional local debug log when detailed diagnosis is needed.

GitHub's HA workflow runs the lab on the existing HA 2026.12.0/.2/.3 matrix after
building the ZIP. The report accompanies the component and the earlier storage
rehearsal in the per-version review artifact, including when the lab step fails.
Ordinary pytest tests stay
transport-free and include lab framing, routing, shutdown-order, cleanup and
report-boundary regressions.

## What this does not release

Local validation on 29 December 2026 passed all **60 fixed checks per version**
(29 setup, 15 restart, 16 final) on native HA 2026.12.0 and 2026.12.3. The 26
transport-free lab boundary tests are part of 1,260 passing Python/native tests;
the existing 479 HA tests passed on each of those two versions. The existing
five-scenario, three-process saved-storage rehearsal also passed. The integration
ZIP at that historical checkpoint remained Alpha 16 with the same 47 production
files: that package changed test infrastructure and documentation only. Later
software/publication status belongs in [PROJECT_STATE.md](../PROJECT_STATE.md).
Commit-specific CI evidence is available from the HA workflow's per-version
artifacts; temporary downloads are not the only durable status record.

Passing synthetic clients/servers cannot prove compatibility with a changed
Origin service, real cloud measurement replies, public ESP provisioning,
Bluetooth reconnects, receiver stability or physical start/stop behavior. B1/B2/B3
and public hardware/control release locks remain unchanged. No new firmware,
production HA installation, marketplace publication or release tag is needed for
this test-infrastructure package.
