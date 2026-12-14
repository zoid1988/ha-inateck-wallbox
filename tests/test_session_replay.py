"""Synthetic encrypted session replay through real parsers and native counter.

Only the counter and documented C300 gate are exercised, not the ESPHome runtime,
BLE/cloud transport, flash durability, HA services or physical charging effects.
"""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from inateck_wallbox.codec import ProtocolError, decode_packet, encode_packet
from inateck_wallbox.diagnostics import parse_diagnostics
from inateck_wallbox.measurements import charge_measurements


@pytest.fixture(scope="module")
def native_replay(tmp_path_factory):
    root = Path(__file__).resolve().parents[1]
    binary = tmp_path_factory.mktemp("native-replay") / "replay"
    compiler = os.environ.get("CXX") or shutil.which("c++")
    assert compiler, "The session replay requires a C++17 compiler"
    subprocess.run([compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O1",
                    "-I", str(root / "include"), str(root / "tests/native/replay.cpp"),
                    "-o", str(binary)], check=True, capture_output=True, text=True)
    return binary


@pytest.fixture(params=[14, 22], ids=["short-layout", "long-layout"])
def frames(keys, request):
    layout = request.param

    def frame(payload, command=0x56):
        return encode_packet(command, payload, sequence=224, nonce=123, keys=keys)

    def work(code):
        return frame(b"\xc3\x00" + bytes([code]))

    def measurement(wh, seconds, state=4, power=1800):
        value = bytes([state | (0x80 if layout == 22 else 0)])
        value += seconds.to_bytes(3, "big") + power.to_bytes(2, "big")
        fields = [2300, 1000] if layout == 14 else [2300, 2310, 2290, 1000, 123, 456]
        value += b"".join(v.to_bytes(2, "big") for v in fields) + wh.to_bytes(4, "big")
        return frame(b"\xc3\x02" + bytes([len(value)]) + value)

    return frame, work, measurement


def replay(binary, keys, events):
    """Only complete, verified C300/C302 packets reach the native adapter."""
    commands, ignored = [], []
    for now, frame in events:
        if frame == "restore":
            commands.append("R")
            continue
        if frame == "quality":
            commands.append("Q")
            continue
        try:
            packet = decode_packet(frame, keys)
            parsed = parse_diagnostics(packet)
        except ProtocolError:
            ignored.append(now)
            continue
        relevant = False
        for tag in parsed["tags"]:
            if tag["tag_id"] == 0xC300:
                commands.append(f"W {now} {tag['work_state_code']}")
                relevant = True
            elif tag["tag_id"] == 0xC302:
                value = charge_measurements(tag["value"])
                wh = round(value["session_energy_kwh"] * 1000)
                commands.append(f"M {now} {value['prefix_byte'] & 127} {wh} {value['duration_s']}")
                relevant = True
        if not relevant:
            ignored.append(now)
    process = subprocess.run([str(binary)], input="\n".join(commands) + "\n",
                             check=True, capture_output=True, text=True)
    rows = []
    for line in process.stdout.splitlines():
        action, code, total, raw, duration, epochs = line.split()
        rows.append({"action": action, "code": int(code), "total": int(total), "raw": int(raw),
                     "duration": int(duration), "epochs": int(epochs)})
    assert len(rows) == len(commands)
    return rows, ignored


def test_pause_new_session_power_reset_and_saved_restore(native_replay, keys, frames):
    _, work, m = frames
    rows, ignored = replay(native_replay, keys, [
        (1000, work(0)), (1001, m(0, 0, state=0, power=0)),
        (2000, work(4)), (61000, m(30, 60)), (62000, m(30, 60)),
        (65000, work(5)), (65001, m(30, 60, state=5, power=0)),
        (75000, work(4)), (76000, m(0, 1)),
        (77000, m(30, 60)),  # Delayed old session; must not count twice.
        (136000, m(30, 61)),
        (143000, work(0)), (143001, m(30, 61, state=0, power=0)),
        (144000, m(0, 0, state=0, power=0)),  # Observed wallbox reset.
        (145000, work(4)), (206000, m(40, 60, power=2400)),
        (0, "restore"), (2000, m(45, 70, power=2400)),
    ])
    measurements = [r for r in rows if r["action"] == "M"]
    assert [r["total"] for r in measurements] == [0, 30, 30, 30, 30, 30, 60, 60, 60, 100, 105]
    assert measurements[5]["code"] == 0  # Old high-duration sample rejected.
    assert measurements[-1]["epochs"] == 2
    assert not ignored


