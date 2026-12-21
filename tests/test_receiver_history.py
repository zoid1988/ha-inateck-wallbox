"""Synthetic compressed HA history; no account, HA server or real device."""

import copy
import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta, timezone

import pytest

from inateck_wallbox import receiver_history as module
from inateck_wallbox.receiver_history import HistoryEntities, assess_ha_history

START = datetime(2026, 1, 1, tzinfo=UTC)
HEALTH = "binary_sensor.receiver_roundtrip"
ROUNDS = "sensor.receiver_rounds"
UPTIME = "sensor.receiver_uptime"
FREE = "sensor.receiver_internal_free"
BLOCK = "sensor.receiver_internal_block"
MAPPING = HistoryEntities(HEALTH, ROUNDS, UPTIME, FREE, BLOCK)


def stamp(seconds):
    return (START + timedelta(seconds=seconds)).isoformat()


def series(entity, values):
    rows = [{"last_changed": stamp(at), "state": value} for at, value in values]
    if rows:
        rows[0]["entity_id"] = entity
    return rows


def assess(history, end=120, entities=MAPPING, **options):
    return assess_ha_history(
        history, entities=entities, start=stamp(0), end=stamp(end), **options
    )


def healthy_history():
    return [
        series(HEALTH, [(-30, "on")]),
        series(ROUNDS, [(-30, "10"), (30, "11"), (60, "12"), (90, "13")]),
        series(
            UPTIME,
            [(-30, "970"), (0, "1000"), (30, "1030"), (60, "1060"), (90, "1090")],
        ),
        series(FREE, [(-30, "40000"), (60, "39000")]),
        series(BLOCK, [(-30, "10000")]),
    ]


def test_minimal_response_context_and_counter_growth():
    report = assess(healthy_history())
    assert report["seconds"] == {"confirmed": 90, "unconfirmed": 0, "unknown": 30}
    assert report["current"] == "confirmed"
    assert report["progress_observations"] == 3
    assert report["minimum_observed_internal_free_bytes"] == 39000
    assert report["minimum_observed_internal_block_bytes"] == 10000
    assert report["missing_history_roles"] == []
    assert report["source_kind"] == "reconstructed_ha_state_history"


def test_source_order_and_equal_time_updates_are_atomic():
    history = healthy_history()
    history[0] += [
        {"last_changed": stamp(60), "state": "off"},
        {"last_changed": stamp(90), "state": "on"},
    ]
    history[1][-2]["state"] = "0"
    history[1][-1]["state"] = "1"
    history[2][-2]["state"] = "2"
    history[2][-1]["state"] = "32"
    result = assess(history)
    assert assess(list(reversed(history))) == result
    assert result["reset_observations"] == 1
    assert result["seconds"]["unconfirmed"] == 30
    assert result["current"] == "unknown"


def test_large_gap_gets_no_invented_ticks_or_cached_confirmation():
    report = assess(
        [
            series(HEALTH, [(0, "on")]),
            series(ROUNDS, [(0, "1"), (30, "2"), (300, "100"), (330, "101")]),
        ],
        end=360,
        entities=HistoryEntities(HEALTH, ROUNDS),
    )
    assert report["observations"] == 4
    assert report["segments"] == [
        {"start": 0, "end": 30, "status": "unknown"},
        {"start": 30, "end": 120, "status": "confirmed"},
        {"start": 120, "end": 330, "status": "unknown"},
        {"start": 330, "end": 360, "status": "confirmed"},
    ]


def test_constant_true_and_unchanged_counter_never_prove_progress():
    report = assess([series(HEALTH, [(0, "on")]), series(ROUNDS, [(0, "42")])], end=300)
    assert report["seconds"]["unknown"] == 300
    assert report["confirmed_percent"] == 0


def test_missing_sources_and_future_only_sources_stay_unknown():
    report = assess(
        [series(ROUNDS, [(0, "10"), (30, "11")]), series(HEALTH, [(180, "on")])]
    )
    assert "health" in report["missing_history_roles"]
    assert report["seconds"]["unknown"] == 120
    assert assess([])["seconds"]["unknown"] == 120


def test_unavailable_transition_is_carried_until_real_recovery():
    report = assess(
        [
            series(HEALTH, [(0, "on"), (60, "unavailable"), (90, "on")]),
            series(ROUNDS, [(0, "10"), (30, "11"), (60, "unknown"), (90, "12")]),
        ]
    )
    assert report["seconds"] == {"confirmed": 30, "unconfirmed": 0, "unknown": 90}
    assert report["current"] == "unknown"


@pytest.mark.parametrize("restored", [True, "true", None, 1])
def test_restored_or_malformed_restoration_marker_cannot_seed_proof(restored):
    history = [series(HEALTH, [(0, "on")]), series(ROUNDS, [(0, "10"), (30, "11")])]
    history[0][0]["attributes"] = {"restored": restored}
    assert assess(history)["confirmed_percent"] == 0


def test_last_updated_owns_event_time_and_timezone_offsets_match():
    history = healthy_history()
    history[1][1]["last_updated"] = stamp(45)
    report = assess(history)
    assert report["segments"][0]["end"] == 45
    shifted = copy.deepcopy(history)
    for rows in shifted:
        for row in rows:
            for key in ("last_changed", "last_updated"):
                if key in row:
                    row[key] = (
                        datetime.fromisoformat(row[key])
                        .astimezone(timezone(timedelta(hours=1)))
                        .isoformat()
                    )
    assert assess(shifted) == report


