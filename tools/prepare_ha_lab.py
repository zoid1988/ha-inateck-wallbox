"""Print/install the frontend pin required by the installed native HA runtime.

Run before the loopback-only laboratory. Unlike pytest's HA fixtures, native HA
really loads its frontend dependency during startup. This explicit preparation
step may download a package; the laboratory itself never installs dependencies.
"""

import argparse
import json
import re
import subprocess
import sys
from importlib.metadata import distribution


def frontend_requirement():
    manifest = distribution("homeassistant").locate_file(
        "homeassistant/components/frontend/manifest.json"
    )
    requirements = json.loads(manifest.read_text())["requirements"]
    if (
        not isinstance(requirements, list)
        or len(requirements) != 1
        or not isinstance(requirements[0], str)
        or re.fullmatch(r"home-assistant-frontend==\d{8}\.\d+", requirements[0]) is None
    ):
        raise ValueError("Unexpected installed HA frontend requirement")
    return requirements[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--install",
        action="store_true",
        help="Explicitly install the exact native HA frontend dependency",
    )
    args = parser.parse_args()
    requirement = frontend_requirement()
    if args.install:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                requirement,
            ],
            check=True,
        )
    else:
        print(requirement)


if __name__ == "__main__":
    main()
