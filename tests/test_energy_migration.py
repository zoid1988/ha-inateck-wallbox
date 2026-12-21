"""Synthetic checkpoint conversion and actual portable receiver restore semantics."""

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from inateck_wallbox import energy_migration as module
from inateck_wallbox.energy_migration import prepare_energy_checkpoint

MAGIC = module.MAGIC
UNCERTAIN = 1 << 63


def words(total=1200, raw=500, duration=600, flags=2):
    return [f"{v:016x}" for v in (MAGIC, total, raw, duration, flags)]


@pytest.fixture(scope="module")
def native(tmp_path_factory):
    compiler = os.environ.get("CXX") or shutil.which("c++")
    assert compiler, "A C++17 compiler is required"
    root = Path(__file__).resolve().parents[1]
    binary = tmp_path_factory.mktemp("energy-migration") / "verify"
    subprocess.run(
        [
            compiler,
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O1",
            "-I",
            str(root / "components/inateck_wallbox_receiver"),
            str(root / "tests/native/energy_migration.cpp"),
            "-o",
            str(binary),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return binary


def replay(native, candidate, updates=()):
    source = " ".join(str(int(v, 16)) for v in candidate["words"])
    source += f" {candidate['history_incomplete']} {candidate['reserved']}\n"
    source += "".join(" ".join(map(str, update)) + "\n" for update in updates)
    result = subprocess.run(
        [str(native)],
        input=source,
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    return [list(map(int, row.split())) for row in result.stdout.splitlines()]


def test_exact_words_and_quality_flags_are_preserved():
    source = words(flags=UNCERTAIN | 17)
    before = source.copy()
    result = prepare_energy_checkpoint(source)
    assert result["words"] == before
    assert source == before
    assert result["history_incomplete"] == 1
    assert result["reserved"] == 0
    assert result["purpose"] == "logical_checkpoint_review_only"


def test_uppercase_words_are_canonicalized_without_changing_values():
    source = words(total=(1 << 53) + 1)
    assert prepare_energy_checkpoint([v.upper() for v in source])["words"] == source


@pytest.mark.parametrize("total", [0, (1 << 53) + 1, (1 << 63) + 12345, (1 << 64) - 1])
def test_large_totals_survive_json_and_actual_receiver_restore(native, total):
    result = json.loads(json.dumps(prepare_energy_checkpoint(words(total=total))))
    (restored,) = replay(native, result)
    assert restored == [MAGIC, total, 500, 600, 2, 1, 0]


def test_first_matching_counter_does_not_add_old_session_again(native):
    restored, same, progress = replay(
        native,
        prepare_energy_checkpoint(words()),
        [(500, 600, 1000, 4), (510, 610, 11000, 4)],
    )
    assert restored[1] == 1200
    assert same[0] == 4 and same[2] == 1200
    assert progress[0] == 2 and progress[2] == 1210
    assert progress[-1] == 1


def test_uncertain_forward_jump_is_not_promoted_to_trusted(native):
    result = prepare_energy_checkpoint(words(flags=UNCERTAIN | 2))
    restored, held, reset, progress = replay(
        native, result, [(510, 610, 1000, 4), (0, 0, 2000, 0), (10, 10, 12000, 4)]
    )
    assert restored[4] == UNCERTAIN | 2
    assert held[0] == 7 and held[2] == 1200
    assert held[5] == UNCERTAIN | 2
    assert reset[0] == 3 and reset[2] == 1200 and reset[5] == 3
    assert progress[0] == 2 and progress[2] == 1210
    assert all(row[-1] == 1 for row in (held, reset, progress))


def test_nonzero_new_epoch_waits_for_confirming_second_observation(native):
    restored, pending, confirmed = replay(
        native,
        prepare_energy_checkpoint(words()),
        [(40, 30, 1000, 4), (41, 33, 4000, 4)],
    )
    assert pending[0] == 6 and pending[2] == restored[1] == 1200
    assert confirmed[0] == 3 and confirmed[2] == 1241
    assert confirmed[5] == 3 and confirmed[-1] == 1


def test_total_overflow_cannot_wrap_during_fresh_progress(native):
    _, held = replay(
        native,
        prepare_energy_checkpoint(words(total=(1 << 64) - 1)),
        [(501, 601, 1000, 4)],
    )
    assert held[0] == 0 and held[2] == (1 << 64) - 1


@pytest.mark.parametrize(
    "source",
    [
        None,
        [],
        ["0"],
        [0] * 5,
        [True] * 5,
        words() + ["0" * 16],
        ["0" * 16] * 5,
        ["f" * 17] * 5,
        ["g" * 16] * 5,
    ],
)
def test_unsupported_or_malformed_records_are_rejected(source):
    with pytest.raises(ValueError):
        prepare_energy_checkpoint(source)


@pytest.mark.parametrize("index", [2, 3])
def test_raw_counter_width_is_validated(index):
    source = words()
    source[index] = "0000000100000000"
    with pytest.raises(ValueError):
        prepare_energy_checkpoint(source)


def run_cli(path, *extra):
    return subprocess.run(
        [sys.executable, "-m", "inateck_wallbox.energy_migration", str(path), *extra],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )


def test_cli_creates_private_candidate_without_overwriting_source_or_output(tmp_path):
    source, output = tmp_path / "source.json", tmp_path / "candidate.json"
    source.write_text(json.dumps({"schema_version": 1, "legacy_words": words()}))
    original = source.read_bytes()
    result = run_cli(source, "--output", str(output))
    assert result.returncode == 0 and result.stdout == ""
    assert json.loads(output.read_text())["history_incomplete"] == 1
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    candidate = output.read_bytes()
    assert run_cli(source, "--output", str(output)).returncode == 2
    assert output.read_bytes() == candidate
    assert run_cli(source, "--output", str(source)).returncode == 2
    assert source.read_bytes() == original


@pytest.mark.parametrize(
    "data",
    [
        [],
        {"schema_version": True, "legacy_words": words()},
        {"schema_version": 2, "legacy_words": words()},
        {"schema_version": 1, "legacy_words": words(), "private": "PRIVATE-INPUT"},
    ],
)
def test_cli_errors_do_not_echo_private_input_or_paths(tmp_path, data):
    source = tmp_path / "private.json"
    source.write_text(json.dumps(data))
    result = run_cli(source)
    assert result.returncode == 2 and result.stdout == ""
    assert result.stderr == "Invalid checkpoint input or unavailable new output file.\n"
    assert "PRIVATE-INPUT" not in result.stderr and str(source) not in result.stderr


def test_cli_rejects_duplicate_fields_instead_of_selecting_one(tmp_path):
    source = tmp_path / "duplicate.json"
    source.write_text(
        '{"schema_version":2,"schema_version":1,"legacy_words":'
        + json.dumps(words())
        + "}"
    )
    result = run_cli(source)
    assert result.returncode == 2 and result.stdout == ""
    assert result.stderr == "Invalid checkpoint input or unavailable new output file.\n"


def test_cli_bounds_file_read_before_decoding(tmp_path, monkeypatch, capsys):
    source = tmp_path / "large.json"
    source.write_bytes(b" " * 100)
    monkeypatch.setattr(module, "MAX_INPUT_BYTES", 10)
    monkeypatch.setattr(sys, "argv", ["energy_migration", str(source)])
    with pytest.raises(SystemExit) as result:
        module.main()
    assert result.value.code == 2
    assert (
        capsys.readouterr().err
        == "Invalid checkpoint input or unavailable new output file.\n"
    )
