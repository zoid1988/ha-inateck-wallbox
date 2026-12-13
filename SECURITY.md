# Private data and review

Do not commit real Wi-Fi credentials, API encryption keys, bearer tokens, account
profiles, device communication keys, personal identifiers, raw captures or
compiled firmware. Firmware images can contain embedded credentials even when
their filenames look harmless.

All protocol keys must be supplied by the caller. The package performs no
credential discovery, file reads, network access or automatic device operations.
Synthetic fixtures are for tests only.

Run `python tools/check_public_tree.py` before committing. Its heuristic checks
supplement manual review and a separate private audit against known local
secrets. Passing the scanner is not a guarantee of safe publication. Review the
staged diff and source archives, and use hosting-provider secret scanning when
the repository is eventually uploaded.

Reports and logs for the private installation stay outside this repository.
Do not open a public issue containing tokens, passwords or real raw captures.
No dedicated security-reporting address has been established for this prototype.
