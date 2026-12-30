"""Build/verify a read-only beta/RC package; never create a tag or release.

Ordinary use is offline. --check-ci explicitly reads GitHub Actions metadata;
its token is taken from GH_TOKEN only then and is never written to the bundle.
"""

import argparse
import ast
import hashlib
import json
import os
import re
import subprocess
import tempfile
import tomllib
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from build_ha_alpha import build_archive
from check_ha_upgrade import read_archive
from check_public_tree import inspect

REQUIRED_WORKFLOWS = ("test.yml", "ha-tests.yml", "receiver.yml", "validate.yml")
PENDING_HARDWARE = (
    "current_cloud_measurements",
    "public_receiver_setup",
    "receiver_stability",
)
SHA = re.compile(r"[0-9a-f]{40}")
VERSION = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)-(beta|rc)\.([1-9]\d*)")


def literal(root, path, name):
    tree = ast.parse((root / path).read_text())
    values = [
        node.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == name
            for target in node.targets
        )
    ]
    if len(values) != 1:
        raise ValueError("Missing or ambiguous release constant")
    return ast.literal_eval(values[0])


def release_identity(root, tag):
    if not isinstance(tag, str) or not tag.startswith("v"):
        raise ValueError("Use a versioned v-prefixed beta/RC tag")
    match = VERSION.fullmatch(tag[1:])
    if not match:
        raise ValueError("Only canonical beta/RC prereleases are supported")
    version = tag[1:]
    python_version = (
        ".".join(match.group(1, 2, 3))
        + ("b" if match[4] == "beta" else "rc")
        + match[5]
    )
    manifest = json.loads(
        (root / "custom_components/inateck_wallbox/manifest.json").read_text()
    )
    project = tomllib.loads((root / "pyproject.toml").read_text())
    if (
        manifest.get("domain") != "inateck_wallbox"
        or manifest.get("version") != version
        or project["project"]["version"] != python_version
        or literal(root, "src/inateck_wallbox/__init__.py", "__version__")
        != python_version
    ):
        raise ValueError("Tag, manifest and Python versions do not match")
    if (
        literal(
            root, "custom_components/inateck_wallbox/control.py", "HARDWARE_ACCEPTED"
        )
        is not False
    ):
        raise ValueError("This prerelease path requires locked HA controls")
    receiver = (root / "components/inateck_wallbox_receiver/receiver.h").read_text()
    declarations = re.findall(r"\bHARDWARE_CONTROL_ACCEPTED\s*=\s*(\w+)\s*;", receiver)
    if declarations != ["false"]:
        raise ValueError("This prerelease path requires locked receiver controls")
    notes = root / "docs/releases" / (version + ".md")
    notes_text = notes.read_text()
    if version not in notes_text:
        raise ValueError("Versioned release notes are missing")
    if re.search(r"\]\((?!https?://|mailto:|#)[^)]+\)", notes_text):
        raise ValueError("Downloadable release notes require absolute links")
    return version, notes


def committed_source(root, expected=None):
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=root, text=True
    ).strip()
    if not SHA.fullmatch(commit) or expected is not None and commit != expected:
        raise ValueError("Checkout does not match the expected source commit")
    if subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=normal"], cwd=root
    ):
        raise ValueError(
            "Commit the complete reviewed source before preparing a prerelease"
        )
    return commit


def github_json(path):
    token = os.environ.get("GH_TOKEN")
    if not token:
        raise ValueError("Explicit GitHub CI checks require GH_TOKEN")
    request = Request(
        "https://api.github.com/" + path,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "User-Agent": "inateck-prerelease",
        },
    )
    try:
        with urlopen(request, timeout=20) as response:
            data = response.read(2_000_001)
    except HTTPError as error:
        if error.code == 404:
            return None
        raise ValueError("GitHub metadata request failed") from None
    if len(data) > 2_000_000:
        raise ValueError("GitHub metadata response exceeds limit")
    return json.loads(data)


def check_ci(repository, commit, *, read=github_json):
    if not re.fullmatch(
        r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository
    ) or not SHA.fullmatch(commit):
        raise ValueError("Invalid repository or source commit")
    results = []
    for workflow in REQUIRED_WORKFLOWS:
        response = read(
            f"repos/{repository}/actions/workflows/{workflow}/runs?head_sha={commit}&per_page=100"
        )
        if not isinstance(response, dict) or not isinstance(
            response.get("workflow_runs"), list
        ):
            raise TypeError("Missing GitHub workflow metadata")
        if not all(isinstance(run, dict) for run in response["workflow_runs"]):
            raise TypeError("Invalid GitHub workflow run metadata")
        runs = [
            run
            for run in response["workflow_runs"]
            if run.get("head_sha") == commit
            and run.get("head_branch") == "main"
            and run.get("event") in {"push", "workflow_dispatch"}
            and run.get("path") == ".github/workflows/" + workflow
        ]
        if not runs or not all(type(run.get("id")) is int for run in runs):
            raise ValueError(
                "Required CI is missing for the exact source commit: " + workflow
            )
        latest = max(runs, key=lambda run: run["id"])
        if latest.get("status") != "completed" or latest.get("conclusion") != "success":
            raise ValueError(
                "Required CI is not successful for the exact source commit: " + workflow
            )
        attempt = latest.get("run_attempt", 1)
        if type(attempt) is not int or not 1 <= attempt <= 100000:
            raise ValueError("Invalid GitHub workflow attempt")
        results.append(
            {
                "workflow": workflow,
                "run_id": latest["id"],
                "run_attempt": attempt,
            }
        )
    return {
        "checked": True,
        "repository": repository,
        "source_commit": commit,
        "runs": results,
    }


