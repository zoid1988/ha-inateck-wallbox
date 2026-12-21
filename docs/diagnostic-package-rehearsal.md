# Rehearse the installed diagnostic package

`tools/check_diagnostic_package.py` checks a **trusted project wheel**, in a new
temporary virtual environment, using actual command-line entry points. This
detects files missing from the wheel, accidental imports from the checkout and
diagnostic helpers that unexpectedly require optional runtime dependencies.

Build the project's source/wheel using the documented locked build environment,
then run:

```sh
python -m build --no-isolation
python tools/check_diagnostic_package.py --wheel dist/*.whl
```

Supply exactly one wheel. Keep build artifacts outside public issue attachments.
The protocol CI runs this rehearsal after building its wheel; a local result is
not a claim that the GitHub-hosted job has run.

## The actual sequence

1. Inspect bounded wheel metadata, required module names and archive structure.
   Retain an immutable byte snapshot and its SHA256 for the artifact identity.
2. Create a disposable virtual environment. Install that exact wheel with
   `--no-index --no-deps`. No dependency download is requested. The target Python
   runs in isolated mode, outside the source checkout, without inherited account
   credentials or `PYTHONPATH`/`PYTHONHOME` context.
3. Check installed package/distribution versions and the package's import path.
4. Run the direct receiver-health CLI and HA-history importer against two forms
   of the same synthetic timeline. Their evidence must match, including the
   earlier outage and reset after subsequent recovery.
5. Run the energy-checkpoint CLI and verify exact words, the retained uncertain-
   jump bit, historical warning and reserved field.
6. Run the OTA-size CLI on deliberately **non-firmware** bytes. Distinguish a file
   fitting the target slot from one fitting both slots. Image acceptance and
   installation approval must remain false.

The successful report contains package identity and check results, not fixture
contents, source paths or device identifiers. Temporary installs and inputs are
removed. Failures produce a fixed CLI error rather than echoing subprocess logs.

## Scope

This verifies the selected **diagnostic CLIs** without installing their declared
protocol/cloud dependencies. It is not the normal installation procedure for the
full protocol library and does not establish that all package features work
without dependencies. It does not install or exercise the HA integration.

Only use trusted project artifacts: installing/importing a wheel executes code.
A matching name, version or hash is not a malware check, and a virtual environment
is not a security sandbox. The rehearsal is a local packaging/behavior check,
not an authenticity, hardware, charging or 24-hour stability certification.
It performs no HA, Origin, BLE, USB, firmware-upload or device-control operation.
The running real-installation observation is independent of these temporary tests.