def test_nonzero_reset_needs_consistent_confirmation(native_replay, keys, frames):
    _, work, m = frames
    rows, _ = replay(native_replay, keys, [
        (1000, work(4)), (1001, m(0, 0)), (71000, m(45, 70)),
        (0, "restore"), (1000, m(2, 4)), (5000, m(4, 8)),
        (5100, m(45, 70)), (9000, m(6, 12)),
    ])
    measurements = [r for r in rows if r["action"] == "M"]
    assert [r["total"] for r in measurements] == [0, 45, 45, 49, 49, 51]
    assert measurements[2]["code"] == 6
    assert measurements[3]["code"] == 3
    assert measurements[4]["code"] == 0


def test_ack_control_register_bad_crc_and_stale_status_cannot_reset_total(native_replay, keys, frames):
    frame, work, m = frames
    broken = bytearray(m(0, 0))
    broken[4] ^= 1  # CRC change, while retaining a syntactically complete frame.
    rows, ignored = replay(native_replay, keys, [
        (1000, work(4)), (1001, m(0, 0)), (61000, m(30, 60)),
        (62000, frame(b"\x00", command=0x51)),  # SET ACK is not state/energy.
        (62001, frame(b"\xc2\x0f\x00")),  # Nor is C20F a C300 work state.
        (62002, bytes(broken)),
        (62003, m(0, 0, state=0, power=0)),  # Conflicts with fresh C300=charging.
        (63000, m(30, 60)), (71000, m(35, 70)),
    ])
    measurements = [r for r in rows if r["action"] == "M"]
    assert ignored == [62000, 62001, 62002]
    assert measurements[2]["code"] == -1
    assert [r["total"] for r in measurements] == [0, 30, 30, 30, 35]
    assert measurements[-1]["epochs"] == 0


def test_first_observation_never_backfills_unobserved_energy(native_replay, keys, frames):
    _, work, m = frames
    rows, _ = replay(native_replay, keys, [
        (1000, work(4)), (1001, m(100, 200)),
        (61001, m(130, 260)), (62001, m(130, 260)),
    ])
    assert [r["total"] for r in rows if r["action"] == "M"] == [0, 30, 30]


def test_counter_survives_uint32_millisecond_rollover(native_replay, keys, frames):
    _, work, m = frames
    before_wrap = 2**32 - 30000
    rows, _ = replay(native_replay, keys, [
        (before_wrap, work(4)), (before_wrap, m(0, 0)),
        (30000, m(30, 60)), (61000, m(45, 91)),
    ])
    assert [r["total"] for r in rows if r["action"] == "M"] == [0, 30, 45]


def test_stopped_summary_jump_is_not_added_as_new_energy(native_replay, keys, frames):
    """Generated phases, not a customer's recording or a vendor counter claim."""
    _, work, m = frames
    rows, _ = replay(native_replay, keys, [
        (1000, work(0)), (1001, m(0, 0, state=0, power=0)),
        (2000, work(4)), (1802000, m(1200, 1800)),
        (1803000, work(5)), (1803001, m(1200, 1800, state=5, power=0)),
        (1810000, work(4)), (1811000, m(0, 0)),
        (2411000, m(400, 600)),
        (2421000, m(2, 3)), (2425000, m(5, 7)),  # Unhinted lower phase.
        (2568000, m(100, 150)),
        (2571000, work(5)), (2571001, m(500, 153, state=5, power=0)),
        (2591001, m(500, 153, state=5, power=0)),
        (0, "quality"), (0, "restore"), (1000, "quality"),
        (1001, m(500, 153, state=5, power=0)),
        # Waiting does not make the same old jump valid.
        (3601001, m(600, 1000)),
        # A clearly observed new epoch resumes only measured progress.
        (3602000, work(0)), (3602001, m(0, 0, state=0, power=0)),
        (3603000, work(4)), (3623000, m(10, 20)), (0, "quality"),
    ])
    measurements = [r for r in rows if r["action"] == "M"]
    assert measurements[8]["total"] == 1700
    assert measurements[8]["code"] == 7
    assert all(r["total"] == 1700 for r in measurements[8:12])
    quality = [r for r in rows if r["action"] == "Q"]
    assert [r["code"] for r in quality] == [7, 7, 4]
    assert measurements[-1]["total"] == 1710


