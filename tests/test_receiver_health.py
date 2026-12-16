"""Synthetic frozen flags, resets and observation gaps; no HA or real clock."""

import json
import random
import subprocess
import sys

import pytest

from inateck_wallbox import receiver_health as module
from inateck_wallbox.receiver_health import ReceiverObservation as Sample
from inateck_wallbox.receiver_health import assess_receiver


def test_constant_true_and_unchanged_counter_never_prove_liveness():
    report = assess_receiver([Sample(t, True, 100) for t in range(0, 301, 30)], end=300)
    assert report["seconds"] == {"confirmed": 0, "unconfirmed": 0, "unknown": 300}
    assert report["current"] == "unknown"
    assert report["progress_observations"] == 0


def test_confirmed_growth_then_frozen_reports_expire_without_a_false_refresh():
    samples = [Sample(0, True, 1), Sample(30, True, 2)]
    samples += [Sample(t, True, 2) for t in range(60, 211, 30)]
    report = assess_receiver(samples, end=210)
    assert report["seconds"] == {"confirmed": 90, "unconfirmed": 90, "unknown": 30}
    assert report["current"] == "unconfirmed"
    assert report["continuous_confirmed_tail_seconds"] == 0


def test_collector_gap_expires_coverage_and_needs_two_new_readings():
    report = assess_receiver(
        [
            Sample(0, True, 1),
            Sample(30, True, 2),
            Sample(300, True, 500),
            Sample(330, True, 501),
        ],
        end=360,
    )
    assert report["segments"] == [
        {"start": 0, "end": 30, "status": "unknown"},
        {"start": 30, "end": 120, "status": "confirmed"},
        {"start": 120, "end": 330, "status": "unknown"},
        {"start": 330, "end": 360, "status": "confirmed"},
    ]
    assert report["continuous_confirmed_tail_seconds"] == 30


def test_reboot_does_not_erase_outage_or_old_memory_minimum():
    samples = [Sample(0, True, 100, 1000, 40_000, 10_000), Sample(30, True, 101, 1030)]
    samples += [Sample(t, False) for t in range(60, 301, 30)]
    samples += [Sample(330, True, 0, 2, 80_000, 50_000), Sample(360, True, 1, 32)]
    report = assess_receiver(samples, end=390)
    assert report["seconds"] == {"confirmed": 60, "unconfirmed": 270, "unknown": 60}
    assert report["reset_observations"] == 1
    assert report["uptime_decreases"] == report["round_counter_decreases"] == 1
    assert report["resets"] == [
        {"at": 330, "uptime_decreased": True, "rounds_decreased": True}
    ]
    assert report["minimum_observed_internal_free_bytes"] == 40_000
    assert report["minimum_observed_internal_block_bytes"] == 10_000
    assert report["current"] == "confirmed"
    assert report["continuous_confirmed_tail_seconds"] == 30


@pytest.mark.parametrize("health,rounds", [(None, 2), (True, None), (False, 3)])
def test_invalid_or_negative_health_clears_previous_proof(health, rounds):
    result = assess_receiver(
        [
            Sample(0, True, 1),
            Sample(30, True, 2),
            Sample(40, health, rounds),
            Sample(50, True, 4),
        ],
        end=60,
    )
    assert result["current"] == "unknown"
    assert result["seconds"]["confirmed"] == 10


@pytest.mark.parametrize("uptime,rounds", [(1, 103), (1040, 1), (1, 1)])
def test_counter_or_uptime_decrease_invalidates_confirmation(uptime, rounds):
    result = assess_receiver(
        [
            Sample(0, True, 100, 1000),
            Sample(30, True, 101, 1030),
            Sample(40, True, rounds, uptime),
        ],
        end=40,
    )
    assert result["current"] == "unknown"
    assert result["reset_observations"] == 1
    assert result["continuous_confirmed_tail_seconds"] == 0


def test_no_input_is_unknown_not_healthy():
    result = assess_receiver([], end=60)
    assert result["seconds"] == {"confirmed": 0, "unconfirmed": 0, "unknown": 60}
    assert result["minimum_observed_internal_free_bytes"] is None
    assert result["current"] == "unknown"


