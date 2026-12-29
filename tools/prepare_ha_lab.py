"""Prepare installed-HA frontend and optional native-browser dependency pins.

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

# Native get_services validates supported features against these base domains;
# the frontend also requests Recorder's basic API. Read installed manifests
# without starting any of the integrations during preparation.
BROWSER_COMPONENTS = (
    "ai_task",
    "alarm_control_panel",
    "assist_satellite",
    "calendar",
    "camera",
    "climate",
    "cover",
    "fan",
    "humidifier",
    "light",
    "lock",
    "media_player",
    "notify",
    "remote",
    "recorder",
    "siren",
    "todo",
    "update",
    "vacuum",
    "water_heater",
)


def browser_requirements():
    """Resolve exact installed-HA pins needed by native service descriptions."""
    root = distribution("homeassistant").locate_file("homeassistant/components")
    pending, visited, pins = list(BROWSER_COMPONENTS), set(), {}
    while pending:
        domain = pending.pop()
        if (
            not isinstance(domain, str)
            or re.fullmatch(r"[a-z][a-z0-9_]*", domain) is None
        ):
            raise ValueError("Unexpected installed HA dependency domain")
        if domain in visited:
            continue
        visited.add(domain)
        if len(visited) > 128:
            raise ValueError("Unexpected installed HA dependency count")
        manifest = json.loads((root / domain / "manifest.json").read_text())
        dependencies = manifest.get("dependencies", [])
        requirements = manifest.get("requirements", [])
        if not isinstance(dependencies, list) or not isinstance(requirements, list):
            raise TypeError("Unexpected installed HA dependency manifest")
        pending.extend(dependencies)
        for requirement in requirements:
            if (
                not isinstance(requirement, str)
                or re.fullmatch(
                    r"[A-Za-z0-9][A-Za-z0-9_.-]*==[A-Za-z0-9][A-Za-z0-9_.+!-]*",
                    requirement,
                )
                is None
            ):
                raise ValueError("Unexpected installed HA browser requirement")
            name, version = requirement.split("==")
            name = re.sub(r"[-_.]+", "-", name.lower())
            if name in pins and pins[name] != version:
                raise ValueError("Conflicting installed HA browser requirement")
            pins[name] = version
    return [f"{name}=={pins[name]}" for name in sorted(pins)]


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
    parser.add_argument(
        "--browser",
        action="store_true",
        help="Also prepare native service-description dependencies for browser journeys",
    )
    args = parser.parse_args()
    requirements = [frontend_requirement()]
    if args.browser:
        requirements.extend(browser_requirements())
    if args.install:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                *requirements,
            ],
            check=True,
        )
    else:
        print("\n".join(requirements))


if __name__ == "__main__":
    main()