def require_unpublished(repository, tag, *, read=github_json):
    if (
        not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository)
        or not tag.startswith("v")
        or not VERSION.fullmatch(tag[1:])
    ):
        raise ValueError("Invalid unpublished prerelease identity")
    for endpoint in ("git/ref/tags/", "releases/tags/"):
        if read(f"repos/{repository}/{endpoint}{quote(tag, safe='')}") is not None:
            raise ValueError(
                "The tag or release already exists; it will not be replaced"
            )


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(root, output, tag, commit, ci=None):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid source commit")
    version, notes = release_identity(root, tag)
    if inspect(root):
        raise ValueError("Public-source review failed; run tools/check_public_tree.py")
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use an empty output directory for each candidate")
    output.mkdir(parents=True, exist_ok=True)
    archive = build_archive(root, output / f"inateck-wallbox-ha-{version}.zip")
    members, manifest = read_archive(archive)
    if manifest["version"] != version:
        raise ValueError("Built archive has the wrong version")
    (output / "RELEASE-NOTES.md").write_bytes(notes.read_bytes())
    metadata = {
        "schema": 1,
        "version": version,
        "tag": tag,
        "source_commit": commit,
        "controls_locked": True,
        "hardware_pending": list(PENDING_HARDWARE),
        "component": {
            "filename": archive.name,
            "sha256": sha256(archive),
            "files": len(members),
        },
    }
    (output / "release.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n"
    )
    evidence = ci or {"checked": False, "source_commit": commit, "runs": []}
    (output / "ci.json").write_text(
        json.dumps(evidence, indent=2, sort_keys=True) + "\n"
    )
    (output / "SHA256SUMS").write_text(
        "".join(f"{sha256(path)}  {path.name}\n" for path in sorted(output.iterdir()))
    )
    return metadata


def verify(root, output, tag, commit, *, ci=None):
    version, notes = release_identity(root, tag)
    names = {
        f"inateck-wallbox-ha-{version}.zip",
        "RELEASE-NOTES.md",
        "release.json",
        "ci.json",
    }
    if {path.name for path in output.iterdir()} != names | {"SHA256SUMS"}:
        raise ValueError("Unexpected or missing candidate asset")
    if any(path.is_symlink() or not path.is_file() for path in output.iterdir()):
        raise ValueError("Candidate assets must be regular files")
    expected = "".join(f"{sha256(output / name)}  {name}\n" for name in sorted(names))
    if (output / "SHA256SUMS").read_text() != expected:
        raise ValueError("Candidate checksum mismatch")
    with tempfile.TemporaryDirectory(prefix="inateck-release-verify-") as temporary:
        rebuilt = prepare(root, Path(temporary) / "candidate", tag, commit)
    metadata = json.loads((output / "release.json").read_text())
    if (
        metadata != rebuilt
        or (output / "RELEASE-NOTES.md").read_bytes() != notes.read_bytes()
    ):
        raise ValueError("Candidate does not match checked-out source")
    if (
        sha256(output / metadata["component"]["filename"])
        != metadata["component"]["sha256"]
    ):
        raise ValueError("Candidate archive does not match source")
    evidence = json.loads((output / "ci.json").read_text())
    if evidence.get("source_commit") != commit or ci is not None and evidence != ci:
        raise ValueError("Candidate has no matching successful CI evidence")
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--output", type=Path, default=Path("dist/prerelease"))
    parser.add_argument("--expect-commit")
    parser.add_argument("--check-ci", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--require-unpublished", action="store_true")
    parser.add_argument("--repository", default="zoid1988/ha-inateck-wallbox")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        commit = committed_source(root, args.expect_commit)
        release_identity(root, args.tag)
        evidence = check_ci(args.repository, commit) if args.check_ci else None
        if args.require_unpublished:
            if not args.check_ci:
                raise ValueError("Publishing preparation requires fresh CI checks")
            require_unpublished(args.repository, args.tag)
        if args.verify:
            metadata = verify(root, args.output, args.tag, commit, ci=evidence)
        else:
            prepare(root, args.output, args.tag, commit, evidence)
            metadata = verify(root, args.output, args.tag, commit, ci=evidence)
        committed_source(root, commit)
        print(
            f"Prerelease {metadata['tag']} verified: {metadata['component']['files']} component files; controls locked; hardware acceptance pending."
        )
    except (
        ValueError,
        OSError,
        KeyError,
        TypeError,
        subprocess.SubprocessError,
    ) as error:
        raise SystemExit("Prerelease preparation failed: " + str(error)) from None


if __name__ == "__main__":
    main()