def test_zero_counter_and_zero_memory_are_valid_observations():
    report = assess_receiver(
        [Sample(0, True, 0, 0, 0, 0), Sample(30, True, 1, 30, 10_000, 5_000)],
        end=60,
    )
    assert report["current"] == "confirmed"
    assert report["minimum_observed_internal_free_bytes"] == 0
    assert report["minimum_observed_internal_block_bytes"] == 0


def test_exact_proof_expiry_is_not_still_confirmed():
    report = assess_receiver(
        [
            Sample(0, True, 0),
            Sample(30, True, 1),
            Sample(60, True, 1),
            Sample(90, True, 1),
        ],
        end=120,
    )
    assert report["seconds"]["confirmed"] == 90
    assert report["current"] == "unconfirmed"


def test_exact_collector_timeout_requires_new_baseline():
    report = assess_receiver(
        [Sample(0, True, 1), Sample(30, True, 2), Sample(120, True, 3)],
        end=130,
    )
    assert report["current"] == "unknown"
    assert report["progress_observations"] == 1


def test_separately_delivered_reset_signals_are_observations_not_reboot_count():
    report = assess_receiver(
        [
            Sample(0, True, 10, 1000),
            Sample(30, True, 11, 1030),
            Sample(60, True, 0, 1030),
            Sample(61, True, 0, 1),
        ],
        end=70,
    )
    assert report["reset_observations"] == 2
    assert report["uptime_decreases"] == report["round_counter_decreases"] == 1
    assert report["current"] == "unknown"


