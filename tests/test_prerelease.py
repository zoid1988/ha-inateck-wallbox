"""Prerelease source/artifact identity and exact-commit CI gates; no network."""

import importlib.util
import json
from pathlib import Path
from urllib.error import HTTPError

import pytest

COMMIT = "a" * 40
TAG = "v0.1.0-beta.1"


@pytest.fixture
def tool(monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root / "tools"))
    spec = importlib.util.spec_from_file_location(
        "prerelease_tool", root / "tools/prepare_prerelease.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def source(tmp_path):
    root = tmp_path / "source"
    files = {
        "custom_components/inateck_wallbox/manifest.json": json.dumps(
            {"domain": "inateck_wallbox", "version": TAG[1:]}
        ),
        "custom_components/inateck_wallbox/__init__.py": "# Synthetic component, never executed.\n",
        "custom_components/inateck_wallbox/control.py": "HARDWARE_ACCEPTED = False\n",
        "components/inateck_wallbox_receiver/receiver.h": "static constexpr bool HARDWARE_CONTROL_ACCEPTED = false;\n",
        "src/inateck_wallbox/__init__.py": '__version__ = "0.1.0b1"\n',
        "pyproject.toml": '[project]\nversion = "0.1.0b1"\n',
        "docs/releases/0.1.0-beta.1.md": "# 0.1.0-beta.1\nSynthetic release notes.\n",
    }
    for name, value in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(value)
    return root


def run(workflow, **updates):
    return {
        "id": 100,
        "head_sha": COMMIT,
        "head_branch": "main",
        "event": "push",
        "path": ".github/workflows/" + workflow,
        "status": "completed",
        "conclusion": "success",
        "run_attempt": 1,
        **updates,
    }


def test_candidate_rebuild_is_deterministic_and_matches_actual_archive(
    tool, source, tmp_path
):
    first, second = tmp_path / "first", tmp_path / "second"
    metadata = tool.prepare(source, first, TAG, COMMIT)
    tool.prepare(source, second, TAG, COMMIT)
    assert {p.name: p.read_bytes() for p in first.iterdir()} == {
        p.name: p.read_bytes() for p in second.iterdir()
    }
    assert tool.verify(source, first, TAG, COMMIT) == metadata
    assert (
        metadata["controls_locked"] is True and len(metadata["hardware_pending"]) == 3
    )
    members, manifest = tool.read_archive(first / metadata["component"]["filename"])
    assert manifest["version"] == TAG[1:] and len(members) == 3
    assert {p.name for p in first.iterdir()} == {
        metadata["component"]["filename"],
        "release.json",
        "ci.json",
        "RELEASE-NOTES.md",
        "SHA256SUMS",
    }


@pytest.mark.parametrize(
    "tag",
    [
        "v1.0.0",
        "v0.1.0-alpha.18",
        "0.1.0-beta.1",
        "v0.1.0-beta.01",
        "v0.1.0-beta.1;echo",
        "v0.1.0-beta.1/other",
    ],
)
def test_invalid_or_stable_tag_cannot_build(tool, source, tmp_path, tag):
    output = tmp_path / "output"
    with pytest.raises(ValueError):
        tool.prepare(source, output, tag, COMMIT)
    assert not output.exists()


@pytest.mark.parametrize(
    "name,value",
    [
        ("pyproject.toml", '[project]\nversion="0.1.0a17"\n'),
        ("custom_components/inateck_wallbox/control.py", "HARDWARE_ACCEPTED = True\n"),
        (
            "components/inateck_wallbox_receiver/receiver.h",
            "static constexpr bool HARDWARE_CONTROL_ACCEPTED = true;\n",
        ),
    ],
)
def test_mismatched_version_or_unlocked_controls_fail_before_packaging(
    tool, source, tmp_path, name, value
):
    (source / name).write_text(value)
    with pytest.raises(ValueError):
        tool.prepare(source, tmp_path / "output", TAG, COMMIT)
    assert not (tmp_path / "output").exists()


def test_modified_assets_and_nonempty_output_are_rejected(tool, source, tmp_path):
    output = tmp_path / "output"
    metadata = tool.prepare(source, output, TAG, COMMIT)
    (output / metadata["component"]["filename"]).write_bytes(
        b"synthetic-altered-archive"
    )
    with pytest.raises(ValueError, match="checksum"):
        tool.verify(source, output, TAG, COMMIT)
    with pytest.raises(ValueError, match="empty output"):
        tool.prepare(source, output, TAG, COMMIT)


def test_rehashed_forged_notes_still_fail_source_comparison(tool, source, tmp_path):
    output = tmp_path / "output"
    tool.prepare(source, output, TAG, COMMIT)
    (output / "RELEASE-NOTES.md").write_text("synthetic-altered-notes")
    (output / "SHA256SUMS").write_text(
        "".join(
            f"{tool.sha256(path)}  {path.name}\n"
            for path in sorted(output.iterdir())
            if path.name != "SHA256SUMS"
        )
    )
    with pytest.raises(ValueError, match="checked-out source"):
        tool.verify(source, output, TAG, COMMIT)


def test_release_notes_remain_portable_outside_repository(tool, source, tmp_path):
    (source / "docs/releases/0.1.0-beta.1.md").write_text(
        "# 0.1.0-beta.1\n[Install](../guide.md)\n"
    )
    with pytest.raises(ValueError, match="absolute links"):
        tool.prepare(source, tmp_path / "download", TAG, COMMIT)
    assert not (tmp_path / "download").exists()


def test_all_required_ci_runs_are_bound_to_source_and_reduced(tool):
    evidence = tool.check_ci(
        "synthetic/project",
        COMMIT,
        read=lambda path: {
            "workflow_runs": [
                run(
                    path.split("/workflows/")[1].split("/")[0],
                    secret="synthetic-private",
                )
            ]
        },
    )
    assert evidence["checked"] is True
    assert {item["workflow"] for item in evidence["runs"]} == set(
        tool.REQUIRED_WORKFLOWS
    )
    assert "synthetic-private" not in json.dumps(evidence)


@pytest.mark.parametrize(
    "updates",
    [
        {"head_sha": "b" * 40},
        {"head_branch": "other"},
        {"event": "pull_request"},
        {"path": ".github/workflows/unrelated.yml"},
        {"status": "in_progress", "conclusion": None},
        {"conclusion": "failure"},
        {"conclusion": "cancelled"},
        {"conclusion": "skipped"},
    ],
)
def test_missing_foreign_pending_or_failed_ci_cannot_qualify(tool, updates):
    with pytest.raises(ValueError):
        tool.check_ci(
            "synthetic/project",
            COMMIT,
            read=lambda _: {"workflow_runs": [run("test.yml", **updates)]},
        )


def test_newer_failure_is_not_hidden_by_older_success(tool):
    with pytest.raises(ValueError, match="not successful"):
        tool.check_ci(
            "synthetic/project",
            COMMIT,
            read=lambda _: {
                "workflow_runs": [
                    run("test.yml"),
                    run("test.yml", id=101, conclusion="failure"),
                ]
            },
        )


def test_unexpected_api_fields_cannot_enter_ci_evidence(tool):
    with pytest.raises(ValueError, match="workflow attempt"):
        tool.check_ci(
            "synthetic/project",
            COMMIT,
            read=lambda _: {
                "workflow_runs": [run("test.yml", run_attempt="synthetic-private")]
            },
        )


def test_offline_candidate_cannot_be_passed_off_as_ci_checked(tool, source, tmp_path):
    output = tmp_path / "output"
    tool.prepare(source, output, TAG, COMMIT)
    evidence = tool.check_ci(
        "synthetic/project",
        COMMIT,
        read=lambda path: {
            "workflow_runs": [run(path.split("/workflows/")[1].split("/")[0])]
        },
    )
    with pytest.raises(ValueError, match="CI evidence"):
        tool.verify(source, output, TAG, COMMIT, ci=evidence)


def test_existing_tag_and_api_errors_are_not_treated_as_absence(tool, monkeypatch):
    tool.require_unpublished("synthetic/project", TAG, read=lambda _: None)
    with pytest.raises(ValueError, match="already exists"):
        tool.require_unpublished("synthetic/project", TAG, read=lambda _: {})
    monkeypatch.setenv("GH_TOKEN", "synthetic-private-token")

    def forbidden(*args, **kwargs):
        raise HTTPError(
            "https://api.github.com/synthetic",
            403,
            "synthetic-private-response",
            {},
            None,
        )

    monkeypatch.setattr(tool, "urlopen", forbidden)
    with pytest.raises(ValueError, match="metadata request failed") as error:
        tool.require_unpublished("synthetic/project", TAG)
    assert "synthetic-private" not in str(error.value)


def test_dirty_or_wrong_checkout_cannot_be_attested(tool, monkeypatch, tmp_path):
    monkeypatch.setattr(
        tool.subprocess,
        "check_output",
        lambda args, **kwargs: COMMIT if "rev-parse" in args else b" M synthetic.py\n",
    )
    with pytest.raises(ValueError, match="Commit the complete"):
        tool.committed_source(tmp_path)
    with pytest.raises(ValueError, match="expected source commit"):
        tool.committed_source(tmp_path, "b" * 40)