@pytest.mark.parametrize(
    "value",
    ["11.5", "NaN", "Infinity", "-1", "9007199254740993", "bad", "1_1", " 11", "١١"],
)
def test_fractional_nonfinite_or_inexact_counters_are_unknown(value):
    history = [series(HEALTH, [(0, "on")]), series(ROUNDS, [(0, "10"), (30, value)])]
    result = assess(history)
    assert result["progress_observations"] == 0
    assert result["current"] == "unknown"


def test_integral_decimal_values_are_accepted_without_float_rounding():
    history = [
        series(HEALTH, [(0, "on")]),
        series(ROUNDS, [(0, "10.0"), (30, "1.1e1")]),
    ]
    assert assess(history)["progress_observations"] == 1


def test_outside_window_progress_is_not_credited():
    history = [
        series(HEALTH, [(-30, "on")]),
        series(ROUNDS, [(-60, "1"), (-30, "2"), (121, "3")]),
    ]
    assert assess(history)["progress_observations"] == 0


def test_z_timestamps_and_explicit_offsets_have_the_same_result():
    history = healthy_history()
    expected = assess(history)
    for rows in history:
        for row in rows:
            row["last_changed"] = row["last_changed"].replace("+00:00", "Z")
    assert assess(history) == expected


def test_updated_before_changed_is_not_silently_retimed():
    history = healthy_history()
    history[1][1]["last_updated"] = stamp(29)
    with pytest.raises(ValueError):
        assess(history)


@pytest.mark.parametrize(
    "damage",
    [
        "mixed",
        "unordered",
        "duplicate_time",
        "duplicate_series",
        "naive",
        "state_type",
        "attributes_type",
    ],
)
def test_ambiguous_or_malformed_selected_history_is_rejected(damage):
    history = healthy_history()
    if damage == "mixed":
        history[1][1]["entity_id"] = HEALTH
    elif damage == "unordered":
        history[1][1], history[1][2] = history[1][2], history[1][1]
    elif damage == "duplicate_time":
        history[1][1]["last_changed"] = history[1][0]["last_changed"]
    elif damage == "duplicate_series":
        history.append(copy.deepcopy(history[0]))
    elif damage == "naive":
        history[1][1]["last_changed"] = "2026-01-01T00:00:30"
    elif damage == "state_type":
        history[1][1]["state"] = True
    else:
        history[1][1]["attributes"] = "not attributes"
    with pytest.raises((ValueError, TypeError)):
        assess(history)


def test_role_and_input_limits_fail_instead_of_truncating(monkeypatch):
    with pytest.raises(ValueError):
        HistoryEntities(HEALTH, HEALTH)
    with pytest.raises(ValueError):
        HistoryEntities("not an entity", ROUNDS)
    monkeypatch.setattr(module, "MAX_HISTORY_ROWS", 3)
    with pytest.raises(ValueError):
        assess(healthy_history())
    monkeypatch.setattr(module, "MAX_HISTORY_ROWS", 100000)
    monkeypatch.setattr(module, "MAX_SAMPLES", 2)
    with pytest.raises(ValueError):
        assess(healthy_history())


def test_report_never_copies_source_identity_timestamps_or_attributes():
    history = healthy_history()
    history[0][0]["attributes"] = {"private_marker": "PRIVATE-DO-NOT-EXPORT"}
    encoded = json.dumps(assess(history))
    for marker in (HEALTH, ROUNDS, UPTIME, "PRIVATE-DO-NOT-EXPORT", "2026-01-01"):
        assert marker not in encoded


def test_cli_valid_and_invalid_files_do_not_expose_input(tmp_path):
    path = tmp_path / "private-history.json"
    args = [
        sys.executable,
        "-m",
        "inateck_wallbox.receiver_history",
        str(path),
        "--start",
        stamp(0),
        "--end",
        stamp(120),
        "--health",
        HEALTH,
        "--rounds",
        ROUNDS,
    ]
    path.write_text(json.dumps(healthy_history()))
    result = subprocess.run(
        args, check=False, capture_output=True, text=True, timeout=10
    )
    assert result.returncode == 0
    assert json.loads(result.stdout)["progress_observations"] == 3
    path.write_text('{"private":"PRIVATE-DO-NOT-EXPORT"}')
    result = subprocess.run(
        args, check=False, capture_output=True, text=True, timeout=10
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == "Invalid HA receiver history file.\n"
    assert str(path) not in result.stderr


def test_cli_file_limit_is_bounded(tmp_path, monkeypatch, capsys):
    path = tmp_path / "large.json"
    path.write_bytes(b"[]" + b" " * 100)
    monkeypatch.setattr(module, "MAX_INPUT_BYTES", 10)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "receiver_history",
            str(path),
            "--start",
            stamp(0),
            "--end",
            stamp(120),
            "--health",
            HEALTH,
            "--rounds",
            ROUNDS,
        ],
    )
    with pytest.raises(SystemExit) as exit_info:
        module.main()
    assert exit_info.value.code == 2
    assert capsys.readouterr().err == "Invalid HA receiver history file.\n"