def test_mixed_timeline_partitions_the_entire_window_without_overlap(monkeypatch):
    monkeypatch.setattr(module, "MAX_DETAILS", 10_000)
    rng = random.Random(30)
    samples = []
    at = 0
    for index in range(1000):
        at += rng.choice((1, 15, 30, 90, 150))
        samples.append(Sample(at, rng.choice((True, False, None)), index // 3, at))
    report = assess_receiver(samples, end=at + 500)
    assert sum(report["seconds"].values()) == at + 500
    assert report["segments"][0]["start"] == 0
    assert report["segments"][-1]["end"] == at + 500
    for before, after in zip(report["segments"], report["segments"][1:]):
        assert before["end"] == after["start"]
        assert before["status"] != after["status"]
    for state, seconds in report["seconds"].items():
        assert seconds == sum(
            s["end"] - s["start"] for s in report["segments"] if s["status"] == state
        )
    assert report["current"] == "unknown"


def test_delayed_first_observation_never_fills_prior_window_with_good_status():
    result = assess_receiver([Sample(100, True, 1), Sample(130, True, 2)], end=200)
    assert result["seconds"] == {"confirmed": 70, "unconfirmed": 0, "unknown": 130}


def test_endpoint_health_loss_is_current_even_with_no_duration_yet():
    result = assess_receiver(
        [Sample(0, True, 1), Sample(30, True, 2), Sample(60, False)], end=60
    )
    assert result["seconds"]["confirmed"] == 30
    assert result["current"] == "unconfirmed"
    assert result["continuous_confirmed_tail_seconds"] == 0


def test_periodic_fresh_growth_has_only_baseline_unknown_time():
    report = assess_receiver(
        [Sample(t, True, t // 30, t + 100) for t in range(0, 601, 30)], end=630
    )
    assert report["seconds"] == {"confirmed": 600, "unconfirmed": 0, "unknown": 30}
    assert report["continuous_confirmed_tail_seconds"] == 600
    assert sum(report["seconds"].values()) == 630


def test_detail_limits_preserve_full_duration_and_reset_counts():
    samples = [
        Sample(t, bool(t % 2), 1 if t % 2 else 0, 1 if t % 2 else 0)
        for t in range(1000)
    ]
    report = assess_receiver(samples, end=1000)
    assert len(report["segments"]) == len(report["resets"]) == module.MAX_DETAILS
    assert report["segments_truncated"] and report["resets_truncated"]
    assert report["reset_observations"] == 499
    assert report["segments_total"] == 1000
    assert report["seconds"] == {"confirmed": 0, "unconfirmed": 500, "unknown": 500}


@pytest.mark.parametrize(
    "sample",
    [
        {"at": -1},
        {"at": True},
        {"at": float("nan")},
        {"at": float("inf")},
        {"at": 2**10000},
        {"at": 0, "health": "on"},
        {"at": 0, "health": 1},
        {"at": 0, "rounds": True},
        {"at": 0, "rounds": 1.5},
        {"at": 0, "rounds": -1},
        {"at": 0, "uptime": float("nan")},
        {"at": 0, "uptime": -1},
        {"at": 0, "internal_free": "private-marker"},
        {"at": 0, "internal_block": -1},
    ],
)
def test_invalid_samples_fail_without_echoing_values(sample):
    with pytest.raises(ValueError) as error:
        Sample(**sample)
    assert "private-marker" not in str(error.value)


@pytest.mark.parametrize(
    "end,timeout",
    [(0, 90), (-1, 90), (True, 90), (60, 0), (60, -1), (60, float("nan"))],
)
def test_invalid_window_and_timeout(end, timeout):
    with pytest.raises(ValueError):
        assess_receiver([], end=end, timeout=timeout)


@pytest.mark.parametrize("times", [[30, 0], [30, 30], [0, 61]])
def test_input_order_and_bounds_are_not_silently_repaired(times):
    with pytest.raises(ValueError):
        assess_receiver([Sample(t) for t in times], end=60)


def test_sample_limit_rejects_partial_result_without_consuming_infinite_input(
    monkeypatch,
):
    monkeypatch.setattr(module, "MAX_SAMPLES", 3)
    consumed = []

    def samples():
        for t in range(100):
            consumed.append(t)
            yield Sample(t)

    with pytest.raises(ValueError, match="limit"):
        assess_receiver(samples(), end=100)
    assert consumed == [0, 1, 2, 3]


def test_cli_accepts_only_numeric_observations_and_emits_reduced_report(tmp_path):
    path = tmp_path / "observations.json"
    path.write_text(
        json.dumps(
            {
                "end": 60,
                "observations": [
                    {"at": 0, "health": True, "rounds": 1},
                    {"at": 30, "health": True, "rounds": 2},
                ],
            }
        )
    )
    args = [sys.executable, "-m", "inateck_wallbox.receiver_health", str(path)]
    result = subprocess.run(args, text=True, capture_output=True, check=True)
    assert json.loads(result.stdout)["seconds"]["confirmed"] == 30
    assert str(path) not in result.stdout
    path.write_text(
        json.dumps({"end": 60, "observations": [{"at": 0, "token": "private-marker"}]})
    )
    result = subprocess.run(args, text=True, capture_output=True)
    assert result.returncode == 2
    assert not result.stdout
    assert result.stderr == "Invalid receiver observation file.\n"


@pytest.mark.parametrize(
    "payload",
    [
        "[]",
        "{}",
        "null",
        "not json",
        '{"end":60,"observations":null}',
        '{"end":60,"observations":[null]}',
    ],
)
def test_cli_malformed_input_has_no_traceback_or_raw_content(tmp_path, payload):
    path = tmp_path / "input.json"
    path.write_text(payload)
    result = subprocess.run(
        [sys.executable, "-m", "inateck_wallbox.receiver_health", str(path)],
        text=True,
        capture_output=True,
    )
    assert result.returncode == 2
    assert not result.stdout
    assert result.stderr == "Invalid receiver observation file.\n"


def test_cli_bounds_file_read_before_decoding(tmp_path, monkeypatch, capsys):
    path = tmp_path / "oversized.json"
    path.write_bytes(b"x" * 33)
    monkeypatch.setattr(module, "MAX_INPUT_BYTES", 32)
    monkeypatch.setattr(sys, "argv", ["receiver_health", str(path)])
    with pytest.raises(SystemExit) as error:
        module.main()
    assert error.value.code == 2
    captured = capsys.readouterr()
    assert not captured.out
    assert captured.err == "Invalid receiver observation file.\n"