@pytest.mark.parametrize("acknowledged_reset", [False, True])
def test_implausible_jump_during_charge_stays_blocked(native_replay, keys, frames, acknowledged_reset):
    _, work, m = frames
    events = [
        (1000, work(4)), (1001, m(0, 0)), (61000, m(40, 60)),
        (62000, m(400, 61)), (0, "quality"),
        (3601000, m(450, 3660)), (0, "quality"),
    ]
    if acknowledged_reset:
        events += [(3602000, work(5)), (3603000, work(4)),
                   (3604000, m(2, 3)), (3624000, m(15, 23))]
    else:
        events += [(3604000, m(2, 3)), (3608000, m(5, 7)), (3624000, m(15, 23))]
    events.append((0, "quality"))
    rows, _ = replay(native_replay, keys, events)
    measurements = [r for r in rows if r["action"] == "M"]
    assert [r["total"] for r in measurements[:4]] == [0, 40, 40, 40]
    assert [r["code"] for r in rows if r["action"] == "Q"] == [7, 7, 4]
    assert measurements[-1]["total"] == 55


def test_plausible_stop_tail_is_counted(native_replay, keys, frames):
    _, work, m = frames
    rows, _ = replay(native_replay, keys, [
        (1000, work(4)), (1001, m(0, 0)), (61000, m(40, 60)),
        (65000, work(5)), (65001, m(43, 64, state=5, power=0)),
        (85001, m(43, 64, state=5, power=0)), (0, "quality"),
    ])
    assert rows[-1]["code"] == 4
    assert [r["total"] for r in rows if r["action"] == "M"] == [0, 40, 43, 43]


@pytest.mark.parametrize("seconds,delta,blocked", [
    (0, 1, False), (0, 20, False), (0, 21, True),
    (1, 26, False), (1, 27, True), (3, 40, False), (3, 41, True),
    (60, 400, False), (60, 436, False), (60, 437, True),
])
def test_progress_bound_uses_device_duration_not_arrival_clock(
    native_replay, keys, frames, seconds, delta, blocked
):
    _, work, m = frames
    rows, _ = replay(native_replay, keys, [
        (1000, work(4)), (1001, m(0, 0)), (61000, m(40, 60)),
        # A long receive delay cannot legitimize a jump in an unchanged duration.
        (600000, m(40 + delta, 60 + seconds)), (0, "quality"),
    ])
    assert rows[-1]["code"] == (7 if blocked else 4)
    assert rows[-1]["total"] == (40 if blocked else 40 + delta)


@pytest.mark.parametrize("new_start_hint", [False, True])
def test_jump_at_zero_baseline_can_recover_on_observed_new_epoch(
    native_replay, keys, frames, new_start_hint
):
    _, work, m = frames
    events = [(1000, work(4)), (1001, m(0, 0)), (2000, m(50, 1)),
              (3000, m(0, 0)), (0, "quality")]
    if new_start_hint:
        events += [(4000, work(5)), (5000, work(4)), (5001, m(0, 1))]
    else:
        events += [(4000, work(0)), (4001, m(0, 0, state=0, power=0)), (5000, work(4))]
    events += [(12000, m(5, 8)), (0, "quality")]
    rows, _ = replay(native_replay, keys, events)
    assert [r["code"] for r in rows if r["action"] == "Q"] == [7, 4]
    assert rows[-1]["total"] == 5
