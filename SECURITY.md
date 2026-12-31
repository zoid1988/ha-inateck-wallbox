# Private data and review

Do not commit real Wi-Fi credentials, API encryption keys, bearer tokens, account
profiles, device communication keys, personal identifiers, raw captures or
compiled firmware. Firmware images can contain embedded credentials even when
their filenames look harmless.

All protocol keys must be supplied by the caller. The protocol core performs no implicit credential discovery or device operations.
The optional account transport makes only explicitly awaited account requests.
The HA read-only MQTT worker is enabled by the selected cloud data mode,
eligible explicitly opted-in fallback, or a separately enabled local diagnostic
observer. Merely linking an account does not enable every role. It subscribes
to exact owned-device/account topics and publishes fixed read/heartbeat
requests, with no charge-control path. Disabling all applicable cloud roles
closes the connection; disabling diagnostic observation alone does not disable
a selected cloud source. See [source policy](docs/source-switching.md).
The explicit bootstrap reader accepts a digest-pinned public app file; the HA
provider offers its one-time, consented download and private local cache. No app
code or manufacturer key table is distributed or executed. No password is stored.
Synthetic fixtures are for tests only.

Run `python tools/check_public_tree.py` before committing. Its heuristic checks
supplement manual review and a separate private audit against known local
secrets. Passing the scanner is not a guarantee of safe publication. Review the
staged diff and source archives, and use hosting-provider secret scanning where
available before uploading changes.

Reports and logs for the private installation stay outside this repository.
Do not open a public issue containing tokens, passwords or real raw captures.
No dedicated security-reporting address has been established for this prototype.

For a reduced protocol summary, see `build_diagnostic_report` and
`docs/diagnostics.md`. It uses fixed output fields rather than trying to mask
secrets inside arbitrary text. Raw frames, keys and exception text are omitted;
its output is still a description of observed device behavior. The caller must
review the summary before sharing and keep the original input private.

Profile-validation results contain connection credentials used by the optional
MQTT client.
Their repr hides the fields; explicit serialization still reveals them. Keep
those objects out of logs/diagnostic output. The parser neither decrypts account
data nor persists it. The retry helpers are intended only for connection/read
recovery; never use their decisions to replay a current/start/stop command.
