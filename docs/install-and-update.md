# Install and update the development package

This installs the Python protocol library and its local examples. The separate
[HA setup](ha-alpha.md) describes the read-only local/cloud integration. Installing this
package does not change an ESP, charger, HA configuration or charge setting.
No account or vehicle is needed for these steps.

## Requirements and first setup

Linux/macOS, Python 3.11 or newer and Git. The complete test suite also needs a
C++17 compiler available as `c++` (or selected with `CXX`). CI currently verifies
Linux/Python 3.11, 3.13, 3.14 and macOS/Python 3.14. Windows instructions have not
been verified.

A public repository can be cloned without an account. If it is still private,
the cloning account needs repository access; use your existing GitHub
authentication or GitHub Desktop. Do not place access tokens in command lines or
files in the checkout.

From a new command-line clone, in bash or zsh:

```sh
git clone https://github.com/zoid1988/ha-inateck-wallbox.git
cd ha-inateck-wallbox
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-test.lock
python -m pip install --no-build-isolation --no-deps -e .
```

For an existing GitHub Desktop clone, open a terminal in that repository and
begin at the virtual-environment step. The environment and build files are
ignored by Git. Real installation configuration, keys and recordings belong
outside this clean source checkout.

## Verify the installation

```sh
python examples/diagnostics_demo.py
python examples/recovery_demo.py
python tools/check_public_tree.py
python -m pytest
```

Both examples use synthetic inputs and print JSON. The first reports four input
frames, three decoded frames and one intentionally invalid frame. The second
shows retry delays of 1, 2 and 4 seconds followed by `stop`, a reauthentication
decision and rejection of an old connection callback. These are calculations:
neither example connects, sleeps, authenticates or commands a device.

`python -m build --no-isolation` optionally builds a source archive and wheel in
`dist/`; it does not upload them. The Apache-2.0 license is included in both.

## Update

Activate the same environment and review local edits before updating:

```sh
git status --short
git pull --ff-only
python -m pip install -r requirements-test.lock
python -m pip install --no-build-isolation --no-deps -e .
python -m pytest
```

If the checkout has diverged, reconcile its history and preserve local edits
before continuing. Only this library is updated; it has no firmware deployment
or automatic HA migration hook. Check the commit's GitHub Actions results as
well as the local tests. The HA integration has a published Beta 1 prerelease;
there is no regular stable release or PyPI publication of this standalone
package. Record the commit ID when reproducing a problem.

## Return to a known commit

With a clean checkout, substitute an actual known-good SHA for
`KNOWN_GOOD_COMMIT`, then reinstall its locked environment/package:

```sh
git switch --detach KNOWN_GOOD_COMMIT
python -m pip install -r requirements-test.lock
python -m pip install --no-build-isolation --no-deps -e .
python -m pytest
```

`git switch main` returns to the main development branch; reinstall its lock and
package again. This changes library sources only. Existing private HA/ESP state
is managed separately and is not restored or reset by a Git checkout.

For a protocol issue, see [reduced diagnostics](diagnostics.md). Review reports
before sharing and retain raw inputs privately. No real credentials or raw
captures are needed to report a failing synthetic test.
